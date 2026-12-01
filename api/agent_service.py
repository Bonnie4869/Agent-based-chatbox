"""BNBU FAQ answering without live crawling or financial agents."""
import json
import logging
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.parse import urlparse
from api.knowledge_base import KnowledgeBase, normalize_query, query_vocabulary, tokens
from api.prompts import FALLBACK, SCHOLARSHIP_FALLBACK, build_messages
from api.document_store import AWARDS, DocumentStore, concepts, sections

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
        search_query = normalize_query(user_input, vocabulary)
        faq_matches = self.knowledge_base.search(search_query, entries, vocabulary=vocabulary)
        document_matches = self.document_store.search(search_query, vocabulary=vocabulary)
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
        if faqs and set(tokens(user_input)) - covered:
            response += "\n\nThe available information may not cover every part of your question."
        if documents:
            response += ("\n\n" if response else "") + self._document_excerpts(documents)
        mode = "faq" if faqs else "document"
        if os.getenv("BNBU_GENERATE_ANSWERS", "false").lower() == "true":
            try:
                response = self._generate(user_input, selected)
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
    def _document_excerpts(documents):
        """Show English source passages without inventing a generated summary.

        Scope and restrictions accompany each document's passages once, including
        when the model is disabled, rate-limited, unconfigured or unavailable.
        """
        grouped = {}
        for entry in documents:
            key = (entry['document_id'], entry['source_url'])
            grouped.setdefault(key, []).append(entry)
        output = ['The following passages are from the university\'s published policies. Read the eligibility and conditions together with the award information.']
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

