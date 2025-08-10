# Dynamics AI Assistant (Public)

A local-first FastAPI + React assistant that can chat with local LLMs via Ollama and retrieve answers from your private, local knowledge base. This public repo intentionally excludes private knowledge base files and vector DB.

## Features
- FastAPI backend with Ollama proxy (/chat), health checks, and optional RAG.
- ChromaDB-based retrieval (/search) over your local documents.
- File upload (/upload) to index documents on demand.
- React UI with chat, search, RAG toggle, and model management (list/pull).
- Electron packaging for a desktop app.

## What’s excluded from the repo
- knowledge_base/* (your private docs)
- chroma_db/* (your vector DB)
- uploads/* (temporary files)

Use your own local materials without committing them.

## Getting started
1. Install prerequisites
   - Python 3.10+
   - Node 18+
   - Ollama (https://ollama.com)
2. Python deps
   - Create a venv and install requirements: `pip install -r requirements.txt`
3. Start backend
   - `uvicorn main:app --host 0.0.0.0 --port 8000`
4. Frontend
   - `cd frontend && npm install && npm start`
5. Optional Electron
   - `npm run build` then `npm run electron` (in the `frontend` folder)

## Indexing your knowledge base
- Place files under `knowledge_base/` (not committed) and run `python setup_knowledge_base.py`.
- Or drag-and-drop/upload a file in the UI to index it.

## Security & Privacy
- All data stays local. The public repo never includes your docs or DB.

## License
- See LICENSE (add your own).
