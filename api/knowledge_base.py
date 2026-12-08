"""Local hierarchical FAQ storage and conservative cross-category retrieval."""
import json
import math
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

CATEGORIES = {
    "admissions": "Admissions",
    "tuition_scholarships": "Tuition and scholarships",
    "programmes": "Major programmes",
    "accommodation": "Accommodation",
    "facilities": "Campus facilities",
}
DEFAULT_PATH = Path(__file__).resolve().parents[1] / "knowledge_base" / "faq.json"
STOPWORDS = set("a an the is are was were be been do does did can could would should will i we you my your me us it its of for to in on at and or about please tell know what which how much where when bnbu university undergraduate information".split())
STOPWORDS.difference_update({"where", "when"})
STOPWORDS.update({"international", "mainland", "domestic", "applicant", "applicants", "student", "students"})
STOPWORDS.update({'available', 'as', 'there', 'any', 'some'})
STOPWORDS.update({'have', 'has', 'their', 'them', 'they'})
ALIASES = {
    "dorm": "accommodation", "dorms": "accommodation", "dormitory": "accommodation",
    "dormitories": "accommodation", "housing": "accommodation", "hostel": "accommodation",
    "hostels": "accommodation",
    "accommodate": "accommodation", "accommodates": "accommodation",
    "accommodated": "accommodation", "accommodating": "accommodation",
    "accommodations": "accommodation",
    "apply": "application", "applying": "application", "applications": "application",
    "admission": "admissions", "program": "programme", "programs": "programme",
    "programmes": "programme", "majors": "programme", "major": "programme",
    "scholarships": "scholarship", "fees": "cost", "fee": "cost", "costs": "cost",
    "prices": "cost", "price": "cost", "facilities": "facility",
    "scores": "score", "required": "requirement", "requirements": "requirement",
    "enrolment": "enrolled", "enrollment": "enrolled",
    "faculties": "faculty", "schools": "school", "offers": "offer",
    "rooms": "room", "types": "type", "halls": "hall", "buildings": "building",
}

def query_vocabulary(records):
    """Build spelling candidates from the actual searchable English content."""
    words = set()
    for record in records:
        values = [record.get(field, '') for field in (
            'question', 'answer', 'source_title', 'section', 'text', 'category', 'subcategory')]
        values.extend(record.get('alternative_questions', []))
        for value in values:
            text = re.sub(r'https?://\S+', '', value, flags=re.I).replace('_', ' ')
            words.update(re.findall(r'\b[a-z]+\b', text.lower()))
    return words


def _edit_distance(left, right):
    """Optimal string alignment: insert/delete/replace and adjacent swaps."""
    matrix = [list(range(len(right) + 1))]
    for i, a in enumerate(left, 1):
        row = [i]
        for j, b in enumerate(right, 1):
            distance = min(row[j-1] + 1, matrix[i-1][j] + 1,
                           matrix[i-1][j-1] + (a != b))
            if i > 1 and j > 1 and a == right[j-2] and left[i-2] == b:
                distance = min(distance, matrix[i-2][j-2] + 1)
            row.append(distance)
        matrix.append(row)
    return matrix[-1][-1]


def normalize_query(text, vocabulary=()):
    """Fuzzy-match unknown query words to content vocabulary, conservatively.

    Exact words, numbers, URLs, short acronyms and ambiguous matches are kept.
    No hand-written misspelling-to-correction pairs are used.
    """
    known = set(vocabulary) | STOPWORDS | set(ALIASES) | set(ALIASES.values())
    # Scope words are ignored for lexical scoring, but must remain spelling
    # candidates for question planning and applicant-group filtering.
    scope_words = {'undergraduate', 'international', 'mainland', 'domestic', 'applicant', 'applicants'}
    candidates = [word for word in known if 5 <= len(word) <= 40
                  and (word not in STOPWORDS or word in scope_words)]

    def canonical(word):
        word = ALIASES.get(word, word)
        # Related singular/plural forms should not create false ambiguity.
        return word[:-1] if word.endswith('s') and word[:-1] in known else word

    def match_word(match):
        original = match.group()
        word = original.lower()
        if word.startswith(('http://', 'https://')) or word in known or not 5 <= len(word) <= 40:
            return original
        max_edits = 1 if len(word) < 8 else 2
        best_by_form = {}
        for candidate in candidates:
            if abs(len(candidate) - len(word)) > max_edits:
                continue
            distance = _edit_distance(word, candidate)
            score = 1 - distance / max(len(word), len(candidate))
            incomplete = len(word) >= 8 and candidate.startswith(word)
            if distance > max_edits or score < (0.80 if incomplete else 0.85):
                continue
            form = canonical(candidate)
            if form not in best_by_form or score > best_by_form[form][0]:
                best_by_form[form] = (score, candidate)
        ranked = sorted(best_by_form.values(), key=lambda item: (-item[0], item[1]))
        if not ranked or (len(ranked) > 1 and ranked[0][0] - ranked[1][0] < 0.08):
            return original
        return ranked[0][1]

    return re.sub(r'https?://\S+|\b[a-z]+\b', match_word, text, flags=re.I)

def tokens(text):
    return [ALIASES.get(w, w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS]

class KnowledgeBase:
    def __init__(self, path=DEFAULT_PATH):
        self.path = Path(path)

    def load(self):
        # Read afresh so FAQ edits need no manual indexing or server restart.
        data = json.loads(self.path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, list):
            raise ValueError("faq.json must contain a JSON array.")
        seen = set()
        for entry in data:
            if not isinstance(entry, dict):
                raise ValueError("Each FAQ must be an object.")
            for field in ("id", "category", "subcategory", "question", "answer", "source_title", "source_url"):
                if not isinstance(entry.get(field), str) or not entry[field].strip():
                    raise ValueError(f"FAQ field '{field}' must be a non-empty string.")
            if entry["id"] in seen:
                raise ValueError("FAQ IDs must be unique.")
            seen.add(entry["id"])
            if entry["category"] not in CATEGORIES:
                raise ValueError(f"Unknown category: {entry['category']}")
            url = urlparse(entry["source_url"])
            if url.scheme not in ("https", "http") or not url.hostname or url.hostname.endswith(".invalid"):
                raise ValueError("source_url must link to an actual official HTTP(S) source.")
            if "REPLACE" in entry["answer"] or "REPLACE" in entry["source_title"]:
                raise ValueError("Replace template placeholders before adding an FAQ.")
            alternatives = entry.get("alternative_questions", [])
            if not isinstance(alternatives, list) or any(not isinstance(x, str) for x in alternatives):
                raise ValueError("alternative_questions must be a list of strings.")
            if re.search(r'[\u3400-\u9fff]', ' '.join([
                entry['question'], entry['answer'], entry['source_title'], *alternatives,
            ])):
                raise ValueError('FAQ content must be English; keep original-language text in raw sources.')
            if entry.get("applicant_group", "all") not in {"international", "mainland", "all"}:
                raise ValueError("applicant_group must be international, mainland or all.")
            year = entry.get("applicable_year")
            if year is not None and (not isinstance(year, str) or not re.fullmatch(r"\d{4}", year)):
                raise ValueError("applicable_year must be a four-digit year or null when unspecified.")
            supporting = entry.get("supporting_sources", [])
            if not isinstance(supporting, list):
                raise ValueError("supporting_sources must be an array.")
            for source in supporting:
                if not isinstance(source, dict) or not all(isinstance(source.get(key), str) and source[key].strip()
                                                          for key in ("source_title", "source_url")):
                    raise ValueError("Supporting sources need a title and URL.")
                link = urlparse(source["source_url"])
                if link.scheme not in {"http", "https"} or not link.hostname or link.hostname.endswith(".invalid"):
                    raise ValueError("Supporting source URLs must be HTTP(S) links.")
        return data

    @staticmethod
    def overview(entries):
        categories = []
        for key, label in CATEGORIES.items():
            counts = Counter(x["subcategory"] for x in entries if x["category"] == key)
            categories.append({"id": key, "label": label, "count": sum(counts.values()),
                "subcategories": [{"id": name, "count": count} for name, count in sorted(counts.items())]})
        return {"entry_count": len(entries), "categories": categories}

    @staticmethod
    def search(question, entries, limit=3, vocabulary=None):
        question = normalize_query(question, query_vocabulary(entries) if vocabulary is None else vocabulary)
        years = set(re.findall(r"\b(?:19|20)\d{2}\b", question))
        groups = set()
        if re.search(r"\b(international|overseas|foreign)\b", question, re.I):
            groups.add("international")
        if re.search(r"\b(mainland|domestic|gaokao|guangdong)\b", question, re.I):
            groups.add("mainland")
        entries = [entry for entry in entries
                   if (not years or entry.get("applicable_year") in years)
                   and (not groups or entry.get("applicant_group", "all") == "all"
                        or entry.get("applicant_group") in groups)]
        phase_names = {'i': 'I', 'one': 'I', '1': 'I', 'ii': 'II', 'two': 'II', '2': 'II'}
        phases = {phase_names[value] for value in re.findall(r'\bphase\s+(ii|i|one|two|1|2)\b', question.lower())}
        if len(phases) == 1:
            entries = [entry for entry in entries if entry.get('campus_phase', 'all') in phases | {'all'}]
        # A room charge is not evidence of the cost of using a laundry room.
        if re.search(r'\blaundry\b', question, re.I) and re.search(r'\b(cost|costs|fee|fees|charge|charges|much|price)\b', question, re.I):
            entries = [entry for entry in entries if re.search(r'\blaundry\b', entry['question'] + ' ' + entry['answer'], re.I)]
        query = set(tokens(question)) - years
        if not query:
            return []
        # A bare accommodation topic covers rooms, facilities and published
        # fees. General descriptions lead; scoped fee records retain their
        # caveats. Apply this after filtering for requested years/groups.
        if 'accommodation' in query and query <= {'accommodation', 'option', 'options'} and not groups and not phases:
            overviews = [entry for entry in entries
                         if entry.get('overview_topic') == 'accommodation']
            overviews.sort(key=lambda entry: entry.get('applicant_group', 'all') != 'all')
            if overviews:
                # Broad questions need a student-facing introduction. Keep
                # detailed answers (bed sizes, counting units, etc.) available
                # for specific questions instead of concatenating them here.
                return [{'entry': {**entry, 'answer': entry.get('overview_answer', entry['answer'])},
                         'score': 1.0} for entry in overviews[:limit]]
        # A broad subject request should show the catalogue, not an incidental
        # match such as changing majors that happens to contain "programme".
        if query == {'programme'}:
            catalogues = [entry for entry in entries if entry['subcategory'] == 'programme_catalogue']
            if catalogues:
                return [{'entry': entry, 'score': 1.0} for entry in catalogues[:limit]]
        variants = [[{t for t in tokens(q) if not re.fullmatch(r"(?:19|20)\d{2}", t)}
                     for q in [e["question"], *e.get("alternative_questions", [])]] for e in entries]
        frequency = Counter(t for group in variants for t in set().union(*group))
        weights = {t: 1 + math.log((len(entries) + 1) / (frequency[t] + 1)) for t in query}
        total = sum(weights.values())
        matches = []
        complete_matches = []
        direct_matches = []
        for entry, questions in zip(entries, variants):
            best = 0.0
            # Paraphrases describe the same answer. Pool their vocabulary so a
            # question can ask about two details named in separate variants.
            combined = set().union(*questions)
            for candidate in [*questions, combined]:
                overlap = query & candidate
                coverage = sum(weights[t] for t in overlap) / total
                precision = len(overlap) / max(len(candidate), 1)
                score = 0.8 * coverage + 0.2 * precision
                if coverage >= 0.55:
                    best = max(best, score)
            # Detailed questions may name facts found only in the answer. Use
            # that text as secondary evidence, with stricter coverage and at
            # least two question-side anchors to avoid incidental body matches.
            if best < 0.6 and len(query & combined) >= 2:
                evidence = combined | set(tokens(entry['answer']))
                coverage = sum(weights[t] for t in query & evidence) / total
                if coverage >= 0.75:
                    precision = len(query & combined) / max(len(combined), 1)
                    best = max(best, 0.8 * coverage + 0.2 * precision)
            if best >= 0.6:
                metadata = set(tokens(entry["category"].replace("_", " ") + " " + entry["subcategory"].replace("_", " ")))
                match = {"entry": entry, "score": round(best + 0.02 * bool(query & metadata), 4)}
                matches.append(match)
                if query <= combined:
                    complete_matches.append(match)
                if any(query <= candidate for candidate in questions):
                    direct_matches.append(match)
        # When one FAQ covers the entire question, incidental partial matches
        # (e.g. English centre services for an admissions requirement) add noise.
        # Keep partial matches for questions requiring several different FAQs.
        if direct_matches or complete_matches:
            matches = direct_matches or complete_matches
        return sorted(matches, key=lambda x: (-x["score"], x["entry"]["id"]))[:limit]

