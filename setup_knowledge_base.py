import os
import hashlib
from pathlib import Path
from typing import Iterable, List, Tuple, Dict

from zipfile import ZipFile

import chromadb
from sentence_transformers import SentenceTransformer
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Optional imports (available if installed)
try:
    from pypdf import PdfReader  # Text-based PDF extraction
except Exception:
    PdfReader = None
try:
    import fitz  # PyMuPDF for rasterizing PDFs
except Exception:
    fitz = None
try:
    import pytesseract  # OCR wrapper; requires Tesseract binary installed
except Exception:
    pytesseract = None
try:
    from PIL import Image  # Image handling
except Exception:
    Image = None
try:
    from docx import Document
except Exception:
    Document = None
try:
    from pptx import Presentation
except Exception:
    Presentation = None
try:
    import openpyxl
except Exception:
    openpyxl = None


# Initialize ChromaDB and embeddings
client = chromadb.PersistentClient(path="./chroma_db")
collection = client.get_or_create_collection("dynamics_knowledge")
model = SentenceTransformer("all-MiniLM-L6-v2")


SUPPORTED_EXTS = (
    ".cs", ".js", ".ts", ".json", ".md", ".txt", ".xml",
    ".pdf", ".docx", ".pptx", ".xlsx", ".zip",
    ".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff",
)

ZIP_INNER_EXTS = (
    ".cs", ".js", ".ts", ".json", ".md", ".txt", ".xml",
    ".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff",
)

INDEX_DIRS = [
    ("knowledge_base/code_samples", "code_sample"),
    ("knowledge_base/best_practices", "best_practice"),
    ("knowledge_base/templates", "template"),
]

splitter = RecursiveCharacterTextSplitter(
    chunk_size=800,
    chunk_overlap=100,
    separators=["\n\n", "\n", " ", ""],
)


def _ensure_tesseract_path() -> None:
    """On Windows, try to set pytesseract.pytesseract.tesseract_cmd if not auto-discovered."""
    if not pytesseract:
        return
    try:
        _ = pytesseract.get_tesseract_version()
        return
    except Exception:
        pass
    for p in [
        r"C:\\Program Files\\Tesseract-OCR\\tesseract.exe",
        r"C:\\Program Files (x86)\\Tesseract-OCR\\tesseract.exe",
    ]:
        if Path(p).exists():
            pytesseract.pytesseract.tesseract_cmd = p
            break


def iter_files() -> Iterable[Tuple[str, str]]:
    for dir_path, doc_type in INDEX_DIRS:
        if not os.path.isdir(dir_path):
            continue
        for root, _, files in os.walk(dir_path):
            for fn in files:
                if fn.lower().endswith(SUPPORTED_EXTS):
                    yield os.path.join(root, fn), doc_type


def _read_text_generic(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def _read_text_image(path: str) -> str:
    if not (pytesseract and Image):
        raise RuntimeError("OCR not available; install pytesseract and Pillow; install Tesseract OCR")
    _ensure_tesseract_path()
    img = Image.open(path)
    return pytesseract.image_to_string(img) or ""


def _read_text_pdf(path: str) -> str:
    # 1) Try native text extraction
    text = ""
    if PdfReader:
        try:
            reader = PdfReader(path)
            parts = []
            for page in getattr(reader, "pages", []):
                try:
                    parts.append(page.extract_text() or "")
                except Exception:
                    continue
            text = "\n".join([p for p in parts if p])
        except Exception:
            text = ""

    # 2) Fallback to OCR if text is minimal
    if (not text or len(text.strip()) < 20) and fitz and pytesseract and Image:
        try:
            _ensure_tesseract_path()
            doc = fitz.open(path)
            ocr_parts: List[str] = []
            for page in doc:
                pix = page.get_pixmap(dpi=200)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                try:
                    ocr_parts.append(pytesseract.image_to_string(img) or "")
                except Exception:
                    continue
            joined = "\n".join([p for p in ocr_parts if p])
            if joined.strip():
                return joined
        except Exception:
            pass
    return text


def _read_text_docx(path: str) -> str:
    if not Document:
        raise RuntimeError("python-docx not installed; install python-docx")
    doc = Document(path)
    return "\n".join([p.text for p in doc.paragraphs if p.text])


def _read_text_pptx(path: str) -> str:
    if not Presentation:
        raise RuntimeError("python-pptx not installed; install python-pptx")
    prs = Presentation(path)
    out: List[str] = []
    for slide in prs.slides:
        for shape in slide.shapes:
            try:
                if hasattr(shape, "text") and shape.text:
                    out.append(shape.text)
            except Exception:
                continue
    return "\n".join(out)


def _read_text_xlsx(path: str) -> str:
    if not openpyxl:
        raise RuntimeError("openpyxl not installed; install openpyxl")
    wb = openpyxl.load_workbook(path, data_only=True)
    out: List[str] = []
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            cells = [str(c) for c in row if c is not None]
            if cells:
                out.append("\t".join(cells))
    return "\n".join(out)


def _read_text_zip(path: str) -> Dict[str, str]:
    texts: Dict[str, str] = {}
    with ZipFile(path) as z:
        for name in z.namelist():
            lower = name.lower()
            if not any(lower.endswith(ext) for ext in ZIP_INNER_EXTS):
                continue
            try:
                data = z.read(name)
                if any(lower.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff")) and (pytesseract and Image):
                    _ensure_tesseract_path()
                    from io import BytesIO
                    img = Image.open(BytesIO(data))
                    texts[name] = pytesseract.image_to_string(img) or ""
                else:
                    texts[name] = data.decode("utf-8", errors="ignore")
            except Exception:
                continue
    return texts


def read_text_for_path(file_path: str) -> Dict[str, str]:
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        return {file_path: _read_text_pdf(file_path)}
    if ext == ".docx":
        return {file_path: _read_text_docx(file_path)}
    if ext == ".pptx":
        return {file_path: _read_text_pptx(file_path)}
    if ext == ".xlsx":
        return {file_path: _read_text_xlsx(file_path)}
    if ext == ".zip":
        inner = _read_text_zip(file_path)
        return {f"{file_path}::{k}": v for k, v in inner.items()}
    if ext in (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"):
        return {file_path: _read_text_image(file_path)}
    return {file_path: _read_text_generic(file_path)}


def index_path(file_path: str, doc_type: str = "upload") -> int:
    """Index a single file path. Returns number of chunks indexed."""
    try:
        parts = read_text_for_path(file_path)
    except Exception as e:
        print(f"Skip {file_path}: {e}")
        return 0

    file_total = 0
    for part_name, content in parts.items():
        if not content:
            continue
        chunks: List[str] = splitter.split_text(content)
        if not chunks:
            continue
        embeddings = model.encode(chunks, convert_to_numpy=True)

        ids = []
        metadatas = []
        norm_path = os.path.normpath(part_name)
        for i, chunk in enumerate(chunks):
            h = hashlib.sha1(chunk.encode("utf-8")).hexdigest()[:12]
            ids.append(f"{norm_path}:{i}:{h}")
            metadatas.append({"path": norm_path, "chunk": i, "type": doc_type})

        # Batch to respect Chroma's max batch size
        MAX_BATCH = int(os.getenv("CHROMA_BATCH_SIZE", "2000"))
        emb_list = [v.tolist() for v in embeddings]
        for start in range(0, len(ids), MAX_BATCH):
            end = start + MAX_BATCH
            ids_b = ids[start:end]
            emb_b = emb_list[start:end]
            docs_b = chunks[start:end]
            meta_b = metadatas[start:end]

            if hasattr(collection, "upsert"):
                collection.upsert(
                    ids=ids_b,
                    embeddings=emb_b,
                    documents=docs_b,
                    metadatas=meta_b,
                )
            else:
                try:
                    collection.add(
                        ids=ids_b,
                        embeddings=emb_b,
                        documents=docs_b,
                        metadatas=meta_b,
                    )
                except Exception as e:
                    print(f"Skip add duplicates for {norm_path}: {e}")
        file_total += len(chunks)

    print(f"Indexed {file_total} chunks from: {file_path}")
    return file_total


def index_documents() -> None:
    added = 0
    for file_path, doc_type in iter_files():
        added += index_path(file_path, doc_type)
    print(f"Total chunks indexed: {added}")


if __name__ == "__main__":
    index_documents()
    print("Knowledge base setup complete!")
