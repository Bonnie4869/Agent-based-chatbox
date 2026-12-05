"""Spelling-tolerant retrieval must stay grounded in the content vocabulary."""
import os
import unittest
from unittest.mock import patch

from api.agent_service import AgentService
from api.document_store import DocumentStore
from api.knowledge_base import KnowledgeBase, normalize_query, query_vocabulary
from api.prompts import SCHOLARSHIP_FALLBACK


class FuzzySearchTests(unittest.TestCase):
    def setUp(self):
        self.kb = KnowledgeBase()
        self.entries = self.kb.load()
        self.store = DocumentStore()
        self.vocabulary = query_vocabulary(self.entries) | query_vocabulary(self.store.load()['chunks'])

    def test_unlisted_spelling_errors_and_swapped_letters_match_real_policies(self):
        expected = [hit['entry']['id'] for hit in self.store.search('first class scholarship')]
        for question in ['first class shcolarship', 'first class scholarhsip', 'first class scholrship',
                         'first class scholarshi', 'first class scholarsh']:
            with self.subTest(question=question):
                self.assertEqual(normalize_query(question, self.vocabulary), 'first class scholarship')
                self.assertEqual([hit['entry']['id'] for hit in self.store.search(question)], expected)

    def test_other_topics_use_the_same_fuzzy_matching(self):
        for question, normalized in [('admisison', 'admission'), ('accomodation', 'accommodation'),
                                     ('How much is tuiton?', 'How much is tuition?')]:
            with self.subTest(question=question):
                self.assertEqual(normalize_query(question, self.vocabulary), normalized)
                actual = self.kb.search(question, self.entries)
                expected = self.kb.search(normalized, self.entries)
                self.assertTrue(actual)
                self.assertEqual([hit['entry']['id'] for hit in actual], [hit['entry']['id'] for hit in expected])

    def test_scope_words_are_corrected_even_when_ignored_by_lexical_scoring(self):
        self.assertEqual(normalize_query('undergradute programme', self.vocabulary), 'undergraduate programme')
        self.assertEqual(normalize_query('internatinal applicants in 2027', self.vocabulary),
                         'international applicants in 2027')

    def test_new_content_automatically_supplies_spelling_candidates(self):
        # Synthetic topic: no correction table or real university fact involved.
        record = {'id': 'synthetic', 'category': 'programmes', 'subcategory': 'test',
                  'question': 'Can I study astrobiology?', 'answer': 'Synthetic programme information.'}
        vocabulary = query_vocabulary([record])
        self.assertEqual(normalize_query('astrobiolgy', vocabulary), 'astrobiology')
        self.assertEqual(normalize_query('astrobiolgy', {'mathematics'}), 'astrobiolgy')
        self.assertEqual(self.kb.search('astrobiolgy', [record])[0]['entry']['id'], 'synthetic')

    def test_ambiguous_known_short_numeric_and_url_tokens_are_preserved(self):
        self.assertEqual(normalize_query('reation', {'relation', 'creation'}), 'reation')
        query = 'GPA 3.0 in 2027 Phase II first class https://example.edu/scholarshi?year=2027'
        self.assertEqual(normalize_query(query, self.vocabulary), query)
        for query in ['What sports scholarships are available?', 'Where is the library?',
                      'president resident second first', 'zxqvbnm']:
            with self.subTest(question=query):
                self.assertEqual(normalize_query(query, self.vocabulary), query)

    def test_year_applicant_and_unrelated_topic_boundaries_still_apply(self):
        for query in ['first class shcolarship in 2027',
                      'Can international students apply for the national shcolarship?',
                      'What sports shcolarships are available?']:
            with self.subTest(question=query):
                self.assertEqual(self.store.search(query), [])
        service = AgentService()
        with patch.object(service, '_generate') as generate:
            result = service.process_user_input('first class shcolarship in 2027')
        self.assertFalse(result['matched'])
        self.assertEqual(result['response'], SCHOLARSHIP_FALLBACK)
        generate.assert_not_called()

    def test_service_uses_combined_vocabulary_for_faq_and_policy_search(self):
        service = AgentService()
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'}):
            result = service.process_user_input('first class scholarhsip')
        self.assertTrue(result['matched'])
        self.assertIn('RMB 6,000', result['response'])
        self.assertEqual(result['sources'][0]['document_id'], 'sao_scholarship_7779')


if __name__ == '__main__':
    unittest.main()
