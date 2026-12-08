# Combined FAQ and Long-Form Policy Retrieval

The production knowledge base contains English content only. FAQs are stored in `faq.json`, English text for long-form policies is stored in `documents/*.en.json`, and the retrieval index split by section is stored in `document_index.json`. Original Chinese or bilingual pages are retained only in `raw/` for source verification and traceability. They are excluded from retrieval and are not sent to GLM as evidence.

## Update Workflow

1. Collect policy pages: `python .\scripts\collect_scholarship_pages.py --fetch`.
2. Prepare the English text in `documents/<id>.en.json`. Use the complete official English version when available and set `content_origin` to `official_english`. If only Chinese is available, translate it, verify amounts, eligibility, restrictions, and years, and set `content_origin` to `english_translation`. For awards without an official English name, use a descriptive translation and identify it as such in the text. The file must also contain `id`, `language: "en"`, `source_file`, `source_url`, `source_sha256`, and `text`. The hash is the SHA-256 of the original JSON file's complete bytes and can be obtained with PowerShell's `Get-FileHash`. It binds the content to a source version; it does not verify translation accuracy.
3. Register `source_file` (the original file), `content_file` (the English file), and `language: "en"` in `config/document_sources.json`. Verify the English title, applicant scope, continuing/new student scope, and applicable academic year. Use `null` when the applicable year is unspecified; do not substitute an arbitrary year mentioned in the text.
4. Build the index: `python .\scripts\build_document_index.py`.
5. Refresh the page and ask a question. No model retraining is required.

When the original source changes, recheck the English content and update its source hash before rebuilding the index. The service validates hashes for the original source and English content separately. A translation tied to an outdated source cannot simply be rebuilt into a new index. Both index construction and loading reject policy evidence containing Chinese text.

## Current Structure

The hierarchy is `category → English document → section → paragraph chunk`. Each chunk retains the English policy name, section, original source, academic year, applicable group, and eligibility and restriction context from the same document. English text supports headings such as `## Section Title` or Roman numeral headings such as `II. Eligibility`. Longer sections are split at paragraph boundaries without splitting individual rows of numerical tables. Only one English version of each policy is indexed.

The knowledge base currently contains 53 English FAQs and 5 policies comprising 79 English text chunks. Two policies use official English versions, and three use English translations prepared from Chinese sources. All original sources are retained. Image and attachment links remain in the raw collection files. The index processes extracted text only; it does not perform OCR or read attached PDFs. The added campus map and photo FAQs provide official page links without downloading media.

## Retrieval and Answers

FAQs use the existing English term matching. Document retrieval ranks English sections using English keywords and mappings between synonymous concepts, including award names, eligibility, amounts, applications, and concurrent awards. It uses neither embeddings nor a vector database and does not guarantee matches for every English paraphrase. The concept vocabulary helps locate information; it does not contain policy answers.

Both retrieval methods share a vocabulary extracted from English content. Unknown words undergo edit-distance fuzzy matching with similarity thresholds and ambiguity checks, supporting missing letters, incorrect letters, and adjacent letter transpositions. There is no fixed typo correction table. Scope filtering still runs after matching so spelling tolerance cannot bypass academic year, applicant group, or accommodation phase restrictions.

Each request combines at most 2 English FAQs and 3 English document chunks, or up to 3 FAQs when only FAQs are available. When a question explicitly names a scholarship, the corresponding policy document is prioritized. Eligibility and restriction context from the same policy is retained before the combined English evidence is sent to GLM. The English prompt requires the model to respect applicant group, year of study, and academic year restrictions, and distinguish official English text from prepared translations. Source links still point to the original official pages, even when those pages are available only in Chinese.

The API includes `retrieval.faq_count` and `retrieval.document_chunk_count`. Source fields `evidence_type=document`, `document_id`, and `section` identify specific policy excerpts. The frontend displays answers and official sources; answer types and retrieval counts remain available in the API for debugging.

- `generated`: GLM generates an answer from the retrieved information.
- `faq`: Returns English FAQ text directly when the model does not generate an answer or is unavailable. Mixed queries also display relevant English policy excerpts and sources.
- `document`: English policy evidence is found, but the model is unavailable or generation is disabled. The service directly displays retrieved English policy excerpts, academic years, applicable scope, selection criteria, restrictions, and official links. Shared conditions are displayed once per document rather than summarized by the model.
- `fallback`: There is insufficient relevant evidence, so the model is not called.

Example test questions:

- Can first-year students apply for the President's Honor Scholarship?
- How much is the President's Honor Award?
- Do I need to apply for the First Class Award?
- What tuition fees and scholarships are available?

Selection rules for 2025–2026 cannot be applied unconditionally as confirmed policy for other academic years. The system does not infer an individual student's award eligibility from recipient lists or award amounts. Index and prompt constraints still require validation with real questions and do not replace review of the original policies.
