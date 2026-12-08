# BNBU Information Chatbot

An English campus information chatbot for undergraduate applicants and their parents, with a React + TypeScript + Vite frontend, a FastAPI backend, and a local, hierarchical FAQ and policy knowledge base. The chatbot does not crawl websites during conversations.

## Getting Started

Requirements: Python 3.10+ and Node.js 18+. Run the following commands from the directory containing this README:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
```

Open another terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open [the chatbot](http://localhost:3000). API documentation is available at [http://localhost:8000/docs](http://localhost:8000/docs). Local FAQ answers do not require an API key; model generation uses the configuration below. When no matching content is found, the service returns a fixed English fallback response.

On Windows, you can also run `start_frontend.bat` from the project root to start the frontend. If PowerShell does not recognize npm, install Node.js LTS (which includes npm), then reopen the terminal. When Node.js is installed in its default location, the startup script can also handle an existing terminal whose PATH has not yet updated. If PowerShell blocks npm.ps1, use `npm.cmd run dev`.

## Updating the Knowledge Base

Edit `knowledge_base/faq.json`, using `knowledge_base/faq.template.json` and `knowledge_base/README.md` as references. The knowledge base currently contains 53 English FAQs: the original 33 entries covering admissions and related topics, 5 entries covering campus facilities, historical construction plans, location, and map and photo links, 9 accommodation entries covering residential college names, management support, and room types and facilities across both phases, and 5 entries covering programme listings and faculty affiliations. Entries retain their original sources and applicant and year scope. Photos and maps are provided as official page links; images are not downloaded. Scholarships are covered separately by the policy documents below. Detailed programme descriptions, curriculum requirements, facility opening hours, and booking rules still need to be added.

The hierarchy is `category → subcategory → FAQ`. Each request reads the latest FAQ file, so FAQ updates do not require indexing or a restart. Original scraped content can be kept in `knowledge_base/raw/`; storing files there does not automatically make them available for answers.

Long policy documents use a separate document index, currently containing 5 scholarship and financial aid policies split into 79 English section or paragraph chunks. Production FAQ and policy content is English only; Chinese originals are retained only in `knowledge_base/raw/` for traceability. English policies are stored in `knowledge_base/documents/` (2 official English documents and 3 prepared translations), with the document manifest in `config/document_sources.json`. After verifying the English content, sources, and scope metadata, run `python .\scripts\build_document_index.py` to build or update the index. See the [document knowledge base guide](knowledge_base/DOCUMENTS.md) for details. Retrieval uses local English keywords, without embeddings or a vector database.

## Zhipu GLM-4.7-Flash

The selected model is Zhipu GLM-4.7-Flash, with model generation enabled in `.env`. Obtain a key from the BigModel platform and set `ZHIPU_API_KEY` in the same file:

```dotenv
BNBU_GENERATE_ANSWERS=true
ZHIPU_API_KEY=your-bigmodel-key
OPENAI_BASE_URL=https://open.bigmodel.cn/api/paas/v4
BNBU_MODEL=glm-4.7-flash
```

Zhipu uses a separate `ZHIPU_API_KEY` and does not read the previous provider's `OPENAI_API_KEY`. The previous key has been retained. Restart the backend after saving the configuration. See the [official documentation](https://docs.bigmodel.cn/cn/guide/models/free/glm-4.7-flash) for the API format; free usage policies and rate limits are determined by the platform.

After configuring the key, run a connection test that does not depend on the production knowledge base:

```powershell
.venv\Scripts\python.exe scripts/check_model.py
```

This test sends only synthetic test messages. It does not upload the production knowledge base or print the key. The `generation.configured` field in `GET /api/health` indicates only that the required configuration is present; it does not confirm a successful connection.

The question and relevant FAQs are sent to the provider only when retrieval succeeds. If the key is missing, the request times out or is rate-limited, or the model returns an empty or truncated response, the service returns the original FAQ text. The backend model request timeout is 60 seconds, and the frontend waits up to 75 seconds. Keys are configured only on the backend. An empty knowledge base produces a fallback response without calling the model.

To switch back to FAQ-only mode, set `BNBU_GENERATE_ANSWERS=false`. Other compatible providers can still use `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `BNBU_MODEL`.

## Architecture

Standalone English system architecture and Level 1 data flow diagrams are available in [docs/diagrams](docs/diagrams/README.md), including PNG, SVG, and editable Mermaid source files.

```text
React English chat interface
  → POST /api/chat
  → FAQ retrieval + policy section retrieval (preserving applicant group, academic year, and eligibility context)
  → No match: fixed English fallback response
  → Match found: combine evidence → GLM generates an English answer from the source text
  → Model unavailable: return existing English FAQs and relevant English policy excerpts (including academic year, eligibility, and restrictions)
  → Answer + source links and policy sections

Official sources → manual preparation or offline crawling → knowledge_base/faq.json
Policy detail pages → raw source archive → English text in documents → section/paragraph chunks → document_index.json
```

The question-answering service is stateless. Chat history stays within the current page and is not sent to the model, so questions should be self-contained. Retrieval currently matches English terms and synonymous concepts rather than using vector search; paraphrased questions, questions spanning categories, and fallback behavior still require validation. The API's `retrieval` field reports FAQ and document chunk counts separately, while `answer_mode` distinguishes `generated`, `faq`, `document`, and `fallback` responses.

## API Endpoints

- `GET /api/health`: service and knowledge base status.
- `GET /api/knowledge-base`: record counts for the five categories and their subcategories.
- `POST /api/chat`: accepts `{"message":"How can I apply?"}` and returns `response`, `sources`, `matched`, and `answer_mode`.
- Empty, whitespace-only, and overly long questions return 422; invalid knowledge base formatting returns 503.
- The current interface does not use the legacy console WebSocket.

## Validation

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m unittest discover -s tests -v
cd frontend
npm run build
```

Tests use temporary directories and synthetic data. They do not write to the production knowledge base or access external models.
