"""Extract clean text chunks from PDF, DOCX, Markdown, Text, and Code files."""

from pathlib import Path
from typing import Dict, List, Optional, Tuple

PDF_EXTS = {".pdf"}
DOC_EXTS = {".docx", ".txt"}
CODE_EXTS = {
    ".md", ".rst", ".py", ".js", ".ts", ".tsx", ".jsx", ".dart", ".java", ".kt", ".go", ".rs",
    ".html", ".css", ".scss", ".json", ".yaml", ".yml", ".sql", ".sh", ".ps1", ".csv",
}
SUPPORTED_EXTS = PDF_EXTS | DOC_EXTS | CODE_EXTS

SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build",
    ".next", ".dart_tool", ".pub-cache", ".idea", ".vscode", "AppData",
    "site-packages", "packages", "Pods", "target", "vendor", "obj", "bin",
    "flutter", "android", "ios", "macos", "linux", "My Games", "Electronic Arts",
}

MAX_PDF_BYTES = 25 * 1024 * 1024   # 25 MB for PDFs
MAX_TEXT_BYTES = 2 * 1024 * 1024   # 2 MB for text/code/csv
MAX_CHUNKS_PER_FILE = 24           # Cap chunks so giant files never stall indexing


def classify_category(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in PDF_EXTS:
        return "pdf"
    if ext in DOC_EXTS:
        return "doc"
    if ext in CODE_EXTS:
        return "code"
    return "other"


def _chunk_text(text: str, chunk_size: int = 650, overlap: int = 120) -> List[str]:
    clean = " ".join(text.split())
    if not clean:
        return []
    if len(clean) <= chunk_size:
        return [clean]

    chunks: List[str] = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + chunk_size)
        if end < len(clean):
            # Prefer breaking on a sentence or word boundary
            space_idx = clean.rfind(" ", start + chunk_size // 2, end)
            if space_idx != -1:
                end = space_idx
        piece = clean[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(clean):
            break
        start = max(start + 1, end - overlap)
    return chunks


def extract_chunks(path: Path) -> List[Dict[str, Optional[int]]]:
    """Return list of {'content': str, 'page': Optional[int]} for a file."""
    ext = path.suffix.lower()
    results: List[Dict] = []

    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        for idx, page in enumerate(reader.pages, start=1):
            if len(results) >= MAX_CHUNKS_PER_FILE:
                break
            try:
                page_text = page.extract_text() or ""
            except Exception:
                page_text = ""
            for chunk in _chunk_text(page_text):
                results.append({"content": chunk, "page": idx})
                if len(results) >= MAX_CHUNKS_PER_FILE:
                    break
        return results

    if ext == ".docx":
        import docx

        doc = docx.Document(str(path))
        full_text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        for chunk in _chunk_text(full_text)[:MAX_CHUNKS_PER_FILE]:
            results.append({"content": chunk, "page": None})
        return results

    # Plain text / Markdown / Code
    raw = path.read_text(encoding="utf-8", errors="ignore")[:32000]
    for chunk in _chunk_text(raw)[:MAX_CHUNKS_PER_FILE]:
        results.append({"content": chunk, "page": None})
    return results


def iter_supported_files(folders: List[str], include_code: bool = False, max_depth: int = 4) -> List[Path]:
    allowed_exts = SUPPORTED_EXTS if include_code else (PDF_EXTS | DOC_EXTS)
    found: List[Path] = []
    seen = set()
    for raw in folders:
        root = Path(raw).expanduser()
        if not root.exists() or not root.is_dir():
            continue
        stack = [(root, 0)]
        while stack:
            current, depth = stack.pop()
            try:
                entries = list(current.iterdir())
            except OSError:
                continue
            for entry in entries:
                try:
                    if entry.is_dir():
                        if depth < max_depth and entry.name not in SKIP_DIRS and not entry.name.startswith("."):
                            stack.append((entry, depth + 1))
                    elif entry.is_file():
                        ext = entry.suffix.lower()
                        if ext in allowed_exts:
                            max_bytes = MAX_PDF_BYTES if ext == ".pdf" else MAX_TEXT_BYTES
                            if entry.stat().st_size <= max_bytes:
                                resolved = str(entry.resolve())
                                if resolved.lower() not in seen:
                                    seen.add(resolved.lower())
                                    found.append(entry)
                except OSError:
                    continue
    # Prioritize PDFs and Word docs first so they become searchable immediately!
    priority = {".pdf": 0, ".docx": 1, ".md": 2, ".txt": 3}
    found.sort(key=lambda p: priority.get(p.suffix.lower(), 9))
    return found
