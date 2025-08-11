from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
import requests
import json
from typing import List, Optional
import os
import re

# RAG support imports
import chromadb
from sentence_transformers import SentenceTransformer
try:
    from setup_knowledge_base import index_path
except Exception:
    index_path = None
try:
    from tools.solution_generator import load_spec_from_json, generate_unpacked, zip_dir
except Exception:
    load_spec_from_json = None
    generate_unpacked = None
    zip_dir = None
try:
    from tools.workbook_parser import parse_workbook_to_spec
except Exception:
    parse_workbook_to_spec = None
try:
    from tools.packer import pack_unpacked_to_zip
except Exception:
    pack_unpacked_to_zip = None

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


@app.post("/solutions/generate")
async def generate_solution(spec: dict):
    if not (load_spec_from_json and generate_unpacked and zip_dir):
        raise HTTPException(status_code=500, detail="solution generator not available")
    try:
        import tempfile
        from pathlib import Path
        s = load_spec_from_json(spec)
        tmp_root = Path(tempfile.mkdtemp(prefix="unpacked_"))
        out_dir = tmp_root / f"{s.unique_name}_unpacked"
        generate_unpacked(s, out_dir)
        zip_bytes = zip_dir(out_dir)
        headers = {"Content-Disposition": f"attachment; filename={s.unique_name}_unpacked.zip"}
        return StreamingResponse(iter([zip_bytes]), media_type="application/zip", headers=headers)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"generate error: {e}")


# ------------------- Requirements: analyze + spec generation -------------------

class AnalyzeRequest(BaseModel):
    folder: str
    model: Optional[str] = None
    unique_name: Optional[str] = None
    friendly_name: Optional[str] = None
    publisher_prefix: Optional[str] = "new"


def _ollama_complete(prompt: str, model: Optional[str] = None, timeout: int = 90) -> str:
    """Call local Ollama to complete a prompt (non-stream)."""
    mdl = model or "mistral:7b"
    payload = {"model": mdl, "prompt": prompt, "stream": False}
    r = requests.post(OLLAMA_URL, json=payload, timeout=timeout)
    if not r.ok:
        raise RuntimeError(f"ollama http {r.status_code}: {r.text}")
    data = r.json()
    return data.get("response", "")


def _collect_folder_texts(folder: str, max_chars: int = 120_000) -> List[tuple[str, str]]:
    """Use the indexer's readers to extract text from supported files under a folder."""
    from setup_knowledge_base import SUPPORTED_EXTS, read_text_for_path  # type: ignore
    items: List[tuple[str, str]] = []
    for root, _, files in os.walk(folder):
        for fn in files:
            if not any(fn.lower().endswith(ext) for ext in SUPPORTED_EXTS):
                continue
            fpath = os.path.join(root, fn)
            try:
                parts = read_text_for_path(fpath)
            except Exception:
                continue
            for name, text in parts.items():
                if not text:
                    continue
                items.append((name, text))
    # Trim total size
    total = 0
    kept: List[tuple[str, str]] = []
    for name, text in items:
        if total >= max_chars:
            break
        slice_text = text[: max(0, max_chars - total)]
        kept.append((name, slice_text))
        total += len(slice_text)
    return kept


def _extract_json_spec(text: str) -> Optional[dict]:
    """Extract a JSON object from model output (prefer fenced ```json blocks)."""
    # fenced json
    m = re.search(r"```json\s*(\{[\s\S]*?\})\s*```", text, re.IGNORECASE)
    if m:
        try:
            return json.loads(m.group(1))
        except Exception:
            pass
    # any first {...}
    m2 = re.search(r"(\{[\s\S]*\})", text)
    if m2:
        try:
            return json.loads(m2.group(1))
        except Exception:
            pass
    return None


@app.post("/requirements/analyze")
async def analyze_requirements(req: AnalyzeRequest):
    if not os.path.isdir(req.folder):
        raise HTTPException(status_code=400, detail=f"folder not found: {req.folder}")
    try:
        items = _collect_folder_texts(req.folder)
        if not items:
            raise HTTPException(status_code=400, detail="no readable files in folder")

        # Build prompt
        hdr = (
            "You are a senior Dynamics 365 solution architect.\n"
            "Given the requirement log content below, do two things:\n"
            "1) Produce a concise HTML summary (h2, h3, ul/ol) of the requirements, entities, fields, and integrations.\n"
            "2) Produce a valid JSON SolutionSpec object matching this schema: {\n"
            "  unique_name: string, friendly_name: string, version?: string, publisher_prefix: string,\n"
            "  entities: [{ logical_name: string, display_name?: string, description?: string,\n"
            "              attributes: [{ logical_name: string, display_name?: string, data_type: string, required?: boolean, description?: string }] }]\n"
            "}.\n"
            "Return the HTML first, then a fenced ```json block with only the JSON object.\n"
        )
        body_parts = []
        for name, text in items[:20]:  # cap file count in prompt
            body_parts.append(f"\n\n### File: {name}\n{text}\n")
        prompt = hdr + "\n".join(body_parts)

        raw = _ollama_complete(prompt, req.model)

        # Split html and json
        spec_json = _extract_json_spec(raw)
        if not spec_json:
            # Fallback: if there's a single Excel workbook in folder, parse it deterministically
            if parse_workbook_to_spec is not None:
                xlsx = None
                for root, _, files in os.walk(req.folder):
                    for fn in files:
                        if fn.lower().endswith(".xlsx"):
                            xlsx = os.path.join(root, fn)
                            break
                    if xlsx:
                        break
                if xlsx:
                    spec = parse_workbook_to_spec(
                        xlsx,
                        unique_name=req.unique_name or "auto_solution",
                        friendly_name=req.friendly_name or "Auto Solution",
                        publisher_prefix=req.publisher_prefix or "new",
                    )
                    spec_json = {
                        "unique_name": spec.unique_name,
                        "friendly_name": spec.friendly_name,
                        "version": spec.version,
                        "publisher_prefix": spec.publisher_prefix,
                        "entities": [
                            {
                                "logical_name": e.logical_name,
                                "display_name": e.display_name,
                                "description": e.description,
                                "attributes": [
                                    {
                                        "logical_name": a.logical_name,
                                        "display_name": a.display_name,
                                        "data_type": a.data_type,
                                        "required": a.required,
                                        "description": a.description,
                                    }
                                    for a in e.attributes
                                ],
                            }
                            for e in spec.entities
                        ],
                    }
            if not spec_json:
                # minimal empty spec
                spec_json = {
                    "unique_name": req.unique_name or "auto_solution",
                    "friendly_name": req.friendly_name or "Auto Solution",
                    "version": "1.0.0.0",
                    "publisher_prefix": req.publisher_prefix or "new",
                    "entities": [],
                }
        else:
            # enforce required fields
            spec_json.setdefault("unique_name", req.unique_name or "auto_solution")
            spec_json.setdefault("friendly_name", req.friendly_name or spec_json["unique_name"]) 
            spec_json.setdefault("version", "1.0.0.0")
            spec_json.setdefault("publisher_prefix", req.publisher_prefix or "new")

        # crude html extraction: take everything before the ```json block
        html = raw
        fenced = re.search(r"(.*)```json", raw, re.IGNORECASE | re.DOTALL)
        if fenced:
            html = fenced.group(1).strip()
        # If html doesn't look like HTML, wrap in <pre>
        if "<" not in html:
            html = f"<pre>{html}</pre>"

        return {"summary_html": html, "spec": spec_json, "files": [n for n, _ in items], "chars": sum(len(t) for _, t in items)}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"analyze error: {e}")


@app.post("/requirements/generate_zip")
async def generate_from_requirements(req: AnalyzeRequest):
    """Analyze a folder and return a generated unpacked solution ZIP."""
    if not (load_spec_from_json and generate_unpacked and zip_dir):
        raise HTTPException(status_code=500, detail="solution generator not available")
    if not os.path.isdir(req.folder):
        raise HTTPException(status_code=400, detail=f"folder not found: {req.folder}")
    try:
        # Reuse analyze flow for spec
        items = _collect_folder_texts(req.folder)
        if not items:
            raise HTTPException(status_code=400, detail="no readable files in folder")
        hdr = (
            "You are a senior Dynamics 365 solution architect.\n"
            "Given the requirement log content below, produce only a valid JSON SolutionSpec object. No prose, no markdown.\n"
        )
        body_parts = []
        for name, text in items[:20]:
            body_parts.append(f"\n\n### File: {name}\n{text}\n")
        prompt = hdr + "\n".join(body_parts)
        raw = _ollama_complete(prompt, req.model)
        spec_json = _extract_json_spec(raw) or {
            "unique_name": req.unique_name or "auto_solution",
            "friendly_name": req.friendly_name or "Auto Solution",
            "version": "1.0.0.0",
            "publisher_prefix": req.publisher_prefix or "new",
            "entities": [],
        }
        spec_json.setdefault("unique_name", req.unique_name or "auto_solution")
        spec_json.setdefault("friendly_name", req.friendly_name or spec_json["unique_name"]) 
        spec_json.setdefault("version", "1.0.0.0")
        spec_json.setdefault("publisher_prefix", req.publisher_prefix or "new")

        s = load_spec_from_json(spec_json)
        import tempfile
        from pathlib import Path
        tmp_root = Path(tempfile.mkdtemp(prefix="unpacked_"))
        out_dir = tmp_root / f"{s.unique_name}_unpacked"
        generate_unpacked(s, out_dir)
        zip_bytes = zip_dir(out_dir)
        headers = {"Content-Disposition": f"attachment; filename={s.unique_name}_unpacked.zip"}
        return StreamingResponse(iter([zip_bytes]), media_type="application/zip", headers=headers)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"generate from requirements error: {e}")


@app.post("/requirements/generate_packed_zip")
async def generate_packed_solution(req: AnalyzeRequest):
    """Parse workbook -> generate unpacked -> pack to an importable solution ZIP, stream back."""
    if not (load_spec_from_json and generate_unpacked and zip_dir):
        raise HTTPException(status_code=500, detail="solution generator not available")
    if pack_unpacked_to_zip is None:
        raise HTTPException(status_code=500, detail="packer not available: install pac or provide SolutionPackager.exe")
    if not os.path.isdir(req.folder):
        raise HTTPException(status_code=400, detail=f"folder not found: {req.folder}")
    try:
        # Choose workbook
        xlsx = None
        for root, _, files in os.walk(req.folder):
            for fn in files:
                if fn.lower().endswith(".xlsx"):
                    xlsx = os.path.join(root, fn)
                    break
            if xlsx:
                break
        if not xlsx or parse_workbook_to_spec is None:
            raise HTTPException(status_code=400, detail="no workbook (.xlsx) found or parser unavailable")

        spec = parse_workbook_to_spec(
            xlsx,
            unique_name=req.unique_name or "auto_solution",
            friendly_name=req.friendly_name or "Auto Solution",
            publisher_prefix=req.publisher_prefix or "new",
        )
        import tempfile
        from pathlib import Path
        tmp_root = Path(tempfile.mkdtemp(prefix="unpacked_"))
        out_dir = tmp_root / f"{spec.unique_name}_unpacked"
        generate_unpacked(spec, out_dir)

        # Pack using pac or SolutionPackager
        packed_path = tmp_root / f"{spec.unique_name}.zip"
        pack_unpacked_to_zip(str(out_dir), str(packed_path), managed=False)
        headers = {"Content-Disposition": f"attachment; filename={spec.unique_name}.zip"}
        data = packed_path.read_bytes()
        return StreamingResponse(iter([data]), media_type="application/zip", headers=headers)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"generate packed error: {e}")
