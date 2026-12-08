# FAQ Page Extraction Configuration

Undergraduate application entry points are registered separately in `admissions_sources.json`. The `link_only` mode stores the admissions policy directory URL without extracting policy details. Run `python .\scripts\collect_campus_pages.py --config .\config\admissions_sources.json` to update the reference record. The general undergraduate application FAQ introduces the mainland Gaokao route first, followed by the international applicant route. Existing mainland and international admissions FAQs remain supporting sources.

Scholarship and financial aid announcements that require collection from a listing page followed by detail pages use the separate `scholarship_sources.json` configuration. See `SCHOLARSHIPS.md` for commands.

Campus construction sources and campus reference links are stored in `campus_sources.json`. Running `python .\scripts\collect_campus_pages.py --fetch` downloads HTML and extracts text only for pages with `mode: "article"`. Pages with `mode: "link_only"` only register a URL; their HTML is not requested. Maps and photos currently use `link_only`. Images, attachments, and map coordinates are neither downloaded nor parsed. Without `--fetch`, the script reads existing construction page snapshots. Output is stored in `knowledge_base/raw/campus/` and must be checked and prepared in English before being added to the production FAQ. Expected completion dates on construction pages are historical plans and do not establish that facilities are currently open.

Accommodation sources are listed in `accommodation_sources.json`, covering three English Student Affairs Office pages: Phase I facilities, Phase II facilities, and the residential college overview. To update online, run `python .\scripts\collect_campus_pages.py --config .\config\accommodation_sources.json --fetch`; omit `--fetch` for offline extraction. Sources are saved in `knowledge_base/raw/accommodation/`, without downloading images. After checking the sources, update the English FAQs, retain source records, and use `campus_phase` to specify `I`, `II`, or `all`. Keep room types and bed dimensions for each phase distinct, and distinguish residential college community counts from physical building counts.

Programme sources are listed in `programme_sources.json`, including the international admissions programme page, four faculty homepages, and the Academic Registry handbook index. To update online, run `python .\scripts\collect_campus_pages.py --config .\config\programme_sources.json --fetch`. Sources are stored in `knowledge_base/raw/programmes/`. Only HTML is downloaded, excluding images and handbook attachments. Raw faculty homepage and handbook index snapshots contain navigation text. Use only verified programme information when preparing production English FAQs; do not import entire raw pages directly into the knowledge base. Identify the source scope separately for the 32 programmes on the international admissions page and additional programmes on faculty homepages. Differences do not establish that a programme has stopped admitting students or that all applicants are eligible.

Pages for FAQ extraction are listed in the `pages` array in `faq_sources.json`. You can fetch them manually online or extract content offline from saved HTML. The chatbot does not access official websites during conversations.

Each page contains the following fields:

| Field | Purpose |
| --- | --- |
| id | Unique page identifier using lowercase English letters, digits, and underscores; also used as the output filename and FAQ ID prefix. |
| enabled | `true` includes the page in the current run; `false` skips it. |
| url | Original official page URL retained as the source, rather than a `download=true` link. |
| local_file | Location where HTML is saved during online fetching and read during offline extraction; online output must remain within `knowledge_base/raw/`. |
| language | Original source language, such as `zh` or `en`; content is not translated automatically. |
| extractor | `accordion` (default) handles collapsible FAQs; `qa_paragraphs` handles consecutive paragraphs beginning with Q/A. |
| selectors.item | Container for each question and answer, such as `li.item`. |
| selectors.question | Question within the container, such as `div.title`. |
| selectors.answer | Answer within the container, such as `div.content`. |
| selectors.container | Main content area for `qa_paragraphs` mode, such as `div.editor-content`. |

The parser currently supports selectors in the form `tag` or `tag.class`, rather than arbitrary CSS expressions. Inspect each page's HTML structure; a shared rule is not guaranteed to work for every official page. A rule mismatch is recorded as a failure, without falling back to saving all page navigation text.

## Workflow

1. Add the official page URL, HTML storage path, extraction method, and rules to the configuration.
2. Set `enabled: true` for pages to collect.
3. Run online fetching and extraction from the inner project directory:

```powershell
python .\scripts\extract_faq_pages.py --fetch
```

The script requests enabled URLs from the configuration and saves HTML snapshots and JSON after validating successful parsing. You do not need to save pages manually first. Each `--fetch` run requests enabled pages again. The script does not discover new links, crawl recursively, or call a language model automatically.

The default configuration is `config/faq_sources.json`. Use `--config` to select another configuration. To process previously downloaded snapshots offline, run:

```powershell
python .\scripts\extract_faq_pages.py
```

Without `--fetch`, the script does not access the network. If a file is missing, it prompts you to use `--fetch`.

Output is stored in the configured `output_dir`, which must be within `knowledge_base/raw/`. Each page produces one JSON file, and `extraction_report.json` records successful, failed, and disabled pages. Successful extraction updates the corresponding output. Existing output for a failed page is retained, so use the current report to determine whether the output is usable.

The Chinese admissions FAQ and English international student FAQ pages are currently enabled and validated. The international student page uses `qa_paragraphs` and `div.editor-content`. Other FAQ pages remain disabled until their extraction rules are verified.

Output retains original text, tables, and sources for review. It still needs English preparation, classification, and year verification before inclusion in the production `knowledge_base/faq.json`; it is not merged into the production knowledge base automatically.
