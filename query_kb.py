import sys
from typing import List

import chromadb
from sentence_transformers import SentenceTransformer


def get_collection(path: str = "./chroma_db", name: str = "dynamics_knowledge"):
    client = chromadb.PersistentClient(path=path)
    try:
        return client.get_collection(name)
    except Exception:
        # Collection might not exist yet
        return None


def search(query: str, top_k: int = 5) -> None:
    collection = get_collection()
    if collection is None:
        print("Collection 'dynamics_knowledge' not found. Run setup_knowledge_base.py first.")
        return

    model = SentenceTransformer("all-MiniLM-L6-v2")
    embedding = model.encode([query]).tolist()

    res = collection.query(query_embeddings=embedding, n_results=top_k)

    ids: List[List[str]] = res.get("ids", [[]])
    docs: List[List[str]] = res.get("documents", [[]])
    metas: List[List[dict]] = res.get("metadatas", [[]])
    distances: List[List[float]] = res.get("distances", [[]])

    if not ids or not ids[0]:
        print("No results.")
        return

    print(f"Top {len(ids[0])} results for: {query}\n")
    for i, _id in enumerate(ids[0]):
        meta = metas[0][i] if metas and metas[0] and i < len(metas[0]) else {}
        doc = docs[0][i] if docs and docs[0] and i < len(docs[0]) else ""
        dist = distances[0][i] if distances and distances[0] and i < len(distances[0]) else None
        sim = (1 - dist) if dist is not None else None
        src = meta.get("source_path") or meta.get("path") or meta.get("source") or "(unknown)"
        ck = meta.get("chunk_index")
        header = f"[{i+1}] {_id}"
        if sim is not None:
            header += f"  sim={sim:.3f}"
        print(header)
        print(f"    source: {src}  chunk: {ck}")
        # print first line of the chunk for context
        preview = (doc or "").strip().splitlines()[:2]
        for line in preview:
            print(f"    {line}")
        print()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python query_kb.py \"your question\" [top_k]")
        sys.exit(1)
    q = sys.argv[1]
    k = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    search(q, k)
