import json
import unittest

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
