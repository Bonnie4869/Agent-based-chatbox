"""Collect policy detail pages linked from the configured official scholarship index.

One index, same-host detail links only, bounded by max_detail_pages. No recursive
crawling, model calls, automatic translation or writes to knowledge_base/faq.json.
"""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse, urldefrag

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.extract_saved_faq import DocumentParser, clean_text, select
from scripts.extract_faq_pages import download_html


def discover(html, config):
    parser = DocumentParser()
    parser.feed(html)
    parser.close()
    links, seen = [], set()
    for anchor in select(parser.root, config['link_selector']):
        title = clean_text(anchor)
        url = urldefrag(urljoin(config['index_url'], anchor.attrs.get('href', '')))[0]
        parsed = urlparse(url)
        if parsed.scheme not in {'https', 'http'} or parsed.hostname != urlparse(config['index_url']).hostname:
            continue
        if not re.fullmatch(config['detail_path_pattern'], parsed.path):
            continue
        if any(word.casefold() in title.casefold() for word in config['exclude_title_keywords']):
            continue
        if not any(word.casefold() in title.casefold() for word in config['include_title_keywords']):
            continue
        if url in seen:
            continue
        seen.add(url)
        links.append({'title': title, 'url': url})
    return links[:config['max_detail_pages']]


def extract_article(html, url, content_selector):
    parser = DocumentParser()
    parser.feed(html)
    parser.close()
    bodies = select(parser.root, content_selector)
    if len(bodies) != 1:
        raise ValueError('Expected exactly one article body; check detail_content_selector.')
    body = bodies[0]
    titles = parser.root.find_all('title')
    images = [{'src': urljoin(url, node.attrs.get('src', '')), 'alt': node.attrs.get('alt', '')}
              for node in body.find_all('img')]
    links = [{'text': clean_text(node), 'url': urljoin(url, node.attrs['href'])}
             for node in body.find_all('a') if node.attrs.get('href')
             and urljoin(url, node.attrs['href']).startswith(('https://', 'http://'))]
    text = clean_text(body)
    if not text and not images and not links:
        raise ValueError('No article text, images or attachments found.')
    return {'source_title': clean_text(titles[0]) if titles else '', 'source_url': url,
            'text': text, 'links': links, 'images': images,
            'has_images_to_review': bool(images), 'needs_review': True,
            'year_mentions': sorted(set(re.findall(r'\b20\d{2}\b', text)))}


def safe_path(root, value):
    path = (root / value).resolve()
    if not path.is_relative_to((root / 'knowledge_base/raw').resolve()):
        raise ValueError('Collector files must stay inside knowledge_base/raw.')
    return path


def write_json(path, value):
    temporary = path.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def run(config_path, root=ROOT, fetch=False):
    root = Path(root).resolve()
    config = json.loads(Path(config_path).read_text(encoding='utf-8-sig'))
    if type(config.get('max_detail_pages')) is not int or not 1 <= config['max_detail_pages'] <= 20:
        raise ValueError('max_detail_pages must be between 1 and 20.')
    output = safe_path(root, config['output_dir'])
    index_file = safe_path(root, config['index_file'])
    output.mkdir(parents=True, exist_ok=True)
    if fetch:
        index_html = download_html(config['index_url'])
        index_file.parent.mkdir(parents=True, exist_ok=True)
        index_file.write_text(index_html, encoding='utf-8')
    else:
        index_html = index_file.read_text(encoding='utf-8-sig')
    links = discover(index_html, config)
    if not links:
        raise ValueError('No matching policy links found on the index page.')
    report = {'index_url': config['index_url'], 'collected_at': datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='seconds'),
              'matched_detail_pages': len(links), 'successful_pages': 0, 'failed_pages': 0, 'pages': []}
    for link in links:
        number = Path(urlparse(link['url']).path).stem
        identifier = f'sao_scholarship_{number}'
        snapshot = output / (identifier + '.html')
        try:
            print(f"Collecting {identifier}: {link['url']}", flush=True)
            html = download_html(link['url']) if fetch else snapshot.read_text(encoding='utf-8-sig')
            article = extract_article(html, link['url'], config['detail_content_selector'])
            article.update({'id': identifier, 'index_url': config['index_url'], 'index_title': link['title'],
                            'collected_at': report['collected_at'], 'suggested_category': 'tuition_scholarships'})
            if fetch:
                snapshot.write_text(html, encoding='utf-8')
            write_json(output / (identifier + '.json'), article)
            report['successful_pages'] += 1
            report['pages'].append({**link, 'id': identifier, 'status': 'ok', 'text_characters': len(article['text'])})
        except (OSError, ValueError, TypeError, LookupError) as error:
            report['failed_pages'] += 1
            report['pages'].append({**link, 'id': identifier, 'status': 'error', 'error': str(error)})
    write_json(output / 'collection_report.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT / 'config/scholarship_sources.json')
    parser.add_argument('--fetch', action='store_true', help='Fetch the index and eligible detail pages online.')
    args = parser.parse_args()
    try:
        report = run(args.config, fetch=args.fetch)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f'Collection error: {error}. Use --fetch to collect online.\n')
    print(f"Collected {report['successful_pages']} policy documents; {report['failed_pages']} failed.")
    return int(report['failed_pages'] > 0)


if __name__ == '__main__':
    raise SystemExit(main())
