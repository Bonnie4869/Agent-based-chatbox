"""Batch FAQ extraction from configured URLs (--fetch) or local HTML snapshots.

Fetching is a manually invoked batch job, never part of the chat request flow.
"""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.extract_saved_faq import extract


def load_config(path):
    config = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(config, dict) or not isinstance(config.get("pages"), list):
        raise ValueError("Configuration must contain a pages array.")
    if not isinstance(config.get("output_dir"), str) or not config["output_dir"].strip():
        raise ValueError("output_dir must be a non-empty path.")
    ids = set()
    for page in config["pages"]:
        if not isinstance(page, dict) or not re.fullmatch(r"[a-z][a-z0-9_]*", str(page.get("id", ""))):
            raise ValueError("Each page needs a unique lowercase id containing letters, digits or underscores.")
        if page["id"] in ids:
            raise ValueError("Page IDs must be unique.")
        ids.add(page["id"])
        if type(page.get("enabled")) is not bool:
            raise ValueError("Each page needs a boolean enabled field.")
        for name in ("url", "local_file", "language"):
            if not isinstance(page.get(name), str) or not page[name].strip():
                raise ValueError(f"Each page needs a non-empty {name}.")
        parsed = urlparse(page["url"])
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("Page URL must be an original HTTP(S) source URL.")
        rules = page.get("selectors", {})
        if page.get("extractor", "accordion") not in {"accordion", "qa_paragraphs"}:
            raise ValueError("extractor must be accordion or qa_paragraphs.")
        if not isinstance(rules, dict) or set(rules) - {"item", "question", "answer", "container"}:
            raise ValueError("Unknown selector field.")
        if any(not isinstance(s, str) or not re.fullmatch(r"[a-z][a-z0-9]*(?:\.[A-Za-z_][A-Za-z0-9_-]*)?", s) for s in rules.values()):
            raise ValueError("Selectors must be simple tag or tag.class strings.")
    return config


def download_html(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html,application/xhtml+xml"})
    with urlopen(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError(f"Website returned HTTP {response.status}.")
        if response.headers.get_content_type() not in {"text/html", "application/xhtml+xml"}:
            raise ValueError("URL did not return an HTML page.")
        body = response.read()
        encoding = response.headers.get_content_charset()
    if not encoding:
        meta = re.search(br'charset\s*=\s*[\x22\x27]?([a-zA-Z0-9_-]+)', body[:8192], re.I)
        encoding = meta.group(1).decode("ascii") if meta else "utf-8"
    return body.decode(encoding)


def run(config_path, root=ROOT, fetch=False):
    root = Path(root).resolve()
    config = load_config(config_path)
    output_dir = (root / config["output_dir"]).resolve()
    raw_dir = (root / "knowledge_base" / "raw").resolve()
    if not output_dir.is_relative_to(raw_dir):
        raise ValueError("output_dir must be inside knowledge_base/raw to keep draft data separate.")
    output_dir.mkdir(parents=True, exist_ok=True)
    report = {"extracted_at": datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
              "successful_pages": 0, "failed_pages": 0, "record_count": 0, "pages": []}
    for page in config["pages"]:
        if not page["enabled"]:
            report["pages"].append({"id": page["id"], "status": "disabled"})
            continue
        try:
            source = (root / page["local_file"]).resolve()
            if fetch:
                if not source.is_relative_to(raw_dir) or source.suffix.lower() not in {".html", ".htm"}:
                    raise ValueError("Downloaded HTML must be saved within knowledge_base/raw with an HTML extension.")
                print(f"Fetching {page['id']}: {page['url']}", flush=True)
                html = download_html(page["url"])
            else:
                if not source.exists():
                    raise ValueError(f"Local HTML not found: {source}. Use --fetch to download from the configured URL.")
                html = source.read_text(encoding="utf-8-sig")
            saved = re.search(r"saved from url=\(\d+\)(https?://[^\s<>]+)", html)
            if saved and saved.group(1).split("?")[0].rstrip("/") != page["url"].split("?")[0].rstrip("/"):
                raise ValueError("Saved HTML source URL does not match the page configuration.")
            document = extract(html, page["url"], page.get("selectors"), page.get("extractor", "accordion"))
            if fetch:
                source.parent.mkdir(parents=True, exist_ok=True)
                snapshot = source.with_suffix(source.suffix + ".tmp")
                snapshot.write_text(f"<!-- saved from url=({len(page['url']):04d}){page['url']} -->\n" + html, encoding="utf-8")
                snapshot.replace(source)
            document.update({"language": page["language"], "source_id": page["id"],
                             "source_file": str(source), "extracted_at": report["extracted_at"]})
            for index, record in enumerate(document["records"], 1):
                record["id"] = f"{page['id']}_{index:03d}"
            output = output_dir / (page["id"] + ".json")
            temporary = output.with_suffix(".json.tmp")
            temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temporary.replace(output)
            report["successful_pages"] += 1
            report["record_count"] += document["record_count"]
            report["pages"].append({"id": page["id"], "status": "ok", "output": str(output),
                                    "record_count": document["record_count"]})
        except (OSError, ValueError, TypeError, LookupError) as error:
            report["failed_pages"] += 1
            report["pages"].append({"id": page["id"], "status": "error", "error": str(error)})
    (output_dir / "extraction_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "config" / "faq_sources.json")
    parser.add_argument("--fetch", action="store_true", help="Download each enabled URL, extract it and save a local HTML snapshot.")
    args = parser.parse_args()
    try:
        report = run(args.config, fetch=args.fetch)
    except (OSError, ValueError, TypeError) as error:
        parser.exit(1, f"Configuration error: {error}\n")
    print(f"Extracted {report['record_count']} FAQs from {report['successful_pages']} pages; {report['failed_pages']} failed.")
    for page in report["pages"]:
        print(f"{page['id']}: {page['status']}" + (f" - {page['error']}" if page["status"] == "error" else ""))
    return 1 if report["failed_pages"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
