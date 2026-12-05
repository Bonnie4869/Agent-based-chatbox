# BNBU API

Run from the project directory using `python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload`.

- GET /api/health: status, initialized, knowledge_base_ready, entry_count, generation (enabled, model, configured). Configuration status is not a live connection check and contains no API keys.
- GET /api/knowledge-base: entry_count, categories with subcategory counts.
- POST /api/chat: message (1–2000 characters after trimming), optional session_id accepted for client compatibility. The server is stateless.

Example request:

```json
{"message": "How can I apply for undergraduate admission?"}
```

Responses contain response, success, sources, matched, answer_mode (faq / document / generated / fallback / composite), answer_status (answered / partial / insufficient_evidence), parts, retrieval (faq_count / document_chunk_count), and optional error. Sources contain id, category, subcategory, source_title and source_url. Policy sources also carry evidence_type=document, document_id, section and the applicable academic-year label when known. These are retrieved sources, not independently verified citations for each generated sentence.

Explicit lists across topics are split into independent questions using English keyword rules. Phase I/II accommodation comparisons are split by requested room types, facilities, fees and location. Each part includes topic, title, question, optional phase/dimension, status, answer and source IDs referring to the top-level sources. The response text includes every part and explicitly marks missing evidence, so existing clients can display it without special rendering. Shared applicant-group and year constraints are retained. Comparison cells require evidence explicitly scoped to the relevant phase; general room rates are not assigned to a phase.

Compound answers use published FAQ text and policy excerpts without model calls, even when generation is enabled. They keep existing retrieval thresholds. Document excerpts are conservatively marked partial, and requests for "all" include a completeness limitation. All supported parts yield answered, mixed or incomplete coverage yields partial, and no supported parts yields insufficient_evidence with matched=false. Single questions retain their existing generation behavior and return parts=[]; their answer_status describes retrieval availability, not an independent audit of generated claims. Unsupported compound shapes and arithmetic/total-cost questions retain the existing single-question path.

Chat responses begin with the requested topics rather than a generic partial-answer warning. Missing information is named in the relevant section, and requests for "all" receive one brief completeness note at the end. Structured coverage status remains available to clients through answer_status and parts.

An empty knowledge base returns HTTP 200 with matched=false, sources=[], and the fallback answer. Invalid requests return 422. Missing or invalid knowledge base data returns 503. Health checks never call a model.

The new application uses HTTP, not the legacy console/chat WebSocket endpoints. CORS defaults to localhost:3000 and 127.0.0.1:3000; configure BNBU_CORS_ORIGINS for another frontend origin. Vite proxies /api to localhost:8000. VITE_API_URL can override the frontend API base.


When generation is disabled or fails, document matches return the selected English source passages, their applicable year, scope and shared eligibility/selection/restriction context. Mixed matches retain FAQ answers and policy passages. No model is required for this extractive response, and it is not labelled as a generated answer.
