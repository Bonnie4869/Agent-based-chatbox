"""English policy retrieval; original-language files are provenance only."""
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from api.knowledge_base import DEFAULT_PATH, normalize_query, query_vocabulary, tokens

ROOT = DEFAULT_PATH.parents[1]
INDEX_PATH = ROOT / 'knowledge_base/document_index.json'
CONFIG_PATH = ROOT / 'config/document_sources.json'

# These map retrieval vocabulary, not policy facts or answers.
CONCEPTS = {
    'president_award': [r"president'?s?\s+(?:honou?r\s+)?(?:award|scholarship)"],
    'dean_award': [r"dean'?s?\s+(?:recommended\s+)?(?:award|scholarship)"],
    'first_class_award': [r'first[- ]class\s+(?:award|scholarship)'],
    'second_class_award': [r'second[- ]class\s+(?:award|scholarship)'],
    'national_scholarship': [r'national scholarship'],
    'entrance_scholarship': [r'entrance scholarship', r'admission scholarship'],
    'scholarship': [r'scholarships?', r'awards?'],
    'aid': [r'financial aid', r'financial assistance', r'financial hardship', r'grants?', r'bursar\w*'],
    'eligibility': [r'eligib\w*', r'qualif\w*', r'who can', r'can .*apply'],
    'amount': [r'how much', r'amounts?', r'worth', r'monetary'],
    'recipients': [r'how many recipients', r'number of (?:awards|recipients)', r'quotas?'],
    'application': [r'apply', r'applications?', r'automatic\w*'],
    'selection': [r'selection', r'criteria', r'ranking'],
    'gpa': [r'\b[scy]?gpa\b'],
    'concurrent': [r'concurrent\w*', r'combine', r'stack', r'both'],
    'first_year': [r'first[- ]year', r'year one', r'freshm[ae]n', r'new students?'],
    'full_time': [r'full[- ]time'],
    'renewal': [r'renew\w*'],
    'deadline': [r'deadline', r'when'],
    'loan': [r'loans?'],
    'tuition': [r'tuition', r'\bfees?\b'],
    'accommodation': [r'accommodation', r'housing', r'dorm\w*'],
}
AWARDS = {'president_award', 'dean_award', 'first_class_award', 'second_class_award', 'national_scholarship', 'entrance_scholarship'}
HEADING = re.compile(r'^(?:##\s+|[IVX]+\.\s)')
CJK = re.compile(r'[\u3400-\u9fff]')


def expand_award_query(question):
    """Recognize a bare award keyword without rewriting questions about people."""
    if re.fullmatch(r"\s*president(?:['’]s)?\s*[?.!]?\s*", question, re.I):
        return "President's Honor Award"
    return question


def concepts(text):
    text = text.replace('’', "'")
    return {name for name, patterns in CONCEPTS.items() if any(re.search(pattern, text, re.I) for pattern in patterns)}


def terms(text):
    words = set(tokens(text))
    for name in concepts(text):
        words.add('concept:' + name)
    return words


def section_key(heading):
    return heading.casefold()


def sections(text):
    heading, lines, language = 'Introduction', [], 'en'
    result = []
    for line in text.splitlines():
        if HEADING.match(line.strip()):
            if lines:
                result.append((heading, '\n'.join(lines), language))
            heading, lines = re.sub(r'^##\s+', '', line.strip()), []
        elif line.strip():
            lines.append(line.strip())
    if lines:
        result.append((heading, '\n'.join(lines), language))
    return result


def build_index(config_path=CONFIG_PATH, output_path=INDEX_PATH):
    config = json.loads(Path(config_path).read_text(encoding='utf-8-sig'))
    chunks, documents = [], []
    for document in config['documents']:
        source_path = (ROOT / document['source_file']).resolve()
        if not source_path.is_relative_to(ROOT / 'knowledge_base/raw'):
            raise ValueError('Document sources must be inside knowledge_base/raw.')
        payload = source_path.read_bytes()
        source = json.loads(payload.decode('utf-8-sig'))
        content_path = (ROOT / document['content_file']).resolve()
        if not content_path.is_relative_to(ROOT / 'knowledge_base/documents'):
            raise ValueError('English content must be inside knowledge_base/documents.')
        content_payload = content_path.read_bytes()
        content = json.loads(content_payload.decode('utf-8-sig'))
        source_hash = hashlib.sha256(payload).hexdigest()
        if (content.get('source_sha256') != source_hash or content.get('source_file') != document['source_file']
                or content.get('source_url') != source['source_url'] or content.get('id') != document['id']):
            raise ValueError('English content does not match its raw source. Review/update the English content first.')
        if (document.get('language') != 'en' or content.get('language') != 'en'
                or not isinstance(content.get('text'), str) or not content['text'].strip()
                or CJK.search(content['text']) or CJK.search(document['title_en'])):
            raise ValueError('Only English policy content may enter the document index.')
        parsed = sections(content['text'])
        # Keep eligibility and restrictions with every excerpt, so amount/criteria
        # snippets cannot silently lose applicant or student-year restrictions.
        context = '\n\n'.join(h + '\n' + body for h, body, lang in parsed
                               if re.search(r'Eligibility|Ineligibility|Selection Criteria|Assessment Notes|Introduction and scope', h, re.I))
        if document['student_stage'] == 'enrolled':
            context = 'This policy concerns enrolled undergraduates, not an automatic entrance award.\n' + context
        doc = {**document, 'source_url': source['source_url'], 'source_title': document['title_en'],
               'content_origin': content['content_origin'], 'source_sha256': source_hash,
               'content_sha256': hashlib.sha256(content_payload).hexdigest()}
        documents.append(doc)
        for section_number, (heading, body, language) in enumerate(parsed, 1):
            # Split long sections at paragraph boundaries. Never cut a numeric table row.
            blocks, current = [], []
            for line in body.splitlines():
                if current and sum(len(x) + 1 for x in current) + len(line) > 1500:
                    blocks.append('\n'.join(current))
                    current = []
                current.append(line)
            if current:
                blocks.append('\n'.join(current))
            for part, block in enumerate(blocks, 1):
                chunks.append({**doc, 'id': f"{document['id']}_s{section_number:03d}_{part}",
                               'document_id': document['id'], 'section': heading, 'language': language,
                               'section_key': section_key(heading), 'part': part,
                               'text': block, 'policy_context': context[:5000],
                               'search_terms': sorted(terms(document['title_en'] + ' ' + heading + ' ' + block)),
                               'evidence_type': 'document'})
    index = {'version': 2, 'language': 'en', 'retrieval_method': 'english_lexical', 'documents': documents, 'chunks': chunks}
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(index, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
    DocumentStore(temporary).load()
    temporary.replace(target)
    return index


class DocumentStore:
    def __init__(self, path=INDEX_PATH):
        self.path = Path(path)

    def load(self):
        if not self.path.exists():
            return {'documents': [], 'chunks': []}
        index = json.loads(self.path.read_text(encoding='utf-8-sig'))
        if not isinstance(index, dict) or index.get('version') != 2 or index.get('language') != 'en':
            raise ValueError('Unsupported document index.')
        if not isinstance(index.get('documents'), list) or not isinstance(index.get('chunks'), list):
            raise ValueError('Document index needs documents and chunks arrays.')
        seen = set()
        for document in index['documents']:
            source = (ROOT / document['source_file']).resolve()
            if not source.is_relative_to(ROOT / 'knowledge_base/raw'):
                raise ValueError('Document source path must be inside knowledge_base/raw.')
            if hashlib.sha256(source.read_bytes()).hexdigest() != document['source_sha256']:
                raise ValueError('Document source changed. Rebuild the policy index.')
            content = (ROOT / document['content_file']).resolve()
            if not content.is_relative_to(ROOT / 'knowledge_base/documents'):
                raise ValueError('English content must be inside knowledge_base/documents.')
            if hashlib.sha256(content.read_bytes()).hexdigest() != document['content_sha256']:
                raise ValueError('English content changed. Rebuild the policy index.')
        for chunk in index['chunks']:
            if chunk['id'] in seen or not chunk['text'].strip():
                raise ValueError('Document chunks must be non-empty with unique IDs.')
            seen.add(chunk['id'])
            if chunk.get('language') != 'en' or CJK.search(' '.join([
                chunk['text'], chunk['section'], chunk['source_title'], chunk['policy_context'],
                *chunk['search_terms'],
            ])):
                raise ValueError('Document index must contain English evidence only.')
            url = urlparse(chunk['source_url'])
            if url.scheme not in {'http', 'https'} or not url.hostname:
                raise ValueError('Document source URL must be HTTP(S).')
        return index

    def search(self, question, limit=3, vocabulary=None):
        index = self.load() if vocabulary is None else None
        question = normalize_query(question, query_vocabulary(index['chunks']) if vocabulary is None else vocabulary)
        question = expand_award_query(question)
        query_concepts = concepts(question)
        if not query_concepts & (AWARDS | {'scholarship', 'aid', 'loan'}):
            return []
        index = self.load() if index is None else index
        chunks = index['chunks']
        query_words = terms(question)
        years = set(re.findall(r'\b20\d{2}\b', question))
        award_targets = query_concepts & AWARDS
        title_matched_docs = {d['id'] for d in index['documents'] if award_targets & concepts(d['source_title'])}
        residual = question.replace('’', "'")
        for patterns in CONCEPTS.values():
            for pattern in patterns:
                residual = re.sub(pattern, ' ', residual, flags=re.I)
        residual_words = set(tokens(residual)) - {'available', 'need', 'required', 'requirements', 'requirement', 'get', 'receive', 'provided', 'provide'} - years
        # A compound question can be answered across several sections. Validate
        # its subject against the document, then rank sections by their intent.
        # Requiring each chunk to contain every detail discards amount tables
        # when a question also asks about eligibility or recipient counts.
        document_terms = {}
        for chunk in chunks:
            document_terms.setdefault(chunk['document_id'], set()).update(chunk['search_terms'])
        hits = []
        for chunk in chunks:
            if title_matched_docs and chunk['document_id'] not in title_matched_docs:
                continue
            if years and not years.issubset(set(re.findall(r'20\d{2}', chunk.get('applicable_year') or ''))):
                continue
            if re.search(r'\binternational\b', question, re.I) and chunk['applicant_group'] == 'mainland':
                continue
            if 'first_year' in query_concepts and not award_targets and chunk['student_stage'] == 'enrolled':
                continue
            candidate_concepts = concepts(chunk['source_title'] + ' ' + chunk['section'] + ' ' + chunk['text'])
            if award_targets and not award_targets & candidate_concepts:
                continue
            common = query_words & set(chunk['search_terms'])
            if residual_words and len(residual_words & document_terms[chunk['document_id']]) / len(residual_words) < 0.5:
                continue
            lexical = len(common) / max(len(query_words), 1)
            shared = query_concepts & candidate_concepts
            concept_coverage = len(shared) / max(len(query_concepts), 1)
            if concept_coverage < 0.5 or (not award_targets and lexical < 0.15):
                continue
            intent = (query_concepts - AWARDS - {'scholarship'}) & concepts(chunk['section'])
            score = 0.55 * concept_coverage + 0.3 * lexical + 0.1 * bool(intent) + 0.05 * (chunk['language'] == 'en')
            if 'eligibility' in query_concepts and re.search(r'\bEligibility\b', chunk['section']):
                score += 0.25
            if query_concepts & {'amount', 'recipients'} and concepts(chunk['section']) & {'amount', 'recipients'}:
                score += 0.25
            if award_targets and not (query_concepts - AWARDS - {'scholarship'}):
                # An award name alone asks for an overview, not several chunks
                # of assessment notes ranked high only by repeated award names.
                if re.search(r'\bEligibility\b', chunk['section']):
                    score += 0.35
                elif re.search(r'\bAmounts?\b', chunk['section']):
                    score += 0.30
                elif re.search(r'\bApplication\b', chunk['section']):
                    score += 0.20
            if query_concepts <= {'scholarship', 'aid'} and chunk['student_stage'] == 'mixed':
                score += 0.25
            if score >= 0.42:
                hits.append({'entry': {**chunk, 'question': chunk['source_title'] + ' — ' + chunk['section'],
                                       'answer': chunk['text']}, 'score': round(score, 4)})
        hits.sort(key=lambda hit: (-hit['score'], hit['entry']['id']))
        # Avoid repeated excerpts; broad questions favour document diversity.
        selected, seen, docs_seen = [], set(), set()
        for hit in hits:
            entry = hit['entry']
            key = (entry['document_id'], entry['section_key'])
            if key in seen or (query_concepts <= {'scholarship', 'aid'} and entry['document_id'] in docs_seen):
                continue
            seen.add(key)
            docs_seen.add(entry['document_id'])
            selected.append(hit)
            if len(selected) == limit:
                break
        return selected
