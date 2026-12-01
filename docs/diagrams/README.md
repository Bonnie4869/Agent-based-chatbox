# BNBU chatbot diagrams

These English diagrams describe the implemented system as of 29 November 2026.

| Diagram | Presentation image | Scalable image | Editable Mermaid |
| --- | --- | --- | --- |
| High-level system architecture | [PNG](system_architecture.png) | [SVG](system_architecture.svg) | [Source](system_architecture.mmd) |
| Level 1 data flow diagram | [PNG](data_flow_diagram.png) | [SVG](data_flow_diagram.svg) | [Source](data_flow_diagram.mmd) |

PNG images can be inserted into presentation slides or submitted as standalone figures. SVGs retain sharp text when resized. Mermaid sources describe the same logical components and flows; automatic Mermaid layout will differ from the presentation images. The `.drawing.json` files preserve the presentation layouts and text.

## Architecture explanation

Students and parents use the English React interface. FastAPI validates a question and invokes `AgentService`. Retrieval searches curated English FAQs and an English policy-section index using lexical matching, synonym concepts, scope filters and relevance scores. The selected evidence is passed to answer handling. When enabled and successful, the external GLM API produces an English answer from the question and retrieved evidence. The frontend displays the answer, source links.

Knowledge preparation is separate from chat requests. Manually invoked collectors read designated public university pages or saved HTML. Content is cleaned, reviewed and translated into English where needed. Curated FAQs are saved directly; English policy sections are split and indexed. The current corpus contains 53 FAQs and 5 policy documents represented by 79 English chunks. Policy retrieval currently covers scholarship and financial-aid material.

## DFD notation and process mapping

External entities are drawn as rectangles, processes as numbered rounded boxes, and local data stores as boxes with an extra vertical line. Arrows name the data being transferred, not a sequence of conditional decisions. The two bands distinguish preparation time from question-answering time; they are not separate deployments.

| Process / store | Implementation |
| --- | --- |
| 1.0 Collect sources | `scripts/extract_faq_pages.py`, `scripts/collect_scholarship_pages.py`, `scripts/collect_campus_pages.py`; source lists in `config/` |
| D1 Raw archive | `knowledge_base/raw/` |
| 2.0 Prepare English content | Manual curation / translation and review, preserving original source URLs and scope |
| D2 English FAQs | `knowledge_base/faq.json` |
| D3 English policies | `knowledge_base/documents/*.en.json` |
| 3.0 Build policy index | `scripts/build_document_index.py` and `api/document_store.py` |
| D4 Policy index | `knowledge_base/document_index.json` |
| 4.0 Handle chat request | React frontend and `api/main.py` |
| 5.0 Retrieve evidence | `api/knowledge_base.py` and `api/document_store.py` |
| 6.0 Compose answer | `api/agent_service.py` and `api/prompts.py` |

## Answer and data boundaries

- No sufficiently relevant evidence: return a fixed English fallback without calling GLM.
- Relevant evidence plus a successful enabled model call: return a generated answer.
- Generation disabled or unavailable: return available English FAQ text and/or English policy excerpts with official links. Policy passages retain their year, scope and restrictions and are not presented as a generated answer.
- Handbook, campus-map and photo references can provide a URL without extracting their detail pages, attachments or images.
- Only English records enter retrieved evidence. Chinese originals remain provenance material. Policy-index loading also checks hashes against raw and prepared English files; these checks do not add original-language text to the model prompt.
- Chat requests do not crawl websites. Retrieval uses no embedding model or vector database. The language model is not trained or fine-tuned by this project.
- Chat history is held in the browser; the backend currently sends the current question and evidence, without conversation history.
