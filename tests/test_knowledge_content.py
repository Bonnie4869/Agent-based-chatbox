"""Check the real curated knowledge base against its saved official-source records."""
import json
import os
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from api.agent_service import AgentService
from api.knowledge_base import KnowledgeBase, DEFAULT_PATH


class CuratedKnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.kb = KnowledgeBase()
        self.entries = self.kb.load()

    def test_records_have_english_answers_and_traceable_sources(self):
        self.assertGreaterEqual(len(self.entries), 30)
        root = DEFAULT_PATH.parents[1]
        for entry in self.entries:
            with self.subTest(entry=entry['id']):
                self.assertIsNone(re.search(r'[\u4e00-\u9fff]', entry['question'] + entry['answer']))
                path = (root / entry['source_file']).resolve()
                self.assertTrue(path.is_relative_to(root / 'knowledge_base' / 'raw'))
                source = json.loads(path.read_text(encoding='utf-8'))
                original = next(x for x in source['records'] if x['id'] == entry['source_record_id'])
                self.assertEqual(original['source_url'], entry['source_url'])
                for support in entry.get('supporting_sources', []):
                    source = json.loads((root / support['source_file']).read_text(encoding='utf-8'))
                    original = next(x for x in source['records'] if x['id'] == support['source_record_id'])
                    self.assertEqual(original['source_url'], support['source_url'])

    def test_general_application_question_returns_scoped_routes(self):
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'}):
            result = AgentService(self.kb).process_user_input('How can I apply for undergraduate admission?')
        self.assertTrue(result['matched'])
        self.assertIn('International applicants:', result['response'])
        self.assertIn('Mainland Gaokao applicants:', result['response'])
        self.assertLess(result['response'].index('Mainland Gaokao applicants:'), result['response'].index('International applicants:'))
        self.assertEqual(result['sources'][0]['source_url'], 'https://admission.bnbu.edu.cn/policy_news/admission_policy.htm')
        self.assertIn('https://admission.bnbu.edu.cn/policy_news/admission_policy.htm', result['response'])
        self.assertEqual(len({source['source_url'] for source in result['sources']}), 3)

    def test_all_frontend_suggestions_find_evidence(self):
        frontend = DEFAULT_PATH.parents[1] / 'frontend/src/pages/MainPage.tsx'
        suggestions = re.findall(r"prompt: '([^']+)'", frontend.read_text(encoding='utf-8-sig'))
        self.assertEqual(len(suggestions), 5)
        suggestions += re.findall(r"questions: \['([^']+)'\]", frontend.read_text(encoding='utf-8-sig'))
        self.assertEqual(len(suggestions), 10)
        for question in suggestions:
            with self.subTest(question=question):
                with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'}):
                    self.assertTrue(AgentService(self.kb).process_user_input(question)['matched'])

    def test_application_api_when_model_is_busy(self):
        from fastapi.testclient import TestClient
        from api.main import app
        from urllib.error import HTTPError
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'true'}):
            with patch('api.main.service', AgentService(self.kb)):
                with patch.object(AgentService, '_generate', side_effect=HTTPError('https://example.edu', 429, 'Busy', {}, None)):
                    with TestClient(app) as client:
                        response = client.post('/api/chat', json={'message': 'How can I apply for undergraduate admission?'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['matched'])
        self.assertEqual(response.json()['answer_mode'], 'faq')
        self.assertEqual(len(response.json()['sources']), 3)

    def test_explicit_international_application_still_prefers_international_record(self):
        hits = self.kb.search('How do I apply as an international undergraduate student?', self.entries)
        self.assertEqual(hits[0]['entry']['id'], 'international_004')
        self.assertEqual(hits[0]['entry']['applicant_group'], 'international')
        self.assertIn('https://p.bnbu.edu.cn/itraining/ido/login/index', hits[0]['entry']['answer'])

    def test_each_canonical_question_retrieves_its_record(self):
        for entry in self.entries:
            with self.subTest(entry=entry['id']):
                hits = self.kb.search(entry['question'], self.entries)
                self.assertTrue(hits)
                self.assertEqual(hits[0]['entry']['id'], entry['id'])

    def test_supported_examples(self):
        examples = {
            'What IELTS score do international applicants need?': 'international_008',
            'How much does Music Performance tuition cost?': 'mainland_music_tuition',
            'How much does accommodation cost?': 'mainland_accommodation_fees',
            'How can I change my major?': 'changing_major',
            'What English Language Centre services are available?': 'english_language_centre_support',
        }
        for question, identifier in examples.items():
            with self.subTest(question=question):
                self.assertEqual(self.kb.search(question, self.entries)[0]['entry']['id'], identifier)

    def test_unsupported_year_scope_and_topics_fall_back(self):
        for question in ('When is the 2027 international application deadline?',
                         'What are international tuition fees?', 'Where is the library?',
                         'What scholarships are available?', 'How do I trade stocks?'):
            with self.subTest(question=question):
                self.assertEqual(self.kb.search(question, self.entries), [])

    def test_english_test_requirements_retrieve_only_admissions_evidence(self):
        questions = (
            'What TOEFL and IELTS scores are required for international applicants?',
            'What TOEFL score is required for international applicants?',
            'What IELTS score is required for international applicants?',
            'What are the English language requirements for international applicants?',
        )
        for question in questions:
            with self.subTest(question=question):
                with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'}):
                    result = AgentService(self.kb).process_user_input(question)
                self.assertTrue(result['matched'])
                self.assertEqual([source['id'] for source in result['sources']], ['international_008'])
                for score in ('79', '60', '6.0'):
                    self.assertIn(score, result['response'])
                self.assertNotIn('English Language Centre', result['response'])
                self.assertNotIn('may not cover every part', result['response'])

    def test_combined_english_tests_keep_applicant_and_year_boundaries(self):
        for question in (
            'What TOEFL and IELTS scores are required for mainland applicants?',
            'What TOEFL and IELTS scores are required for international applicants in 2027?',
        ):
            with self.subTest(question=question):
                self.assertEqual(self.kb.search(question, self.entries), [])

    def test_faq_answer_sources_and_cross_category_retrieval(self):
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'}):
            result = AgentService(self.kb).process_user_input('When is the 2026 international application deadline?')
        self.assertEqual(result['answer_mode'], 'faq')
        self.assertIn('May 15, 2026', result['response'])
        self.assertEqual(result['sources'][0]['applicant_group'], 'international')
        self.assertEqual(result['sources'][0]['applicable_year'], '2026')
        matches = self.kb.search('How much are tuition and accommodation fees?', self.entries)
        self.assertEqual({m['entry']['category'] for m in matches}, {'tuition_scholarships', 'accommodation'})


if __name__ == '__main__':
    unittest.main()
