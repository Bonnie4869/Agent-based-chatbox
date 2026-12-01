"""Extract BNBU's saved accordion FAQ HTML into a reviewable source JSON file.

Uses Python's standard library; no network or model calls are made.
This extracts source text, not translated or approved chatbot knowledge.
"""
import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

VOID_TAGS = set("area base br col embed hr img input link meta param source track wbr".split())
BLOCK_TAGS = set("p div section article li ul ol h1 h2 h3 h4 h5 h6 blockquote tr table".split())
IGNORED_TAGS = {"script", "style", "noscript", "template"}


class Node:
    def __init__(self, tag, attrs=()):
        self.tag = tag
        self.attrs = dict(attrs)
        self.children = []

    def find_all(self, tag=None, css_class=None):
        found = []
        for child in self.children:
            if isinstance(child, Node):
                if (tag is None or child.tag == tag) and (
                    css_class is None or css_class in child.attrs.get("class", "").split()
                ):
                    found.append(child)
                found.extend(child.find_all(tag, css_class))
        return found

    def text(self):
        if self.tag in IGNORED_TAGS:
            return ""
        if self.tag == "br":
            return "\n"
        value = "".join(child.text() if isinstance(child, Node) else child for child in self.children)
        if self.tag in {"td", "th"}:
            return " ".join(value.split()) + " | "
        if self.tag in BLOCK_TAGS:
            return "\n" + value + "\n"
        return value


class DocumentParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("document")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def clean_text(node):
    # Retain paragraph/row boundaries while collapsing layout whitespace.
    return "\n".join(line for raw in node.text().splitlines() if (line := " ".join(raw.split()).strip(" |")))


def select(node, selector):
    """Support the simple tag or tag.class selectors used by saved FAQ pages."""
    match = re.fullmatch(r"([a-z][a-z0-9]*)(?:\.([A-Za-z_][A-Za-z0-9_-]*))?", selector)
    if not match:
        raise ValueError(f"Unsupported selector: {selector}. Use tag or tag.class.")
    return node.find_all(match.group(1), match.group(2))


def paragraph_items(root, selector):
    containers = select(root, selector)
    if len(containers) != 1:
        raise ValueError("Expected exactly one FAQ content container.")
    items = []
    question, content, section = None, Node("div"), ""

    def finish():
        if question is not None:
            if not re.match(r"^A(?:\s|[.:：])", clean_text(content)):
                raise ValueError("A paragraph FAQ question has no answer starting with A.")
            items.append((question, content, section))

    for paragraph in containers[0].find_all("p"):
        text = clean_text(paragraph)
        if not text:
            continue
        if re.match(r"^Q(?:\s|[.:：])", text):
            finish()
            question, content = paragraph, Node("div")
        elif not re.match(r"^A(?:\s|[.:：])", text) and text == "".join(clean_text(n) for n in paragraph.find_all("strong")):
            finish()
            question, content, section = None, Node("div"), text
        elif question is not None:
            content.children.append(paragraph)
    finish()
    return items


def extract(html, source_url=None, selectors=None, extractor="accordion"):
    rules = {"item": "li.item", "question": "div.title", "answer": "div.content"}
    rules.update(selectors or {})
    parser = DocumentParser()
    parser.feed(html)
    parser.close()
    if not source_url:
        saved_url = re.search(r"saved from url=\(\d+\)(https?://[^\s<>]+)", html)
        source_url = saved_url.group(1) if saved_url else None
    if not source_url:
        raise ValueError("No original URL found. Supply --source-url.")
    titles = parser.root.find_all("title")
    source_title = clean_text(titles[0]) if titles else "BNBU admissions FAQ"
    records = []
    if extractor == "qa_paragraphs":
        items = paragraph_items(parser.root, rules.get("container", "div.editor-content"))
    elif extractor == "accordion":
        items = []
        for item in select(parser.root, rules["item"]):
            questions = select(item, rules["question"])
            answers = select(item, rules["answer"])
            if not questions or not answers:
                raise ValueError("A FAQ item is missing its question or answer container.")
            items.append((questions[0], answers[0], ""))
    else:
        raise ValueError(f"Unsupported FAQ extractor: {extractor}")
    for question_node, content, section in items:
        question, answer = clean_text(question_node), clean_text(content)
        if extractor == "qa_paragraphs":
            question = re.sub(r"^Q[\s.:：]+", "", question)
            answer = re.sub(r"^A[\s.:：]+", "", answer)
        if not question or not answer:
            raise ValueError("A FAQ contains no extractable question or answer text.")
        tables = []
        for table in content.find_all("table"):
            rows = []
            for row in table.find_all("tr"):
                cells = [{"text": clean_text(cell), "rowspan": cell.attrs.get("rowspan", "1"),
                          "colspan": cell.attrs.get("colspan", "1")}
                         for cell in row.children if isinstance(cell, Node) and cell.tag in {"td", "th"}]
                if cells:
                    rows.append(cells)
            tables.append({"rows": rows})
        links = [{"text": clean_text(link), "url": urljoin(source_url, link.attrs["href"])}
                 for link in content.find_all("a")
                 if link.attrs.get("href") and urljoin(source_url, link.attrs["href"]).startswith(("http://", "https://"))]
        images = [{"saved_src": image.attrs.get("src", ""), "alt": image.attrs.get("alt", "")}
                  for image in content.find_all("img")]
        records.append({
            "id": f"bnbu_source_faq_{len(records) + 1:03d}",
            "question": question, "answer": answer,
            "source_title": source_title, "source_url": source_url,
            "links": links, "tables": tables, "images": images,
            "needs_review": True,
        })
        if section:
            records[-1]["source_section"] = section
    if not records:
        raise ValueError("No FAQ items found. Check the configured item/question/answer selectors.")
    return {"source_title": source_title, "source_url": source_url,
            "language": "zh", "record_count": len(records), "records": records}


def main():
    argument_parser = argparse.ArgumentParser(description=__doc__)
    argument_parser.add_argument("input", type=Path)
    argument_parser.add_argument("output", type=Path)
    argument_parser.add_argument("--source-url")
    arguments = argument_parser.parse_args()
    document = extract(arguments.input.read_text(encoding="utf-8-sig"), arguments.source_url)
    document["source_file"] = str(arguments.input.resolve())
    document["extracted_at"] = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Extracted {document['record_count']} FAQ records to {arguments.output}.")
    print("Review and translate the source records before adding them to the English chatbot knowledge base.")


if __name__ == "__main__":
    main()
