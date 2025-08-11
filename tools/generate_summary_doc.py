#!/usr/bin/env python3
from datetime import datetime
from pathlib import Path

try:
    from docx import Document
    from docx.shared import Pt
except Exception as e:
    raise SystemExit("python-docx is required. Install it and re-run.")


def add_heading(doc: Document, text: str, level: int = 1):
    doc.add_heading(text, level=level)


def add_paragraph(doc: Document, text: str):
    p = doc.add_paragraph(text)
    return p


def add_bullets(doc: Document, items):
    for it in items:
        doc.add_paragraph(str(it), style='List Bullet')


def build_doc() -> Document:
    doc = Document()
    style = doc.styles['Normal']
    style.font.name = 'Calibri'
    style.font.size = Pt(11)

    add_heading(doc, 'Dynamics AI Assistant — Project Summary', 0)
    add_paragraph(doc, f"Date: {datetime.now().strftime('%Y-%m-%d')}")

    # Executive Summary
    add_heading(doc, 'Executive Summary', 1)
    add_paragraph(doc, (
        'This project delivers a full-stack, RAG-enabled assistant for Dynamics 365/Power Platform, '
        'featuring a FastAPI backend, a React frontend, document ingestion with OCR, semantic search, '
        'and a requirements-driven Dataverse solution generator. The assistant streamlines knowledge '
        'retrieval and accelerates solution scaffolding from a workbook of requirements.'
    ))

    add_heading(doc, 'Problem Addressed', 2)
    add_bullets(doc, [
        'Teams need a single assistant to chat, search, and reason over design documents and assets.',
        'Manually translating a requirements workbook into a Dataverse solution is slow and error-prone.',
        'Packaging/importing Dataverse solutions consistently for Online environments is non-trivial.',
    ])

    # Architecture
    add_heading(doc, 'Architecture Overview', 1)
    add_bullets(doc, [
        'Backend: FastAPI with endpoints for health, chat (Ollama proxy), search, upload, model ops, requirements analysis, and solution generation.',
        'Frontend: React app with panels for Chat, Search, Upload, Model operations, Solution generation, and Requirements analysis.',
        'RAG: ChromaDB persistent store, sentence-transformer embeddings, recursive chunking; OCR for PDFs/images (PyMuPDF + Tesseract).',
        'Generation: Workbook parser (openpyxl) → SolutionSpec → Unpacked folder → Pack via Power Platform CLI (pac) or SolutionPackager.',
        'Packaging helpers and CLI scripts for local generation, inspection, and packing.'
    ])

    # Capabilities
    add_heading(doc, 'Key Capabilities Delivered', 1)
    add_bullets(doc, [
        'Chat UI with selectable local models via Ollama proxy.',
        'Document ingestion: PDF/DOCX/PPTX/XLSX/Images/ZIP with OCR; indexing into ChromaDB.',
        'Semantic search and RAG augmentation in chat.',
        'Requirements analysis endpoint: HTML summary + JSON spec extraction from a folder.',
        'Workbook-driven solution generation: parse Excel → emit unpacked Dataverse solution.',
        'Pack to importable ZIP via pac (fallback to SolutionPackager).',
        'CLI tools: generate, pack, smoke test, and XML inspection.'
    ])

    # Implementation Phases
    add_heading(doc, 'Implementation Phases', 1)
    add_bullets(doc, [
        'Backend foundation (FastAPI, health, chat, CORS).',
        'Frontend chat UI and panels (chat, search, upload, model ops, solution generation, requirements analysis).',
        'Knowledge base ingestion with OCR and ChromaDB persistence.',
        'Retrieval validation and CLI query tool.',
        'RAG augmentation and uploads integration.',
        'Packaging scaffolding (Electron, to be finalized).',
        'Repo hygiene: MIT license, README updates.',
        'Solution generator: dataclasses, Solution.xml/Customizations.xml, unpacked/zip streaming.',
        'Requirements-driven flow: endpoints for analyze/generate; workbook parser; packer wiring.',
        'Workbook-based generation & packing: iterate XML to satisfy pac; produce packed ZIPs.'
    ])

    # Notable Engineering Decisions
    add_heading(doc, 'Notable Engineering Decisions', 1)
    add_bullets(doc, [
        'Kept Solution.xml minimal but compliant (languagecode, version, generatedBy, Publisher / prefix).',
        'Customizations.xml left with empty <Entities/> so pac reads folder structure.',
        'Entity schema names sanitized to valid Dataverse format (prefix_logical).',
        'Packer searches multiple pac locations, including VS Code embedded path; shell fallback enabled.',
        'Introduced inspection tooling to validate Solution.xml prior to packing.'
    ])

    # Issues & Resolutions
    add_heading(doc, 'Issues Encountered and Resolutions', 1)
    add_bullets(doc, [
        'PowerShell JSON quoting caused 422s for backend posts → favored UI/CLI helpers.',
        'pac initially failed on missing Solution.xml attributes → added required fields.',
        '“Expected non-empty string” on import → ensured all manifest fields non-empty and added RootComponents.',
        'Online import rejected ZIP as On-Prem → plan: use Online baseline export for packaging compatibility.',
        'pac NullReference when packing Entities (too-minimal Entity.xml) → produce minimal importable ZIP and template Entity.xml from a baseline export.'
    ])

    # Outcomes
    add_heading(doc, 'Outcomes and Artifacts', 1)
    add_bullets(doc, [
        'Working backend and frontend with RAG and ingestion.',
        'Workbook parser producing a SolutionSpec from Excel.',
        'tools/requirements_unpacked.zip: generated unpacked solution.',
        'tools/requirements_packed.zip: minimal importable solution ZIP.',
        'Helper scripts: smoke_generate.py, inspect_unpacked_zip.py, generate_unpacked_from_workbook.py, pack_from_unpacked_zip.py.'
    ])

    # Next Steps
    add_heading(doc, 'Next Steps', 1)
    add_bullets(doc, [
        'Export a tiny Online baseline solution and repack generated content against it for Online compatibility.',
        'Adopt a known-good Entity.xml template; add one entity and a few columns; iterate until pack+import succeeds.',
        'Wire /requirements/generate_packed_zip in backend reliably and expose in UI.',
        'Add tests for parser mappings and XML generation; expand docs and examples.'
    ])

    # How to Use (Quick)
    add_heading(doc, 'Quick Use', 1)
    add_bullets(doc, [
        'Generate from workbook: tools/generate_unpacked_from_workbook.py "<requirements folder>".',
        'Inspect Solution.xml: tools/inspect_unpacked_zip.py.',
        'Pack with pac: tools/pack_from_unpacked_zip.py (uses pac or SolutionPackager).',
        'Frontend/backed dev: run backend (uvicorn) and React dev server as per README.'
    ])

    return doc


def main():
    out_path = Path(__file__).resolve().parents[1] / 'Project_Summary.docx'
    doc = build_doc()
    doc.save(out_path)
    print(f"Wrote {out_path}")


if __name__ == '__main__':
    main()
