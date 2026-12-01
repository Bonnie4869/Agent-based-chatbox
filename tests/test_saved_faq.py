import unittest

from scripts.extract_saved_faq import extract


class SavedFAQTests(unittest.TestCase):
    def test_question_answer_pairing_and_boilerplate(self):
        html = '''<!-- saved from url=(0030)https://example.edu/FAQ.htm -->
        <title>FAQ source</title><nav>Navigation must not appear</nav>
        <li class="item"><a><div class="title">First question?</div></a>
        <div class="content"><style>.bad { color:red }</style><p>First &amp; answer.</p>
        <script>ignore_script()</script><p>Second paragraph.</p></div></li>
        <li class="item"><div class="title">Second question?</div>
        <div class="content"><p>Another answer.</p></div></li><footer>Footer</footer>'''
        document = extract(html)
        self.assertEqual(document['record_count'], 2)
        self.assertEqual(document['records'][0]['question'], 'First question?')
        self.assertEqual(document['records'][0]['answer'], 'First & answer.\nSecond paragraph.')
        self.assertEqual(document['records'][1]['answer'], 'Another answer.')
        self.assertEqual(document['source_url'], 'https://example.edu/FAQ.htm')

    def test_table_spans_links_and_images(self):
        html = '''<li class="item"><div class="title">Table?</div><div class="content">
        <table><tr><th rowspan="2">Group</th><th>Fee</th></tr>
        <tr><td>100</td></tr></table><a href="/fees">Fees</a>
        <img src="saved_files/info.png" alt="Info"></div></li>'''
        document = extract(html, 'https://example.edu/FAQ.htm')
        record = document['records'][0]
        self.assertEqual(record['tables'][0]['rows'][0][0]['rowspan'], '2')
        self.assertEqual(record['links'][0]['url'], 'https://example.edu/fees')
        self.assertEqual(record['images'][0]['saved_src'], 'saved_files/info.png')

    def test_wrong_structure_or_missing_url_is_rejected(self):
        with self.assertRaises(ValueError):
            extract('<p>Not a FAQ page</p>', 'https://example.edu')
        with self.assertRaises(ValueError):
            extract('<p>Missing original URL</p>')

    def test_english_paragraph_sections_and_continuations(self):
        html = '''<nav><p>Q Ignore navigation?</p></nav><div class="editor-content">
        <p><strong>Application</strong></p><p><b>Q</b> Can I apply?</p>
        <p>A You may apply if:</p><p>1. First condition.</p><p>2. Second condition.</p>
        <p><strong>Programme Information</strong></p><p>Q Where is the handbook?</p>
        <p>A See the handbook:</p><p><a href="/handbook">Handbook</a></p></div>'''
        document = extract(html, 'https://example.edu/faq', {'container': 'div.editor-content'}, 'qa_paragraphs')
        self.assertEqual(document['record_count'], 2)
        first, second = document['records']
        self.assertEqual(first['question'], 'Can I apply?')
        self.assertEqual(first['answer'], 'You may apply if:\n1. First condition.\n2. Second condition.')
        self.assertEqual(first['source_section'], 'Application')
        self.assertNotIn('Programme Information', first['answer'])
        self.assertEqual(second['links'][0]['url'], 'https://example.edu/handbook')

    def test_paragraph_missing_answer_is_rejected(self):
        html = '<div class="editor-content"><p>Q Unanswered?</p><p>Q Next?</p><p>A Answer.</p></div>'
        with self.assertRaises(ValueError):
            extract(html, 'https://example.edu/faq', extractor='qa_paragraphs')


if __name__ == '__main__':
    unittest.main()
