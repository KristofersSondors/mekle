# Meklē

**Meklē** (*Latvian for "Search"*) is a 100% local hybrid AI semantic + full-text desktop search app for your PDFs, Word documents, and notes.

**[Download Mekle.exe (Windows Release)](https://github.com/KristofersSondors/mekle/releases/latest)**

<p align="center">
  <img src="./assets/demo.gif" alt="Meklē Demo" width="100%" />
</p>

## Features
- **Hybrid Semantic + Exact Search**: Combines local ONNX embeddings (`fastembed` / `BAAI/bge-small-en-v1.5`) with SQLite **FTS5** full-text search — find files by *meaning* or exact words, 100% offline.
- **Focused Document Indexing**: Indexes `.pdf` (preserving exact page numbers), `.docx`, and `.txt` by default, with an optional toggle for code, Markdown, and CSV files.
- **Incremental Indexing**: Tracks file timestamps so re-scans skip unchanged files and prune deleted ones.

## Run from Source
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```
