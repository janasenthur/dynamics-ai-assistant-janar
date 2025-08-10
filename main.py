from fastapi import FastAPI, HTTPException, UploadFile, File
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
import requests
import json
from typing import List, Optional

# RAG support imports
import chromadb
from sentence_transformers import SentenceTransformer
try:
    from setup_knowledge_base import index_path
except Exception:
    index_path = None

app = FastAPI(title="Dynamics AI Assistant")

# Enable CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ollama API endpoints
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_TAGS_URL = "http://localhost:11434/api/tags"

@app.get("/")
async def root():
    return {"message": "Dynamics AI Assistant Backend Running"}

class ChatRequest(BaseModel):
    message: str
    model: str | None = None
    rag: bool | None = False
    top_k: int | None = 5


@app.post("/chat")
async def chat_with_ai(query: ChatRequest):
    try:
        model = query.model or "mistral:7b"  # faster default
        # Optional RAG: retrieve top chunks and prepend as context
        prompt = query.message
        if query.rag:
            emb = _embedder.encode([query.message]).tolist()
            res = _collection.query(query_embeddings=emb, n_results=int(query.top_k or 5))
            docs = res.get("documents", [[]])[0]
            ctx = "\n---\n".join((docs or [])[: int(query.top_k or 5)])
            if ctx.strip():
                prompt = f"You are a helpful assistant. Use the provided context to answer succinctly. If not in context, say you don't know.\n\nContext:\n{ctx}\n\nQuestion: {query.message}\nAnswer:"

        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False
        }
        # 60s timeout to allow local generation on larger models
        response = requests.post(OLLAMA_URL, json=payload, timeout=60)
        if response.ok:
            data = response.json()
            if "response" in data:
                return {"response": data["response"]}
            raise HTTPException(status_code=500, detail="Invalid response from model")
        # Include Ollama's error body for debugging in the frontend
        raise HTTPException(status_code=500, detail=f"AI model error: {response.status_code} {response.text}")
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/health")
async def health():
    """Lightweight health check for backend and Ollama availability."""
    try:
        # 3s timeout for a quick ping to list models
        r = requests.get(OLLAMA_TAGS_URL, timeout=3)
        if r.ok:
            return {"status": "ok", "ollama": "reachable", "models": [m.get("name") for m in r.json().get("models", [])]}
        return {"status": "degraded", "ollama": f"http {r.status_code}"}
    except Exception as e:
        return {"status": "degraded", "ollama": f"unreachable: {e}"}


@app.get("/models")
async def list_models():
    try:
        r = requests.get(OLLAMA_TAGS_URL, timeout=5)
        if r.ok:
            return {"models": [m.get("name") for m in r.json().get("models", [])]}
        raise HTTPException(status_code=500, detail=f"ollama http {r.status_code}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class PullModelRequest(BaseModel):
    name: str


@app.post("/models/pull")
async def pull_model(req: PullModelRequest):
    try:
        url = "http://localhost:11434/api/pull"
        resp = requests.post(url, json={"name": req.name, "stream": False}, timeout=600)
        if resp.ok:
            return resp.json()
        raise HTTPException(status_code=500, detail=f"pull error: {resp.status_code} {resp.text}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

# ------------------- RAG: retrieval and upload -------------------

# Initialize Chroma and embeddings once
_chroma_client = chromadb.PersistentClient(path="./chroma_db")
_collection = _chroma_client.get_or_create_collection("dynamics_knowledge")
_embedder = SentenceTransformer("all-MiniLM-L6-v2")


class SearchRequest(BaseModel):
    query: str
    top_k: int = 5


@app.post("/search")
async def search_kb(req: SearchRequest):
    try:
        emb = _embedder.encode([req.query]).tolist()
        res = _collection.query(query_embeddings=emb, n_results=req.top_k)
        return {
            "ids": res.get("ids", [[]])[0],
            "documents": res.get("documents", [[]])[0],
            "metadatas": res.get("metadatas", [[]])[0],
            "distances": res.get("distances", [[]])[0],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"search error: {e}")


@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    if index_path is None:
        raise HTTPException(status_code=500, detail="upload not available: indexer not importable")
    try:
        # Persist to a temp path under uploads/
        import os
        from pathlib import Path
        os.makedirs("uploads", exist_ok=True)
        target = Path("uploads") / file.filename
        content = await file.read()
        with open(target, "wb") as f:
            f.write(content)
        chunks = index_path(str(target), doc_type="upload")
        return {"status": "ok", "filename": file.filename, "chunksIndexed": chunks}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"upload error: {e}")
