# BNBU API

Run from the project directory using `python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload`.

- GET /api/health: status, initialized, knowledge_base_ready, entry_count, generation (enabled, model, configured). Configuration status is not a live connection check and contains no API keys.
- GET /api/knowledge-base: entry_count, categories with subcategory counts.
- POST /api/chat: message (1–2000 characters after trimming), optional session_id accepted for client compatibility. The server is stateless.

Example request:

```json
{"message": "How can I apply for undergraduate admission?"}
```

Responses contain response, success, sources, matched, answer_mode (faq / document / generated / fallback), retrieval (faq_count / document_chunk_count), and optional error. Sources contain id, category, subcategory, source_title and source_url. Policy sources also carry evidence_type=document, document_id, section and the applicable academic-year label when known. These are retrieved sources, not independently verified citations for each generated sentence.

An empty knowledge base returns HTTP 200 with matched=false, sources=[], and the fallback answer. Invalid requests return 422. Missing or invalid knowledge base data returns 503. Health checks never call a model.

The new application uses HTTP, not the legacy console/chat WebSocket endpoints. CORS defaults to localhost:3000 and 127.0.0.1:3000; configure BNBU_CORS_ORIGINS for another frontend origin. Vite proxies /api to localhost:8000. VITE_API_URL can override the frontend API base.


When generation is disabled or fails, document matches return the selected English source passages, their applicable year, scope and shared eligibility/selection/restriction context. Mixed matches retain FAQ answers and policy passages. No model is required for this extractive response, and it is not labelled as a generated answer.
