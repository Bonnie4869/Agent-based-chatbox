# Collecting Scholarship and Financial Aid Detail Pages

The configuration file is `config/scholarship_sources.json`. The entry point is the Student Affairs Office scholarship and financial aid announcements page. This page is an article listing, so FAQ question and answer selectors do not apply.

Run the following command from the inner project directory:

```powershell
python .\scripts\collect_scholarship_pages.py --fetch
```

The script reads `a.pro-title` links from the entry page online, restricting collection to the same website and the configured detail path. Title keywords select policy introductions, selection or implementation rules, and scholarship and financial aid overview tables, while excluding published name lists. By default, it collects at most 6 detail pages, without automatically following pagination or crawling recursively.

Use `index_url` to change the entry point, `include_title_keywords` and `exclude_title_keywords` to filter articles, `max_detail_pages` to control the number of pages, and `detail_content_selector` to identify the main content area. The current website uses `div.v_news_content`. New page structures require validation.

HTML snapshots and per-page JSON files are saved in `knowledge_base/raw/scholarships/`. Collection status is recorded in `collection_report.json`. Omit `--fetch` to extract content again from local snapshots.

The JSON includes the detail page source, listing page entry point, body text, attachment links, images, and years mentioned in the text. `year_mentions` only records years appearing in the text; it does not establish the policy's applicable year. Images and PDF attachments are not automatically processed with OCR or parsed and require further inspection. All collected documents are marked `needs_review`; they have not yet been translated, converted into FAQs, or added to the production knowledge base.

When preparing English FAQs, use the specific policy detail page as `source_url` and verify the applicable academic year, current students' year of study, new or continuing student status, and applicant requirements. Do not treat scholarships for continuing students as entrance scholarships for new students, or infer general eligibility from award recipient lists.
