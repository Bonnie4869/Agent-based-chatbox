"""BNBU FAQ answering without live crawling or financial agents."""
import json
import logging
import os
import re
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.parse import urlparse
from api.knowledge_base import KnowledgeBase, normalize_query, query_vocabulary, tokens
from api.prompts import FALLBACK, SCHOLARSHIP_FALLBACK, build_messages
from api.document_store import AWARDS, DocumentStore, concepts, expand_award_query, sections
from api.query_plan import plan_question, dimension_supported

logger = logging.getLogger(__name__)

class AgentService:
    def __init__(self, knowledge_base=None, document_store=None):
        self.knowledge_base = knowledge_base or KnowledgeBase()
        self.document_store = document_store or DocumentStore(self.knowledge_base.path.parent / 'document_index.json')

    @staticmethod
    def generation_status():
        base_url = os.getenv("OPENAI_BASE_URL", "").strip()
        model = os.getenv("BNBU_MODEL", "").strip()
        # Do not send a legacy provider's key to the newly selected provider.
        key_name = "ZHIPU_API_KEY" if urlparse(base_url).hostname == "open.bigmodel.cn" else "OPENAI_API_KEY"
        return {
            "enabled": os.getenv("BNBU_GENERATE_ANSWERS", "false").lower() == "true",
            "model": model,
            "configured": bool(base_url and model and os.getenv(key_name, "").strip()),
        }

    def process_user_input(self, user_input):
        entries = self.knowledge_base.load()
        policy_index = self.document_store.load()
        vocabulary = query_vocabulary(entries) | query_vocabulary(policy_index['chunks'])
        # Planning needs the same spelling tolerance as retrieval. Otherwise a
        # misspelled topic becomes "other" before the retriever can correct it.
        academic_names = {entry['faculty_or_school'] for entry in entries if entry.get('faculty_or_school')}
        academic_names.update(name for entry in entries for name in entry.get('listed_programmes', []))
        # Faculty homepage additions can be searchable without belonging to
        # the admissions catalogue; protect their names without changing that
        # distinction in the stored programme lists.
        academic_names.update(match.group(1) for entry in entries if entry.get('faculty_or_school')
                              for alternative in entry.get('alternative_questions', [])
                              if (match := re.fullmatch(r'Does BNBU offer (.+)\?', alternative)))
        plan = plan_question(normalize_query(user_input, vocabulary), academic_names=academic_names)
        if plan:
            return self._answer_parts(user_input, plan, entries, vocabulary)
        result = self._answer_single(user_input, entries, vocabulary)
        result['answer_status'] = 'answered' if result['matched'] else 'insufficient_evidence'
        result['parts'] = []
        return result

    def _answer_parts(self, question, plan, entries, vocabulary):
        parts, sources, output = [], {}, []
        normalized_question = normalize_query(question, vocabulary)
        faculties = [entry for entry in entries if entry.get('faculty_or_school') and
                     re.search(r'\b' + re.escape(entry['faculty_or_school']) + r'\b', normalized_question, re.I)]
        counts = {'faq_count': 0, 'document_chunk_count': 0}
        for part in plan:
            scoped_entries = [entry for entry in entries
                              if (not part.category or entry['category'] == part.category)
                              and dimension_supported(entry, part)]
            if part.topic == 'tuition' and len(faculties) == 1:
                # A programme-specific exception is relevant only when the
                # requested faculty offers that programme. General fee records
                # retain their original applicant/year caveats.
                programmes = set(faculties[0].get('listed_programmes', []))
                scoped_entries = [entry for entry in scoped_entries
                                  if not entry.get('programme_names') or
                                  programmes.intersection(entry['programme_names']) or
                                  any(re.search(r'\b' + re.escape(name) + r'\b', part.question, re.I)
                                      for name in entry['programme_names'])]
            result = self._answer_single(part.question, scoped_entries, vocabulary,
                                         allow_generation=False,
                                         allow_documents=part.topic == 'scholarships',
                                         include_coverage_note=False)
            status = 'answered' if result['matched'] else 'insufficient_evidence'
            if result['matched']:
                answer = result['response']
            elif part.phase:
                detail = {'fees': 'fees', 'location': 'the location', 'facilities': 'facilities',
                          'room_types': 'room types'}[part.dimension]
                answer = f'I couldn\'t confirm {detail} for Phase {part.phase} accommodation.'
            else:
                answer = f'I couldn\'t confirm {part.title.lower()} for your request.'
            # Document excerpts establish individual facts, not exhaustive
            # coverage. Unspecified admissions also need applicant/year scope.
            if result['matched'] and (result['answer_mode'] == 'document' or
                                     (part.topic == 'admissions' and not re.search(
                                         r'\b(?:international|mainland|gaokao)\b', part.question, re.I))):
                status = 'partial'
            if part.topic == 'admissions' and not re.search(r'\b(?:international|mainland|gaokao)\b', part.question, re.I):
                answer += '\n\nAdmission requirements vary by application route, province and entry year.'
            if result['matched']:
                for source in result['sources']:
                    sources.setdefault(source['id'], source)
                for key in counts:
                    counts[key] += result['retrieval'][key]
            parts.append({'topic': part.topic, 'title': part.title, 'question': part.question,
                          'phase': part.phase, 'dimension': part.dimension,
                          'status': status, 'answer': answer,
                          'sources': [source['id'] for source in result['sources']]})
            output.append('## ' + part.title + '\n\n' + answer)
        supported = any(part['status'] != 'insufficient_evidence' for part in parts)
        exhaustive = bool(re.search(r'\b(?:all|every|complete)\b', question, re.I))
        status = ('insufficient_evidence' if not supported else
                  'answered' if all(p['status'] == 'answered' for p in parts) and not exhaustive else 'partial')
        if exhaustive and supported:
            output.append('This is an overview rather than a confirmed complete list. '
                          'Check the linked official pages for the full details for your entry year.')
        return {'response': '\n\n'.join(output), 'success': True, 'sources': list(sources.values()),
                'matched': supported, 'answer_mode': 'composite' if supported else 'fallback',
                'answer_status': status, 'parts': parts, 'retrieval': counts}

    def _answer_single(self, user_input, entries, vocabulary, *, allow_generation=True, allow_documents=True,
                       include_coverage_note=True):
        search_query = normalize_query(user_input, vocabulary)
        expanded_query = expand_award_query(search_query)
        award_shorthand = expanded_query != search_query
        search_query = expanded_query
        faq_matches = self.knowledge_base.search(search_query, entries, vocabulary=vocabulary)
        document_matches = self.document_store.search(search_query, vocabulary=vocabulary) if allow_documents else []
        if not faq_matches and not document_matches:
            is_scholarship = bool(concepts(search_query) & (AWARDS | {'scholarship'}))
            return {"response": SCHOLARSHIP_FALLBACK if is_scholarship else FALLBACK,
                    "success": True, "sources": [], "matched": False,
                    "answer_mode": "fallback", "retrieval": {"faq_count": 0, "document_chunk_count": 0}}
        faqs = [{**match['entry'], 'evidence_type': 'faq'} for match in faq_matches[:2 if document_matches else 3]]
        documents = [{key: value for key, value in match['entry'].items()
                      if key not in {'search_terms', 'source_sha256', 'content_sha256', 'text', 'part', 'section_key'}}
                     for match in document_matches]
        selected = faqs + documents
        sources = [{**{key: e[key] for key in ("id", "category", "subcategory", "source_title", "source_url")},
                    "applicant_group": e.get("applicant_group"), "applicable_year": e.get("applicable_year"),
                    "evidence_type": e['evidence_type'], "document_id": e.get('document_id'),
                    "section": e.get('section')} for e in selected]
        for entry in selected:
            for index, source in enumerate(entry.get("supporting_sources", []), 1):
                sources.append({"id": f"{entry['id']}_support_{index}",
                                "category": entry["category"], "subcategory": entry["subcategory"],
                                "source_title": source["source_title"], "source_url": source["source_url"],
                                "applicant_group": source.get("applicant_group"),
                                "applicable_year": source.get("applicable_year")})
        # Multiple chunks from one section are separate evidence, but one source
        # link is sufficient for readers to open that section's original page.
        unique_sources = {}
        for source in sources:
            key = (source['source_url'], source.get('section'), source['category'], source.get('applicant_group'), source.get('applicable_year'))
            unique_sources.setdefault(key, source)
        sources = list(unique_sources.values())
        response = "\n\n".join(e["answer"] for e in faqs)
        covered = set().union(*(set(tokens(q)) for e in faqs for q in [e["question"], *e.get("alternative_questions", [])]))
        if include_coverage_note and faqs and set(tokens(user_input)) - covered:
            response += "\n\nThe available information may not cover every part of your question."
        if documents:
            response += ("\n\n" if response else "") + self._document_excerpts(
                documents, include_coverage_note=include_coverage_note)
        mode = "faq" if faqs else "document"
        if allow_generation and os.getenv("BNBU_GENERATE_ANSWERS", "false").lower() == "true":
            try:
                response = self._generate(search_query if award_shorthand else user_input, selected)
                mode = "generated"
            except HTTPError as error:
                try:
                    provider_code = str(json.load(error).get('error', {}).get('code', 'unknown'))
                except (ValueError, TypeError, AttributeError):
                    provider_code = 'unknown'
                # Log only diagnostic codes, never response bodies or credentials.
                logger.warning('Answer generation unavailable: HTTP %s, provider code %s.', error.code, provider_code)
            except Exception as error:
                logger.warning('Answer generation unavailable (%s); returning available information and sources.', type(error).__name__)
        return {"response": response, "success": True, "sources": sources,
                "matched": True, "answer_mode": mode,
                "retrieval": {"faq_count": len(faqs), "document_chunk_count": len(documents)}}

    @staticmethod
    def _document_excerpts(documents, *, include_coverage_note=True):
        """Show English source passages without inventing a generated summary.

        Scope and restrictions accompany each document's passages once, including
        when the model is disabled, rate-limited, unconfigured or unavailable.
        """
        grouped = {}
        for entry in documents:
            key = (entry['document_id'], entry['source_url'])
            grouped.setdefault(key, []).append(entry)
        output = (['The following passages are from the university\'s published policies. Read the eligibility and conditions together with the award information.']
                  if include_coverage_note else [])
        for entries in grouped.values():
            policy = entries[0]
            output.append('### [' + policy['source_title'] + '](' + policy['source_url'] + ')')
            year = policy.get('applicable_year')
            output.append('**Applicable academic year:** ' + (year if year else 'Not specified in this source; confirm current applicability.') )
            if policy.get('content_origin') == 'english_translation':
                output.append('English translation of the official source.')
            if policy.get('applicant_group') == 'mainland':
                output.append('**Applicant group:** Mainland students; the policy\'s specific eligibility requirements apply.')
            elif policy.get('applicant_group') == 'international':
                output.append('**Applicant group:** International students; the policy\'s specific eligibility requirements apply.')
            if policy.get('student_stage') == 'enrolled':
                output.append('**Scope:** Enrolled undergraduates. This is not an automatic entrance award.')
            seen = set()
            for entry in entries:
                body = entry['answer'].strip()
                if body not in seen:
                    output.append('#### ' + entry['section'] + '\n\n' + body)
                    seen.add(body)
            conditions = []
            for heading, body, _ in sections(policy.get('policy_context', '')):
                body = body.strip()
                # The index's scope preface has already been displayed above.
                if heading == 'Introduction' and body == 'This policy concerns enrolled undergraduates, not an automatic entrance award.':
                    continue
                if body and body not in seen:
                    conditions.append('#### ' + heading + '\n\n' + body)
                    seen.add(body)
            if conditions:
                output.append('**Additional eligibility and conditions**')
                output.extend(conditions)
            output.append('[View the official policy](' + policy['source_url'] + ')')
        if include_coverage_note:
            output.append('These are source excerpts and may not cover every part of your question. Check the applicable year and full policy before relying on them.')
        return '\n\n'.join(output)

    @staticmethod
    def _generate(question, entries):
        base_url = os.getenv("OPENAI_BASE_URL", "").strip()
        model = os.getenv("BNBU_MODEL", "").strip()
        key_name = "ZHIPU_API_KEY" if urlparse(base_url).hostname == "open.bigmodel.cn" else "OPENAI_API_KEY"
        key = os.getenv(key_name, "").strip()
        if not all((key, model, base_url)):
            raise ValueError(f"Generation requires {key_name}, BNBU_MODEL and OPENAI_BASE_URL.")
        body = {"model": model, "stream": False, "max_tokens": 4096,
                "messages": build_messages(question, entries)}
        request = Request(base_url.rstrip("/") + "/chat/completions", data=json.dumps(body).encode(),
            headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        with urlopen(request, timeout=60) as result:
            choice = json.load(result)["choices"][0]
        if choice.get("finish_reason") == "length":
            raise ValueError("Model response was truncated.")
        answer = choice["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Empty model answer")
        return answer.strip()

