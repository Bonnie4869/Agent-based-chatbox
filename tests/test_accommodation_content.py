import json
import os
import unittest
from unittest.mock import patch

from api.agent_service import AgentService
from api.knowledge_base import DEFAULT_PATH, KnowledgeBase


class AccommodationContentTests(unittest.TestCase):
    def setUp(self):
        self.kb = KnowledgeBase()
        self.entries = self.kb.load()

    def test_phase_specific_questions_do_not_retrieve_other_phase_records(self):
        for phase, identifier, size in [('I', 'phase_one_room_facilities', '0.97 m by 1.92 m'),
                                         ('II', 'phase_two_room_facilities', '1 m by 2.08 m')]:
            for wording in [phase, {'I': '1', 'II': '2'}[phase], {'I': 'one', 'II': 'two'}[phase]]:
                with self.subTest(phase=wording):
                    hits = self.kb.search(f'What is the bed size in Phase {wording}?', self.entries)
                    self.assertEqual(hits[0]['entry']['id'], identifier)
                    self.assertIn(size, hits[0]['entry']['answer'])
                    self.assertTrue(all(hit['entry'].get('campus_phase', 'all') in {'all', phase} for hit in hits))

    def test_hall_counts_management_and_comparison_sources(self):
        hall = self.kb.search('How many halls are there?', self.entries)[0]['entry']
        self.assertEqual(hall['id'], 'student_hall_overview')
        self.assertIn('12 student halls', hall['answer'])
        self.assertIn('physical residence buildings', hall['answer'])
        management = self.kb.search('Who manages the student halls?', self.entries)[0]['entry']
        self.assertIn('Junior Residence Assistant', management['answer'])
        comparison = self.kb.search('Compare phase 1 and phase 2 dormitories', self.entries)[0]['entry']
        self.assertEqual(comparison['id'], 'accommodation_phase_comparison')
        self.assertEqual(len(comparison['supporting_sources']), 1)
        self.assertNotEqual(comparison['source_url'], comparison['supporting_sources'][0]['source_url'])

    def test_bare_accommodation_aliases_return_general_overview(self):
        expected = ['student_hall_overview', 'accommodation_phase_comparison', 'mainland_accommodation_fees']
        for question in ('dormitory', 'dormitories', 'dorm', 'dorms', 'housing',
                         'hostel', 'hostels', 'accommodation', 'Tell me about the dormitory',
                         'accommodate', 'accommodates', 'accommodated', 'accommodating', 'accommodations',
                         'What accommodation options are available?', 'What housing options are available?'):
            with self.subTest(question=question):
                hits = self.kb.search(question, self.entries)
                self.assertEqual([hit['entry']['id'] for hit in hits], expected)
                self.assertNotIn('international_017', [hit['entry']['id'] for hit in hits])
        self.assertEqual(len(self.kb.search('dormitory', self.entries, limit=1)), 1)

    def test_accommodate_returns_housing_information_and_keeps_scope_filters(self):
        service = AgentService()
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'}):
            result = service.process_user_input('accommodate')
        self.assertTrue(result['matched'])
        self.assertEqual(result['answer_mode'], 'faq')
        self.assertTrue(result['response'].startswith('BNBU offers on-campus accommodation'))
        self.assertIn('Phase I', result['response'])
        self.assertIn('Phase II', result['response'])
        self.assertEqual(self.kb.search('accommodate in 2027', self.entries), [])
        self.assertEqual(self.kb.search('How much does accommodate laundry cost?', self.entries), [])
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'true'}), \
                patch.object(service, '_generate', return_value='Accommodation information.') as generate:
            generated = service.process_user_input('accommodate')
        self.assertEqual(generated['answer_mode'], 'generated')
        self.assertEqual(generate.call_args.args[0], 'accommodate')
        self.assertEqual(len(generate.call_args.args[1]), 3)

    def test_accommodation_options_answer_uses_overview_with_and_without_generation(self):
        service = AgentService()
        question = 'What accommodation options are available?'
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'}):
            result = service.process_user_input(question)
        self.assertEqual(result['answer_mode'], 'faq')
        self.assertTrue(result['matched'])
        for text in ('BNBU offers on-campus accommodation', 'Phase I', 'Phase II',
                     '6,400', '4,000', '3,500', 'per academic year'):
            self.assertIn(text, result['response'])
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'true'}), \
                patch.object(service, '_generate', side_effect=TimeoutError):
            failed = service.process_user_input(question)
        self.assertEqual(failed['response'], result['response'])
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'true'}), \
                patch.object(service, '_generate', return_value='Accommodation information.') as generate:
            generated = service.process_user_input(question)
        self.assertEqual(generated['answer_mode'], 'generated')
        self.assertEqual(generate.call_args.args[0], question)
        self.assertEqual(len(generate.call_args.args[1]), 3)

    def test_bare_dormitory_answer_does_not_assume_international_applicant(self):
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'}):
            result = AgentService().process_user_input('dormitory')
        self.assertTrue(result['matched'])
        self.assertTrue(result['response'].startswith('BNBU offers on-campus accommodation'))
        self.assertIn('Phase I', result['response'])
        self.assertIn('Phase II', result['response'])
        self.assertIn('air conditioning', result['response'])
        self.assertNotIn('For international applicants', result['response'])
        for amount in ('6,400', '4,000', '3,500'):
            self.assertIn(amount, result['response'])
        self.assertIn('mainland admissions', result['response'])
        self.assertIn('per academic year', result['response'])
        self.assertIn('does not specify an academic year or international student rates', result['response'])
        self.assertTrue(all(source['applicant_group'] != 'international' for source in result['sources']))

    def test_general_answer_is_readable_and_survives_model_failure(self):
        service = AgentService()
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'}):
            expected = service.process_user_input('dormitory')
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'true'}), \
             patch.object(service, '_generate', side_effect=TimeoutError):
            actual = service.process_user_input('dormitory')
        self.assertEqual(actual['response'], expected['response'])
        self.assertIn('**Rooms and facilities**', actual['response'])
        self.assertIn('**Accommodation fees**', actual['response'])
        self.assertNotIn('0.97 m', actual['response'])
        self.assertNotIn('physical residence buildings', actual['response'])
        # Summarising a general query must not replace the detailed source
        # answers used for specific bed-size or hall-count questions.
        original = next(entry for entry in service.knowledge_base.load()
                        if entry['id'] == 'student_hall_overview')
        self.assertIn('12 student halls', original['answer'])

    def test_overview_does_not_override_explicit_scope_or_fee_request(self):
        international = self.kb.search('Is on-campus accommodation provided for international students?', self.entries)
        self.assertEqual(international[0]['entry']['id'], 'international_017')
        fees = self.kb.search('How much does a dormitory cost?', self.entries)
        self.assertEqual(fees[0]['entry']['id'], 'mainland_accommodation_fees')
        self.assertEqual(self.kb.search('dormitory in 2027', self.entries), [])

    def test_unavailable_laundry_fees_and_room_allocation_are_not_inferred(self):
        for question in ['How much does hostel laundry cost?', 'How do I apply for accommodation?']:
            with self.subTest(question=question):
                self.assertEqual(self.kb.search(question, self.entries), [])
        hours = self.kb.search('When are Phase II laundry rooms open?', self.entries)
        self.assertTrue(hours)
        self.assertTrue(all('no opening hours' in hit['entry']['answer'] for hit in hours))

    def test_three_offline_sources_contain_article_text_without_site_navigation(self):
        root = DEFAULT_PATH.parents[1]
        config = json.loads((root / 'config/accommodation_sources.json').read_text(encoding='utf-8'))
        # Check the downloaded snapshots using the configured extractor without network calls.
        for page in config['pages']:
            source = json.loads((root / config['output_dir'] / (page['id'] + '.json')).read_text(encoding='utf-8'))
            self.assertFalse(source['media_downloaded'])
            text = source['records'][0]['text']
            self.assertNotIn('Quick links', text)
            self.assertNotIn('Choose the layout', text)
            self.assertNotRegex(text, r'[\u3400-\u9fff]')
            self.assertTrue((root / config['output_dir'] / (page['id'] + '.html')).exists())


if __name__ == '__main__':
    unittest.main()
