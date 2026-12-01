"""BNBU HTTP API: knowledge is read locally, never crawled at query time."""
import logging
import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from api.agent_service import AgentService
from api.knowledge_base import DEFAULT_PATH
from api.models import ChatRequest, ChatResponse

load_dotenv(DEFAULT_PATH.parents[1] / ".env")
logger = logging.getLogger(__name__)
app = FastAPI(title="BNBU Information Chatbot", version="2.0.0")
app.add_middleware(CORSMiddleware,
    allow_origins=[x.strip() for x in os.getenv("BNBU_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if x.strip()],
    allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
service = AgentService()

def load_entries():
    try:
        return service.knowledge_base.load()
    except (OSError, ValueError, TypeError):
        logger.exception("Unable to load the knowledge base")
        raise HTTPException(503, "The knowledge base is unavailable. Check its JSON format and required fields.")


def load_documents():
    try:
        return service.document_store.load()
    except (OSError, ValueError, TypeError, KeyError):
        logger.exception('Unable to load the document index')
        raise HTTPException(503, 'The policy index is unavailable or outdated. Rebuild the document index.')

@app.get("/")
@app.get("/api/health")
def health():
    entries = load_entries()
    documents = load_documents()
    return {"status": "ok", "initialized": True, "knowledge_base_ready": bool(entries or documents['chunks']),
            "entry_count": len(entries), "document_count": len(documents['documents']),
            "document_chunk_count": len(documents['chunks']), "generation": service.generation_status()}

@app.get("/api/knowledge-base")
def knowledge_base_overview():
    result = service.knowledge_base.overview(load_entries())
    documents = load_documents()
    result.update(document_count=len(documents['documents']), document_chunk_count=len(documents['chunks']))
    for category in result['categories']:
        category['document_count'] = sum(d['category'] == category['id'] for d in documents['documents'])
    return result

@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    # FastAPI runs synchronous endpoints in its worker pool.
    try:
        return service.process_user_input(request.message)
    except (OSError, ValueError, TypeError, KeyError):
        logger.exception("Unable to answer from the knowledge base")
        raise HTTPException(503, "The knowledge base is unavailable. Please contact the project maintainer.")

