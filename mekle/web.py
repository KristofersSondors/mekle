"""FastAPI backend for Meklē."""

import os
import subprocess
import sys
from pathlib import Path
from typing import List

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .embedder import LocalEmbedder
from .indexer import Indexer
from .store import SearchStore

IS_FROZEN = getattr(sys, "frozen", False)
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
BASE_DIR = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parent.parent
UI_DIR = RESOURCE_DIR / "ui"
ASSETS_DIR = RESOURCE_DIR / "assets"


class FoldersPayload(BaseModel):
    folders: List[str]


class IndexPayload(BaseModel):
    force: bool = False


class IncludeCodePayload(BaseModel):
    include_code: bool


class PathPayload(BaseModel):
    path: str


def create_app() -> FastAPI:
    store = SearchStore(BASE_DIR / "mekle.db")
    embedder = LocalEmbedder()
    indexer = Indexer(BASE_DIR / "config.json", store, embedder)

    # Indexing runs on demand when the user clicks Scan Changes or adds a folder
    app = FastAPI(title="Meklē")

    @app.get("/api/status")
    def get_status():
        return {
            "folders": indexer.folders,
            "include_code": indexer.include_code,
            "stats": store.stats(),
            "progress": indexer.progress,
            "model_ready": embedder.is_ready,
            "model_error": embedder.error,
        }

    @app.get("/api/search")
    def search(q: str = "", category: str = "all", limit: int = 24):
        query = q.strip()
        if not query:
            return {"results": [], "query": ""}
        q_vec = embedder.embed_query(query)
        results = store.hybrid_search(query, q_vec, category=category, limit=limit)
        return {"results": results, "query": query, "semantic": q_vec is not None}

    @app.post("/api/folders")
    def set_folders(payload: FoldersPayload):
        saved = indexer.save_folders(payload.folders)
        if saved:
            indexer.start_index(force_rebuild=False)
        return {"ok": True, "folders": saved}

    @app.post("/api/index")
    def trigger_index(payload: IndexPayload):
        started = indexer.start_index(force_rebuild=payload.force)
        return {"ok": True, "started": started}

    @app.post("/api/index/stop")
    def stop_index():
        indexer.cancel_index()
        return {"ok": True}

    @app.post("/api/settings/code")
    def set_include_code(payload: IncludeCodePayload):
        val = indexer.set_include_code(payload.include_code)
        indexer.start_index(force_rebuild=False)
        return {"ok": True, "include_code": val}

    @app.post("/api/browse-folder")
    def browse_folder():
        # Prefer pywebview's native Windows folder dialog when running as a desktop app
        try:
            import webview

            if webview.windows:
                result = webview.windows[0].create_file_dialog(webview.FileDialog.FOLDER)
                if result and len(result) > 0:
                    return {"ok": True, "path": str(result[0])}
                return {"ok": True, "path": ""}
        except Exception:
            pass

        try:
            import tkinter as tk
            from tkinter import filedialog

            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            chosen = filedialog.askdirectory(title="Choose folder to index in Meklē")
            root.destroy()
            return {"ok": True, "path": chosen or ""}
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Folder picker unavailable: {exc}")

    @app.post("/api/open")
    def open_file(payload: PathPayload):
        target = Path(payload.path)
        if not target.exists():
            raise HTTPException(status_code=404, detail="File not found")
        os.startfile(str(target))
        return {"ok": True}

    @app.post("/api/reveal")
    def reveal_file(payload: PathPayload):
        target = Path(payload.path)
        if target.exists():
            subprocess.Popen(["explorer", f"/select,{target}"])
            return {"ok": True}
        raise HTTPException(status_code=404, detail="File not found")

    if ASSETS_DIR.exists():
        app.mount("/assets", StaticFiles(directory=str(ASSETS_DIR)), name="assets")
    if UI_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(UI_DIR)), name="static")

    @app.get("/")
    def index():
        return FileResponse(str(UI_DIR / "index.html"))

    return app
