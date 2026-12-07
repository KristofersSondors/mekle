"""Background folder indexer with live progress reporting."""

import json
import threading
from pathlib import Path
from typing import Any, Dict, List

from .embedder import LocalEmbedder
from .extractor import classify_category, extract_chunks, iter_supported_files
from .store import SearchStore


class Indexer:
    def __init__(self, config_path: Path, store: SearchStore, embedder: LocalEmbedder):
        self.config_path = config_path
        self.store = store
        self.embedder = embedder
        self._lock = threading.Lock()
        self._cancel = False
        self.include_code = False
        self.folders: List[str] = self._load_config()
        self.progress: Dict[str, Any] = {
            "running": False,
            "stage": "Idle",
            "processed": 0,
            "total": 0,
            "current_file": "",
            "last_error": None,
        }

    def _load_config(self) -> List[str]:
        if self.config_path.exists():
            try:
                data = json.loads(self.config_path.read_text(encoding="utf-8"))
                self.include_code = bool(data.get("include_code", False))
                return [f for f in data.get("folders", []) if isinstance(f, str) and f.strip()]
            except Exception:
                pass
        defaults = []
        for candidate in (Path.home() / "Documents", Path.home() / "Downloads"):
            if candidate.exists() and candidate.is_dir():
                defaults.append(str(candidate))
        if defaults:
            self._write_config(defaults)
        return defaults

    def _write_config(self, folders: List[str]) -> None:
        self.config_path.write_text(
            json.dumps({"folders": folders, "include_code": self.include_code}, indent=2),
            encoding="utf-8",
        )

    def save_folders(self, folders: List[str]) -> List[str]:
        clean = []
        seen = set()
        for f in folders:
            f = f.strip()
            if f and f.lower() not in seen:
                seen.add(f.lower())
                clean.append(f)
        self.folders = clean
        self._write_config(clean)
        return clean

    def set_include_code(self, enabled: bool) -> bool:
        self.include_code = bool(enabled)
        self._write_config(self.folders)
        return self.include_code

    def cancel_index(self) -> None:
        self._cancel = True

    def start_index(self, force_rebuild: bool = False) -> bool:
        with self._lock:
            if self.progress["running"]:
                return False
            self._cancel = False
            self.progress = {
                "running": True,
                "stage": "Scanning folders…",
                "processed": 0,
                "total": 0,
                "current_file": "",
                "last_error": None,
            }

        threading.Thread(target=self._run_index, args=(force_rebuild,), daemon=True).start()
        return True

    def _run_index(self, force_rebuild: bool) -> None:
        try:
            files = iter_supported_files(self.folders, include_code=self.include_code)
            valid_paths = {str(p.resolve()).lower() for p in files}
            self.store.prune_missing_files(valid_paths)

            self.progress["total"] = len(files)
            self.progress["stage"] = "Loading local AI model…"

            for idx, path in enumerate(files, start=1):
                if self._cancel:
                    self.progress["stage"] = "Stopped"
                    break
                resolved = str(path.resolve())
                self.progress["current_file"] = path.name
                self.progress["processed"] = idx

                try:
                    stat = path.stat()
                    if not force_rebuild:
                        prev_mtime = self.store.get_file_mtime(resolved)
                        if prev_mtime is not None and abs(prev_mtime - stat.st_mtime) < 0.01:
                            continue

                    self.progress["stage"] = f"Indexing {idx}/{len(files)}…"
                    chunks = extract_chunks(path)
                    # Even if a PDF is a scanned image with no text, still index its filename & folder so it's searchable!
                    if not chunks:
                        chunks = [{"content": f"{path.name} ({path.parent.name})", "page": None}]
                    else:
                        # Prepend filename context to the first chunk so filename + content both match
                        chunks[0]["content"] = f"{path.name} — {chunks[0]['content']}"

                    texts = [c["content"] for c in chunks]
                    embeddings = self.embedder.embed_texts(texts)

                    self.store.upsert_file_chunks(
                        path_str=resolved,
                        name=path.name,
                        ext=path.suffix.lower().lstrip(".").upper(),
                        category=classify_category(path),
                        mtime=stat.st_mtime,
                        size=stat.st_size,
                        chunks=chunks,
                        embeddings=embeddings,
                    )
                except Exception as file_err:
                    self.progress["last_error"] = f"{path.name}: {file_err}"
                    continue

            self.progress["stage"] = "Ready"
        except Exception as exc:
            self.progress["last_error"] = str(exc)
            self.progress["stage"] = "Error"
        finally:
            self.progress["running"] = False
            self.progress["current_file"] = ""
