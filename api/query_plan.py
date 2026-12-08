"""Bounded, English rule-based planning; no model calls or policy facts."""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class QuestionPart:
    topic: str
    title: str
    question: str
    category: str | None = None
    phase: str | None = None
    dimension: str | None = None


TOPICS = (
    ('tuition', 'Tuition fees', 'tuition_scholarships', r'\btuition\b'),
    ('scholarships', 'Scholarships', 'tuition_scholarships', r'\b(?:scholarships?|awards?|financial aid)\b'),
    ('accommodation', 'Accommodation', 'accommodation', r'\b(?:accommodation|housing|dorm\w*|hostels?)\b'),
    ('admissions', 'Admission requirements', 'admissions', r'\b(?:admissions?|entry requirements?|applications?|apply)\b'),
    ('programmes', 'Undergraduate programmes', 'programmes', r'\b(?:programmes?|programs?|majors)\b|\bmajor\b(?=\s*(?:[,;?.]|$))'),
    ('facilities', 'Campus facilities', 'facilities', r'\b(?:facilities|sports|campus map)\b'),
)
DIMENSIONS = {
    'room_types': ('Room types', r'\b(?:room types?|room options?)\b', 'What room types are available in Phase {phase} accommodation?'),
    'facilities': ('Facilities', r'\b(?:facilities|amenities)\b', 'What facilities are available in Phase {phase} hostels?'),
    'fees': ('Fees', r'\b(?:fees?|costs?|charges?|prices?)\b', 'How much does Phase {phase} accommodation cost?'),
    'location': ('Location', r'\b(?:location|located|where)\b', 'Where is Phase {phase} accommodation located?'),
}
GENERIC = {
    'programmes': ('What undergraduate programmes does BNBU offer?', {'undergraduate', 'programmes', 'programs', 'majors', 'programme', 'program'}),
    'admissions': ('What are the entry requirements?', {'admission', 'admissions', 'entry', 'requirements', 'requirement', 'undergraduate'}),
    'tuition': ('How much does tuition cost?', {'tuition', 'fees', 'fee', 'cost', 'costs'}),
    'scholarships': ('What scholarships are available?', {'scholarship', 'scholarships', 'available', 'awards', 'award'}),
    'accommodation': ('accommodation', {'accommodation', 'housing', 'options', 'dorm', 'dorms', 'dormitory', 'dormitories', 'hostel', 'hostels'}),
}


def _scope(question):
    groups = re.findall(r'\b(?:international|overseas|foreign|mainland|domestic|gaokao)\b', question, re.I)
    groups = {'international' if g.lower() in {'international', 'overseas', 'foreign'} else 'mainland' for g in groups}
    years = set(re.findall(r'\b(?:19|20)\d{2}(?:\s*[-/]\s*(?:19|20)\d{2})?\b', question))
    return (' for ' + next(iter(groups)) + ' applicants' if len(groups) == 1 else '') + (
        ' in ' + next(iter(years)) if len(years) == 1 else '')


def plan_question(question, *, academic_names=()):
    """Return multiple parts only when a supported compound shape is explicit.

    Detailed clauses are retained, rather than rewritten to broad topic names.
    Scope shared by the list is copied to each question. Unknown clauses remain
    visible, so unsupported requests cannot silently disappear from the answer.
    """
    lower = question.lower()
    scope = _scope(question)
    phases = set(re.findall(r'\bphase\s+(ii|i|two|one|2|1)\b', lower))
    if re.search(r'\bphase\s+(?:i|one|1)\s+(?:and|versus|vs\.?|&)\s+(?:ii|two|2)\b', lower):
        phases.update({'i', 'ii'})
    phases = {'I' if p in {'i', 'one', '1'} else 'II' for p in phases}
    other_subject = any(re.search(t[3], lower) for t in TOPICS if t[0] not in {'accommodation', 'facilities'})
    if phases == {'I', 'II'} and re.search(TOPICS[2][3], lower) and not other_subject:
        dimensions = [key for key, (_, pattern, _) in DIMENSIONS.items() if re.search(pattern, lower)]
        if not dimensions and re.search(r'\b(?:compare|differ\w*|versus|vs)\b', lower):
            dimensions = ['room_types', 'facilities']
        if dimensions:
            return [QuestionPart('accommodation', f'Phase {phase} — {DIMENSIONS[key][0]}',
                                 DIMENSIONS[key][2].format(phase=phase) + scope,
                                 'accommodation', phase, key)
                    for key in dimensions for phase in ('I', 'II')]

    # Only lists with distinct topics are expanded. Two aspects of one award,
    # for example, keep the existing document retriever's compound handling.
    # Conjunctions and commas inside official academic names belong to the
    # name, e.g. Science and Technology or Tourism, Hospitality and Event
    # Management. Split only outside those spans; retain the original text.
    name_spans = [match.span() for name in academic_names if name
                  for match in re.finditer(r'\b' + re.escape(name) + r'\b', question, re.I)]
    clauses, start = [], 0
    for separator in re.finditer(r'[,;?]|\.(?=\s|$)|\band\b', question, re.I):
        if any(left <= separator.start() < right for left, right in name_spans):
            continue
        clause = question[start:separator.start()].strip()
        if clause:
            clauses.append(clause)
        start = separator.end()
    if question[start:].strip():
        clauses.append(question[start:].strip())
    classified = []
    for clause in clauses:
        topic = next((t for t in TOPICS if re.search(t[3], clause, re.I)), None)
        classified.append((clause, topic))
    if len({t[0] for _, t in classified if t}) < 2:
        return []
    # A budget question needs compatible amounts and arithmetic, not a list
    # of independent fee excerpts. Leave it to the existing evidence rules.
    if re.search(r'\b(?:total|combined cost|calculate|budget|sum)\b', lower):
        return []
    result = []
    for clause, topic in classified:
        if not topic:
            result.append(QuestionPart('other', clause, clause + scope))
            continue
        key, title, category, _ = topic
        cleaned = re.sub(r'^(?:please\s+)?(?:list|explain|describe|show(?: me)?|tell me about|what about)\s+(?:all\s+)?', '', clause, flags=re.I)
        cleaned = re.sub(r'\bat BNBU\b', '', cleaned, flags=re.I).strip(' .?')
        # Remove only shared scope from the noun phrase before choosing a
        # broad query; keep detailed qualification/award/programme names intact.
        if scope:
            group_pattern = ('international|overseas|foreign' if 'international' in scope else
                             'mainland|domestic' if 'mainland' in scope else None)
            if group_pattern:
                cleaned = re.sub(r'\bfor (?:' + group_pattern + r') (?:students|applicants)\b', '', cleaned, flags=re.I)
            year_scope = re.search(r'\bin (.+)$', scope)
            if year_scope:
                cleaned = re.sub(r'\bin ' + re.escape(year_scope[1]) + r'\b', '', cleaned, flags=re.I)
            cleaned = cleaned.strip()
        words = set(re.findall(r'[a-z]+', cleaned.lower())) - {'the'}
        query = GENERIC[key][0] if key in GENERIC and words <= GENERIC[key][1] else cleaned
        result.append(QuestionPart(key, title, query + scope, category))
    return result


def dimension_supported(entry, part):
    """Comparison cells require phase-specific evidence, never general rates."""
    if part.phase and entry.get('campus_phase') != part.phase:
        return False
    if part.dimension:
        text = ' '.join([entry.get('question', ''), *entry.get('alternative_questions', [])])
        return bool(re.search(DIMENSIONS[part.dimension][1], text, re.I))
    return True
