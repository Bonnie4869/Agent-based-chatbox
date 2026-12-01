import json
import tempfile
import unittest
from pathlib import Path
from email.message import Message
from unittest.mock import MagicMock, patch

from scripts.extract_faq_pages import load_config, run


class FAQConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.path = self.root / "sources.json"
        self.page = {"id": "first", "enabled": True, "url": "https://example.edu/faq",
                     "local_file": "first.html", "language": "en",
                     "selectors": {"item": "article.faq", "question": "h3", "answer": "div.answer"}}
        self.config = {"output_dir": "knowledge_base/raw/extracted", "pages": [self.page]}
        (self.root / "first.html").write_text('<article class="faq"><h3>Question?</h3><div class="answer">Answer.</div></article>', encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def save(self):
        self.path.write_text(json.dumps(self.config), encoding="utf-8")

    def test_custom_rules_and_multi_page_ids(self):
        self.config["pages"].append(dict(self.page, id="second"))
        self.save()
        report = run(self.path, self.root)
        self.assertEqual(report["record_count"], 2)
        first = json.loads((self.root / "knowledge_base/raw/extracted/first.json").read_text())
        second = json.loads((self.root / "knowledge_base/raw/extracted/second.json").read_text())
        self.assertEqual(first["language"], "en")
        self.assertEqual(first["records"][0]["answer"], "Answer.")
        self.assertNotEqual(first["records"][0]["id"], second["records"][0]["id"])

    def test_disabled_page_and_failure_are_reported(self):
        self.config["pages"].extend([dict(self.page, id="disabled", enabled=False, local_file="missing.html"),
                                     dict(self.page, id="missing", local_file="missing.html")])
        self.save()
        report = run(self.path, self.root)
        self.assertEqual(report["successful_pages"], 1)
        self.assertEqual(report["failed_pages"], 1)
        self.assertEqual([p["status"] for p in report["pages"]], ["ok", "disabled", "error"])

    def test_duplicate_ids_and_unsupported_rules(self):
        self.config["pages"].append(dict(self.page))
        self.save()
        with self.assertRaises(ValueError):
            load_config(self.path)
        self.config["pages"].pop()
        self.page["selectors"]["item"] = "ul > li.item"
        self.save()
        with self.assertRaises(ValueError):
            load_config(self.path)

    def test_source_mismatch_keeps_previous_output(self):
        self.save()
        run(self.path, self.root)
        output = self.root / "knowledge_base/raw/extracted/first.json"
        previous = output.read_bytes()
        (self.root / "first.html").write_text('<!-- saved from url=(0030)https://different.edu/faq -->', encoding="utf-8")
        report = run(self.path, self.root)
        self.assertEqual(report["failed_pages"], 1)
        self.assertEqual(output.read_bytes(), previous)

    def test_output_cannot_overwrite_approved_knowledge_base(self):
        self.config["output_dir"] = "knowledge_base"
        self.save()
        with self.assertRaises(ValueError):
            run(self.path, self.root)

    def test_fetch_uses_online_content_and_creates_snapshot(self):
        self.page['local_file'] = 'knowledge_base/raw/html/online.html'
        self.config['pages'].append(dict(self.page, id='disabled', enabled=False))
        self.save()
        headers = Message()
        headers['Content-Type'] = 'text/html; charset=utf-8'
        response = MagicMock()
        response.__enter__.return_value = response
        response.status = 200
        response.headers = headers
        response.read.return_value = b'<article class="faq"><h3>Online?</h3><div class="answer">Live answer.</div></article>'
        with patch('scripts.extract_faq_pages.urlopen', return_value=response) as call:
            report = run(self.path, self.root, fetch=True)
        self.assertEqual(report['record_count'], 1)
        call.assert_called_once()
        self.assertEqual(call.call_args.args[0].full_url, self.page['url'])
        snapshot = self.root / self.page['local_file']
        self.assertIn('Live answer.', snapshot.read_text())
        # Subsequent offline extraction reads the downloaded snapshot.
        offline = run(self.path, self.root)
        self.assertEqual(offline['record_count'], 1)

    def test_failed_download_preserves_existing_snapshot(self):
        self.page['local_file'] = 'knowledge_base/raw/html/online.html'
        snapshot = self.root / self.page['local_file']
        snapshot.parent.mkdir(parents=True)
        snapshot.write_text('Previous snapshot', encoding='utf-8')
        self.save()
        with patch('scripts.extract_faq_pages.urlopen', side_effect=TimeoutError('Timed out')):
            report = run(self.path, self.root, fetch=True)
        self.assertEqual(report['failed_pages'], 1)
        self.assertEqual(snapshot.read_text(), 'Previous snapshot')

    def test_download_cannot_write_outside_raw_directory(self):
        self.save()
        with patch('scripts.extract_faq_pages.urlopen') as call:
            report = run(self.path, self.root, fetch=True)
        self.assertEqual(report['failed_pages'], 1)
        call.assert_not_called()


if __name__ == '__main__':
    unittest.main()
