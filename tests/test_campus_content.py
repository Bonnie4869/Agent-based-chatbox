"""Check the campus sources, link-only collection and supported query boundaries."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from api.agent_service import AgentService
from api.knowledge_base import DEFAULT_PATH, KnowledgeBase
from scripts.collect_campus_pages import run


class CampusContentTests(unittest.TestCase):
    def test_reference_links_never_trigger_downloads_even_with_fetch(self):
        config = json.loads((DEFAULT_PATH.parents[1] / 'config/campus_sources.json').read_text(encoding='utf-8'))
        config['pages'] = [page for page in config['pages'] if page['mode'] == 'link_only']
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'config.json'
            path.write_text(json.dumps(config), encoding='utf-8')
            with patch('scripts.collect_campus_pages.download_html', side_effect=AssertionError('No fetching reference links')) as download:
                report = run(path, root=root, fetch=True)
            download.assert_not_called()
            self.assertEqual(report['successful_pages'], 2)
            for page in config['pages']:
                source = json.loads((root / config['output_dir'] / (page['id'] + '.json')).read_text(encoding='utf-8'))
                self.assertFalse(source['media_downloaded'])
                self.assertFalse(source['html_fetched'])
                self.assertEqual(source['collection_mode'], 'link_only')
            self.assertEqual(len(list((root / config['output_dir']).iterdir())), 3)

    def test_campus_article_preserves_source_text_without_navigation_or_media(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = {
                'output_dir': 'knowledge_base/raw/campus', 'download_media': False,
                'pages': [{'id': 'overview', 'enabled': True, 'url': 'https://foundation.bnbu.edu.cn/campus.htm',
                           'language': 'en', 'mode': 'article', 'content_selector': 'div.article'}],
            }
            path = root / 'config.json'
            path.write_text(json.dumps(config), encoding='utf-8')
            html = '<html><title>Test overview</title><nav>Unrelated menu</nav><div class="article"><p>Planned building.</p><img src="photo.jpg"></div></html>'
            with patch('scripts.collect_campus_pages.download_html', return_value=html) as download:
                report = run(path, root=root, fetch=True)
            self.assertEqual(report['failed_pages'], 0)
            download.assert_called_once_with(config['pages'][0]['url'])
            source = json.loads((root / config['output_dir'] / 'overview.json').read_text(encoding='utf-8'))
            self.assertEqual(source['records'][0]['text'], 'Planned building.')
            self.assertFalse(source['media_downloaded'])
            self.assertFalse((root / config['output_dir'] / 'photo.jpg').exists())

    def test_actual_campus_questions_find_their_english_sources(self):
        kb = KnowledgeBase()
        entries = kb.load()
        queries = {
            'What campus facilities does BNBU have?': 'campus_facilities_overview',
            'How many residence halls are there?': 'student_hall_overview',
            'How many residence buildings does the construction overview describe?': 'campus_facilities_overview',
            'Is Phase II already open?': 'campus_phase_two_plans',
            'Where is BNBU located?': 'campus_location',
            'Campus map': 'campus_map_link',
            'Where can I see official BNBU campus photos?': 'campus_photos_link',
        }
        for question, identifier in queries.items():
            with self.subTest(question=question):
                entry = kb.search(question, entries)[0]['entry']
                self.assertEqual(entry['id'], identifier)
                self.assertEqual(entry['category'], 'accommodation' if identifier == 'student_hall_overview' else 'facilities')
                self.assertNotRegex(entry['question'] + entry['answer'], r'[\u3400-\u9fff]')
        plan = next(entry for entry in entries if entry['id'] == 'campus_phase_two_plans')
        self.assertIn('historical forecast', plan['answer'])
        self.assertIn('does not confirm actual completion', plan['answer'])
        with patch.dict(os.environ, {'BNBU_GENERATE_ANSWERS': 'false'}):
            result = AgentService(kb).process_user_input('Where can I see official BNBU campus photos?')
        self.assertIn('https://bnbu.edu.cn/en/campus_life/campus_photos.htm', result['response'])
        self.assertEqual(result['sources'][0]['id'], 'campus_photos_link')
        for question in ('What time does the gym open?', 'When does the library close?', 'How do I book a sports court?'):
            with self.subTest(question=question):
                self.assertEqual(kb.search(question, entries), [])


if __name__ == '__main__':
    unittest.main()
