# Quick start

See [README.md](README.md) for setup and optional model configuration.

1. Install backend dependencies: `python -m pip install -r requirements.txt`.
2. Run backend: `python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload`.
3. In another terminal: `cd frontend`, `npm ci`, then `npm run dev`.
4. Open http://localhost:3000.
5. Add verified English FAQ records to `knowledge_base/faq.json`, following [the knowledge base guide](knowledge_base/README.md).

An empty knowledge base is valid and produces a fallback answer. No API key or live crawler is required.

