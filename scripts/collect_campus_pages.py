"""Collect configured campus article text or retain reference URLs only.

Never follows media/attachment links or changes approved English FAQs. Use
--fetch for article HTML; link_only entries never make network requests.
"""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.extract_faq_pages import download_html
from scripts.extract_saved_faq import DocumentParser, clean_text, select
from scripts.collect_scholarship_pages import safe_path, write_json


def run(config_path, root=ROOT, fetch=False):
    root = Path(root).resolve()
    config = json.loads(Path(config_path).read_text(encoding='utf-8-sig'))
    if config.get('download_media') is not False:
        raise ValueError('Campus collection must keep download_media=false.')
    pages = config.get('pages')
    if not isinstance(pages, list):
        raise ValueError('Campus config needs a pages array.')
    seen = set()
    for page in pages:
        identifier = page.get('id', '')
        if not re.fullmatch(r'[a-z][a-z0-9_]*', identifier) or identifier in seen:
            raise ValueError('Campus page IDs must be unique lowercase identifiers.')
        seen.add(identifier)
        url = urlparse(page['url'])
        if url.scheme != 'https' or not (url.hostname == 'bnbu.edu.cn' or (url.hostname or '').endswith('.bnbu.edu.cn')):
            raise ValueError('Campus source URL must be an official BNBU HTTPS page.')
        if page.get('mode') not in {'article', 'link_only'}:
            raise ValueError('Campus mode must be article or link_only.')
    output = safe_path(root, config['output_dir'])
    output.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='seconds')
    report = {'recorded_at': timestamp, 'successful_pages': 0, 'failed_pages': 0, 'pages': []}
    for page in pages:
        if not page.get('enabled', False):
            report['pages'].append({'id': page['id'], 'status': 'disabled'})
            continue
        try:
            html = None
            if page['mode'] == 'article':
                snapshot = output / (page['id'] + '.html')
                html = download_html(page['url']) if fetch else snapshot.read_text(encoding='utf-8-sig')
                parser = DocumentParser()
                parser.feed(html)
                parser.close()
                bodies = select(parser.root, page['content_selector'])
                if len(bodies) != 1 or not clean_text(bodies[0]):
                    raise ValueError('Expected one non-empty campus article body; check content_selector.')
                text = clean_text(bodies[0])
                titles = parser.root.find_all('title')
                title = clean_text(titles[0]) if titles else page['id']
            else:
                # A source reference, not an assertion that gallery content was crawled.
                text, title = page['description'], page['title']
            source = {
                'source_url': page['url'], 'source_title': title, 'source_language': page['language'],
                'recorded_at': timestamp, 'collection_mode': page['mode'],
                'html_fetched': bool(fetch and html is not None), 'media_downloaded': False,
                'needs_review': True,
                'records': [{'id': page['id'] + '_001', 'source_url': page['url'], 'text': text}],
            }
            if html is not None and fetch:
                snapshot.write_text(html, encoding='utf-8')
            write_json(output / (page['id'] + '.json'), source)
            report['successful_pages'] += 1
            report['pages'].append({'id': page['id'], 'status': 'ok', 'mode': page['mode']})
        except (OSError, ValueError, LookupError) as error:
            report['failed_pages'] += 1
            report['pages'].append({'id': page['id'], 'status': 'error', 'error': str(error)})
    write_json(output / 'collection_report.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT / 'config/campus_sources.json')
    parser.add_argument('--fetch', action='store_true', help='Fetch article HTML only; never downloads media.')
    args = parser.parse_args()
    try:
        report = run(args.config, fetch=args.fetch)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f'Campus collection error: {error}\n')
    print(f"Recorded {report['successful_pages']} campus sources; {report['failed_pages']} failed. No media downloaded.")
    return int(report['failed_pages'] > 0)


if __name__ == '__main__':
    raise SystemExit(main())
