# BNBU Knowledge Base

The production knowledge base contains English content only. Chinese originals are retained for verification and traceability. Retrieval combines English FAQs and English policy documents. Entry counts below refer only to `faq.json`; another 5 scholarship and financial aid policies are stored in `documents/` and indexed as 79 English section chunks. Original official pages remain in `raw/` and are excluded from retrieval. See `DOCUMENTS.md` for detailed update instructions.

The production FAQ file is `faq.json`, currently containing 53 English FAQs retrieved alongside the English document index. The template `faq.template.json` is excluded from retrieval and must not be used directly as production content.

A separate link FAQ provides the handbook for the 2026 intake at `https://ar.bnbu.edu.cn/info/1020/4237.htm` (Undergraduate Handbook 2026-2027, applicable to students entering in 2026). The source URL was confirmed from saved HTML provided by the user. This entry retains only the link and does not fetch page details, curriculum content, or attachments; its configuration uses `link_only`. The general handbook answer also provides this year-specific entry point without treating it as the handbook for the 2027 intake.

Of the FAQs, 17 come from the English international student FAQ, 15 are selected questions split out and translated from the Chinese admissions FAQ, and 1 combines both sources to explain undergraduate application routes. Combined FAQs retain additional references in `supporting_sources`, displayed in the interface's source area. Each entry retains `source_file`, `source_record_id`, an English source title, collection date, applicant scope, and any applicable year explicitly stated in the source. Original Chinese titles and text remain in raw source files. Records without a stated year use `applicable_year: null`; the collection year is not treated as the applicable year.

Another 5 campus FAQs use the foundation's campus construction overview, official campus map, and photo pages. The Chinese construction source remains in `raw/campus/`; only the prepared English text enters the FAQ. Maps and photos are stored as entry links only. Images are not downloaded, and building locations are not inferred from images. Statements such as an expected Phase II opening in 2025 are labeled as historical plans and do not prove current completion.

Another 9 English accommodation FAQs cover the total number of residential colleges, names for both phases, residence management support, room types and bed dimensions for both phases, shared facilities, and comparisons. Sources are three English Student Affairs Office pages, with snapshots retained in `raw/accommodation/`. Residential college community counts and physical residence building counts are explained separately, and facilities are labeled by phase. Evidence is still missing for accommodation applications, room allocation, laundry charges, and facility opening hours.

Programme information adds 5 FAQs: an overview of the international admissions directory and programme lists for the four faculties. The existing handbook entry FAQ has also been updated. Sources are stored in `raw/programmes/`. The directory explicitly covers the 32 programmes listed on the international admissions page (9+6+8+9); it is not an unconditional admissions commitment for all years or applicant categories. The handbook index has been saved, but detailed handbook content has not been imported.

FAQ category counts are: admissions 23, tuition and scholarships 2, programmes 11, accommodation 11, and facilities/learning support 6. The FAQ tuition category currently covers tuition only; scholarships are covered by the separate English policy index. The facilities category includes English learning support, an overview of campus buildings, and reference links, but lacks specific opening hours and usage procedures for the library, sports facilities, and dining services. The programmes category includes the 32 programmes from the international admissions page and their affiliations with the four faculties. Additional tourism management-related programmes and Applied Translation listed on faculty homepages have their scope stated separately. Programme descriptions, curriculum details, and credit requirements have not yet been extracted and still need to be added.

FAQ source pages are listed in `config/faq_sources.json`. See `config/README.md` for configuration instructions. Running `python scripts/extract_faq_pages.py --fetch` requests enabled URLs online, saves HTML, and extracts content. Without `--fetch`, it reads local snapshots only. Per-page JSON containing original text is written to `knowledge_base/raw/extracted/` and still requires English preparation and review before entering the production knowledge base.

## Adding Entries

1. Prepare English questions and answers from official public university webpages or documents. Optionally retain original text in `raw/`.
2. Follow the template and add complete records to the array in `faq.json`. The suggested initial target is 30–50 entries covering the five categories.
3. Required fields: `id`, `category`, `subcategory`, `question`, `answer`, `source_title`, and `source_url`.
4. `alternative_questions` is an optional array of English question variants. `applicable_year` is a four-digit year string or `null`; `collected_at` is a collection date string. Use `international`, `mainland`, or `all` for `applicant_group`.
5. Use unique IDs, actual official source links, and verified English answers. Do not add template placeholders to the production file.
6. Saved changes are read automatically on the next request. Category counts refresh when the page regains focus or a message is sent.

Category values must be:

| category | Scope |
| --- | --- |
| admissions | Admissions |
| tuition_scholarships | Tuition and scholarships |
| programmes | Undergraduate programmes |
| accommodation | Accommodation |
| facilities | Campus facilities |

You may define `subcategory` values such as `entry_requirements`, `application_process`, `tuition_fees`, `scholarships`, `room_types`, and `library`. Keep spelling consistent within each subcategory.

Each FAQ should focus on one question. Clearly state the scope of rules that differ by year, applicant category, or programme instead of combining them into one unconditional answer. The collection date is not the source's applicable year.

## FAQ Retrieval and Limitations

The system matches English terms in questions and `alternative_questions`, with limited synonym normalization. Categories and subcategories help rank results. All categories can participate in retrieval, so one question may match both tuition and accommodation information. At most 3 entries are returned; insufficient relevance produces a fixed fallback response.

Before retrieval, the system automatically builds a vocabulary from English FAQs, policy titles, and policy text. Unmatched words undergo edit-distance fuzzy matching, including adjacent letter transpositions. There is no predefined typo correction table; new knowledge base vocabulary automatically becomes eligible. Ordinary words require similarity of at least 0.85. For words of 8 or more letters, a complete prefix missing no more than 2 trailing letters may use a threshold of 0.80. Words of 5–7 letters allow at most 1 edit; longer words allow at most 2. If two distinct candidates differ in similarity by less than 0.08, the original word is retained. Known words, short abbreviations, numbers, and full URLs are not rewritten. Fuzzy matching handles spelling tolerance rather than semantic retrieval; academic year, applicant category, and accommodation phase filters still apply. The original user question displayed in the chat and sent to the model remains unchanged.

When a question explicitly names an applicant group, records exclusive to the other group are excluded. When a question specifies a year, only records explicitly supporting that year can match; records with unknown years are not automatically applied. The words `where` and `when` remain part of retrieval to avoid returning fee information for location or date questions solely because the topic matches. Known applicant scope and year are displayed in the source area.

This is lightweight FAQ retrieval rather than vector semantic search. Test matching with real questions and paraphrases, and add `alternative_questions` as needed. Current thresholds do not guarantee a match for every complex question. Conversation history is not used to complete questions, so questions should be self-contained.

Source URLs receive basic format validation, which does not prove that the content comes from an official university source. Content maintainers must manually verify sources, facts, and applicable dates. Include only information suitable for public display in the production knowledge base.

Optional generation mode sends only retrieved records to the model and instructs it to answer from that evidence alone. The source area shows the retrieved evidence, but generated content still requires checking. The model is not called when retrieval finds no match.

## English Generation Prompts

Model prompts are maintained separately in `api/prompts.py`. System instructions are in English and require English answers at all times. The question and retrieval results are passed in a separate JSON message, retaining source and applicable-year metadata.

The prompts instruct the model to check whether candidate records answer the current question, combine evidence across categories, identify missing information when only part of a question is supported, and return a consistent fallback when no answer is supported. Answers should preserve amounts, currencies, periods, years, and applicant scope, and explain conflicts. Links are displayed by the frontend and must not be invented by the model.

These are generation constraints, not guarantees of model behavior. After expanding the production knowledge base, validate real questions across all five categories, paraphrases, questions spanning categories, year differences, and out-of-scope questions before deciding whether to adjust retrieval thresholds or add semantic retrieval. Generation prompts are not applied in direct FAQ mode or when the model is unavailable, so English output also depends on the FAQ answers themselves being in English.
