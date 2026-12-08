"""User-visible coverage, scope and missing-evidence regression cases."""
import os
import unittest
from unittest.mock import patch

from api.agent_service import AgentService
from api.models import ChatResponse


L01 = ('List all undergraduate programmes, admission requirements, tuition fees, '
       'scholarships and accommodation options at BNBU.')
L03 = ('Compare Phase I and Phase II accommodation at BNBU in terms of '
       'room types, facilities, fees and location.')


def record(identifier, category, question, answer):
    return {'id': identifier, 'category': category, 'subcategory': 'synthetic',
            'question': question, 'answer': answer, 'source_title': 'Synthetic source',
            'source_url': 'https://example.edu/' + identifier}


class CompoundQuestionTests(unittest.TestCase):
    def setUp(self):
        self.service = AgentService()
        self.environment = patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'})
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def test_l01_keeps_all_five_sections_and_source_links(self):
        result = self.service.process_user_input(L01)
        self.assertEqual([p['topic'] for p in result['parts']],
                         ['programmes', 'admissions', 'tuition', 'scholarships', 'accommodation'])
        self.assertEqual(result['answer_status'], 'partial')
        self.assertIn('complete list', result['response'])
        for value in ('32 programmes', '110,000', 'per academic year', 'Phase II'):
            self.assertIn(value, result['response'])
        source_ids = {s['id'] for s in result['sources']}
        for part in result['parts']:
            self.assertIn('## ' + part['title'], result['response'])
            self.assertTrue(set(part['sources']) <= source_ids)
        self.assertEqual(ChatResponse(**result).answer_mode, 'composite')

    def test_chat_response_leads_with_answers_and_explains_specific_gaps(self):
        result = self.service.process_user_input(
            'list all undergradute programme, admission requirement, tuition fee and schoarship')
        self.assertTrue(result['response'].startswith('## Undergraduate programmes\n\nBNBU offers'))
        self.assertNotIn('I can answer part of your request', result['response'])
        self.assertNotIn('scope limitations are noted below', result['response'])
        self.assertNotIn('This covers only the information supported', result['response'])
        self.assertNotIn('may not cover every part of your question', result['response'])
        self.assertEqual(result['answer_status'], 'partial')
        comparison = self.service.process_user_input(L03)
        self.assertIn("I couldn't confirm fees for Phase I accommodation.", comparison['response'])
        self.assertIn("I couldn't confirm the location for Phase II accommodation.", comparison['response'])

    def test_reported_misspelled_list_retrieves_catalogue_and_scholarships(self):
        corrected = self.service.process_user_input(
            'list all undergraduate programme, admission requirement, tuition fee and scholarship')
        for question in (
            'list all undergradute programme, admission requirement, tuition fee and schoarship',
            'list all undergrduate programmes, admisison requirements, tuiton fees and shcolarship',
        ):
            with self.subTest(question=question), patch.object(self.service, '_generate') as generate:
                result = self.service.process_user_input(question)
            generate.assert_not_called()
            self.assertEqual([p['topic'] for p in result['parts']],
                             ['programmes', 'admissions', 'tuition', 'scholarships'])
            self.assertEqual([p['sources'] for p in result['parts']],
                             [p['sources'] for p in corrected['parts']])
            programmes, _, _, scholarships = result['parts']
            self.assertIn('undergraduate_programmes_overview', programmes['sources'])
            self.assertIn('Accounting Programme', programmes['answer'])
            self.assertNotIn('mainland_degree_awards', programmes['sources'])
            self.assertNotEqual(scholarships['status'], 'insufficient_evidence')
            self.assertTrue(scholarships['sources'])
            self.assertIn('## Scholarships', result['response'])

    def test_misspelled_applicant_scope_does_not_expose_mainland_tuition(self):
        result = self.service.process_user_input(
            'list tuition fee and schoarship for internatinal applicants')
        self.assertTrue(all('international' in p['question'] for p in result['parts']))
        self.assertEqual(result['parts'][0]['status'], 'insufficient_evidence')
        self.assertNotIn('110,000', result['response'])

    def test_faculty_name_is_not_split_and_dormitory_gets_room_information(self):
        question = ('Show me the tuition fees and major programmes in Faculty of Science and Technology? '
                    'And what about the dormitory?')
        with patch.object(self.service, '_generate') as generate:
            result = self.service.process_user_input(question)
        generate.assert_not_called()
        self.assertEqual([p['topic'] for p in result['parts']],
                         ['tuition', 'programmes', 'accommodation'])
        self.assertIn('Faculty of Science and Technology', result['parts'][1]['question'])
        self.assertEqual(result['response'].count('- Data Science Programme'), 1)
        self.assertNotIn('## Technology', result['response'])
        self.assertIn('110,000', result['parts'][0]['answer'])
        self.assertNotIn('132,000', result['response'])
        self.assertIn('accommodation_phase_comparison', result['parts'][2]['sources'])
        self.assertIn('Phase I', result['parts'][2]['answer'])
        self.assertIn('Phase II', result['parts'][2]['answer'])
        self.assertIn('mainland_accommodation_fees', result['parts'][2]['sources'])
        for amount in ('6,400', '4,000', '3,500'):
            self.assertIn(amount, result['parts'][2]['answer'])

    def test_academic_names_preserve_internal_conjunctions_and_commas(self):
        for name in ('Faculty of Humanities and Social Sciences',
                     'Computer Science and Technology',
                     'Tourism, Hospitality and Event Management'):
            with self.subTest(name=name):
                result = self.service.process_user_input('List tuition fees and programmes in ' + name + '.')
                self.assertEqual([p['topic'] for p in result['parts']], ['tuition', 'programmes'])
                self.assertIn(name, result['parts'][1]['question'])

    def test_separate_sentence_and_unknown_request_stay_visible(self):
        result = self.service.process_user_input(
            'Show me tuition fees. What about the dormitory? And the capital of France?')
        self.assertEqual([p['topic'] for p in result['parts']], ['tuition', 'accommodation', 'other'])
        self.assertEqual(result['parts'][2]['status'], 'insufficient_evidence')

    def test_faculty_tuition_excludes_unrelated_exception_but_keeps_explicit_request(self):
        for faculty, music in [('Faculty of Science and Technology', False),
                               ('School of Culture and Creativity', True)]:
            with self.subTest(faculty=faculty):
                result = self.service.process_user_input('List tuition fees and programmes in ' + faculty + '.')
                self.assertEqual('132,000' in result['parts'][0]['answer'], music)
        result = self.service.process_user_input(
            'List Music Performance tuition fees and programmes in Faculty of Science and Technology.')
        self.assertIn('132,000', result['parts'][0]['answer'])

    def test_l03_answers_rooms_and_facilities_without_inventing_phase_rates(self):
        result = self.service.process_user_input(L03)
        self.assertEqual(result['answer_status'], 'partial')
        self.assertEqual(len(result['parts']), 8)
        for part in result['parts']:
            if part['dimension'] in {'fees', 'location'}:
                self.assertEqual(part['status'], 'insufficient_evidence')
                self.assertEqual(part['sources'], [])
            else:
                self.assertEqual(part['status'], 'answered')
                prefix = 'phase_one_' if part['phase'] == 'I' else 'phase_two_'
                self.assertTrue(all(s.startswith(prefix) for s in part['sources']))
        self.assertNotIn('6,400', result['response'])

    def test_missing_one_topic_preserves_other_answers_without_model_calls(self):
        entry = record('tuition', 'tuition_scholarships', 'How much does tuition cost?',
                       'Synthetic tuition is X per academic year.')
        with patch.object(self.service.knowledge_base, 'load', return_value=[entry]), \
             patch.object(self.service.document_store, 'load', return_value={'chunks': [], 'documents': []}), \
             patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'true'}), \
             patch.object(self.service, '_generate') as generate:
            result = self.service.process_user_input('List tuition fees and scholarships.')
        generate.assert_not_called()
        self.assertEqual(result['answer_status'], 'partial')
        self.assertEqual([p['status'] for p in result['parts']], ['answered', 'insufficient_evidence'])
        self.assertIn('Synthetic tuition is X', result['response'])

    def test_complete_and_empty_evidence_have_distinct_overall_status(self):
        entries = [record('tuition', 'tuition_scholarships', 'How much does tuition cost?', 'Synthetic tuition.'),
                   record('programmes', 'programmes', 'What undergraduate programmes does BNBU offer?', 'Synthetic programmes.')]
        with patch.object(self.service.document_store, 'load', return_value={'chunks': [], 'documents': []}):
            for data, status in ((entries, 'answered'), ([], 'insufficient_evidence')):
                with self.subTest(status=status), patch.object(self.service.knowledge_base, 'load', return_value=data):
                    result = self.service.process_user_input('List undergraduate programmes and tuition fees.')
                self.assertEqual(result['answer_status'], status)
                self.assertEqual(result['matched'], bool(data))
                if not data:
                    self.assertEqual(result['sources'], [])
                    self.assertEqual(result['answer_mode'], 'fallback')

    def test_shared_year_and_applicant_scope_cannot_leak_mainland_fees(self):
        result = self.service.process_user_input(
            'List undergraduate programmes, tuition fees and scholarships for international students in 2027.')
        self.assertEqual(len(result['parts']), 3)
        self.assertTrue(all('2027' in p['question'] and 'international' in p['question'] for p in result['parts']))
        self.assertEqual(result['answer_status'], 'insufficient_evidence')
        self.assertEqual(result['sources'], [])
        self.assertNotIn('110,000', result['response'])

    def test_specific_subjects_and_unknown_clauses_are_not_broadened_or_dropped(self):
        result = self.service.process_user_input(
            'List tuition fees, scholarships for Martian citizens and the capital of France.')
        self.assertEqual(len(result['parts']), 3)
        self.assertEqual(result['parts'][1]['status'], 'insufficient_evidence')
        self.assertIn('Martian', result['parts'][1]['question'])
        self.assertEqual(result['parts'][2]['status'], 'insufficient_evidence')

    def test_mixed_local_scopes_and_shared_academic_year_range_are_preserved(self):
        from api.query_plan import plan_question
        plan = plan_question('List tuition fees for mainland students and scholarships for international students in 2026.')
        self.assertIn('mainland', plan[0].question)
        self.assertNotIn('international', plan[0].question)
        self.assertIn('international', plan[1].question)
        self.assertTrue(all('2026' in p.question for p in plan))
        plan = plan_question('List undergraduate programmes and scholarships in 2026-2027.')
        self.assertTrue(all('2026-2027' in p.question for p in plan))

    def test_comparison_does_not_hide_another_requested_topic(self):
        result = self.service.process_user_input(
            'List undergraduate programmes and compare Phase I and Phase II accommodation.')
        self.assertIn('programmes', [p['topic'] for p in result['parts']])

    def test_api_serializes_parts_and_status(self):
        from fastapi.testclient import TestClient
        from api.main import app
        with patch('api.main.service', self.service), TestClient(app) as client:
            response = client.post('/api/chat', json={'message': L03})
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result['answer_mode'], 'composite')
        self.assertEqual(result['answer_status'], 'partial')
        self.assertEqual(len(result['parts']), 8)


if __name__ == '__main__':
    unittest.main()
