import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.collect_scholarship_pages import discover, extract_article, run


def config():
    return {'index_url': 'https://example.edu/list.htm', 'index_file': 'knowledge_base/raw/index.html',
            'output_dir': 'knowledge_base/raw/scholarships', 'link_selector': 'a.pro-title',
            'detail_path_pattern': r'^/info/1123/[0-9]+\.htm$', 'include_title_keywords': ['Policy'],
            'exclude_title_keywords': ['Winners'], 'max_detail_pages': 2,
            'detail_content_selector': 'div.v_news_content'}


class ScholarshipCollectorTests(unittest.TestCase):
    def test_scoped_links_exclusions_deduplication_and_limit(self):
        html = '''<a href="/info/1123/1.htm" class="pro-title">Policy A</a>
        <a href="/info/1123/1.htm" class="pro-title">Policy A</a>
        <a href="/info/1123/2.htm" class="pro-title">Policy Winners</a>
        <a href="https://other.edu/info/1123/3.htm" class="pro-title">Policy B</a>
        <a href="/info/1123/4.htm">Policy navigation</a>
        <a href="/info/1123/5.htm" class="pro-title">Policy C</a>
        <a href="/info/1123/6.htm" class="pro-title">Policy D</a>'''
        links = discover(html, config())
        self.assertEqual([x['url'] for x in links], ['https://example.edu/info/1123/1.htm', 'https://example.edu/info/1123/5.htm'])

    def test_article_excludes_navigation_and_preserves_attachment(self):
        html = '''<title>Policy</title><nav>Not policy text</nav><div class="v_news_content">
        <p>Rules for 2026.</p><script>ignore()</script><p>Eligible students.</p>
        <a href="/rules.pdf">Attachment</a><img src="/table.png"></div><footer>Not policy text</footer>'''
        article = extract_article(html, 'https://example.edu/info/1123/1.htm', 'div.v_news_content')
        self.assertNotIn('Not policy text', article['text'])
        self.assertNotIn('ignore()', article['text'])
        self.assertEqual(article['links'][0]['url'], 'https://example.edu/rules.pdf')
        self.assertTrue(article['has_images_to_review'])
        self.assertEqual(article['year_mentions'], ['2026'])

    def test_online_collection_and_offline_reuse(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            configuration = root / 'config.json'
            configuration.write_text(json.dumps(config()), encoding='utf-8')
            index = '<a class="pro-title" href="/info/1123/1.htm">Policy A</a>'
            article = '<title>Policy A</title><div class="v_news_content"><p>Full policy.</p></div>'
            with patch('scripts.collect_scholarship_pages.download_html', side_effect=[index, article]) as download:
                report = run(configuration, root, fetch=True)
                self.assertEqual(download.call_count, 2)
            self.assertEqual(report['successful_pages'], 1)
            self.assertEqual(run(configuration, root)['successful_pages'], 1)
            self.assertFalse((root / 'knowledge_base/faq.json').exists())

    def test_missing_body_fails_and_unsafe_output_rejected(self):
        with self.assertRaises(ValueError):
            extract_article('<nav>Nothing</nav>', 'https://example.edu', 'div.v_news_content')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            configuration = root / 'config.json'
            settings = config()
            settings['output_dir'] = '../outside'
            configuration.write_text(json.dumps(settings), encoding='utf-8')
            with self.assertRaises(ValueError):
                run(configuration, root)


if __name__ == '__main__':
    unittest.main()
