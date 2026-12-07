"""SQLite FTS5 + float32 vector store for hybrid semantic & keyword search."""

import re
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np


class SearchStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    path TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    ext TEXT NOT NULL,
                    category TEXT NOT NULL,
                    mtime REAL NOT NULL,
                    size INTEGER NOT NULL,
                    chunk_count INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_id INTEGER NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    page_num INTEGER,
                    content TEXT NOT NULL,
                    embedding BLOB,
                    FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE
                );

                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    content,
                    content='chunks',
                    content_rowid='id'
                );

                CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
                    INSERT INTO chunks_fts(rowid, content) VALUES (new.id, new.content);
                END;

                CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
                    INSERT INTO chunks_fts(chunks_fts, rowid, content) VALUES('delete', old.id, old.content);
                END;

                CREATE INDEX IF NOT EXISTS idx_chunks_file_id ON chunks(file_id);
                """
            )

    def get_file_mtime(self, path_str: str) -> Optional[float]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT mtime FROM files WHERE path = ?", (path_str,)).fetchone()
            return float(row["mtime"]) if row else None

    def upsert_file_chunks(
        self,
        *,
        path_str: str,
        name: str,
        ext: str,
        category: str,
        mtime: float,
        size: int,
        chunks: List[Dict[str, Any]],
        embeddings: Optional[np.ndarray],
    ) -> None:
        with self._lock, self._connect() as conn:
            existing = conn.execute("SELECT id FROM files WHERE path = ?", (path_str,)).fetchone()
            if existing:
                file_id = existing["id"]
                conn.execute("DELETE FROM chunks WHERE file_id = ?", (file_id,))
                conn.execute(
                    "UPDATE files SET name=?, ext=?, category=?, mtime=?, size=?, chunk_count=? WHERE id=?",
                    (name, ext, category, mtime, size, len(chunks), file_id),
                )
            else:
                cur = conn.execute(
                    "INSERT INTO files (path, name, ext, category, mtime, size, chunk_count) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (path_str, name, ext, category, mtime, size, len(chunks)),
                )
                file_id = int(cur.lastrowid)

            rows_to_insert = []
            for i, ch in enumerate(chunks):
                emb_bytes = None
                if embeddings is not None and i < len(embeddings):
                    emb_bytes = embeddings[i].astype(np.float32).tobytes()
                rows_to_insert.append((file_id, i, ch.get("page"), ch["content"], emb_bytes))

            conn.executemany(
                "INSERT INTO chunks (file_id, chunk_index, page_num, content, embedding) VALUES (?, ?, ?, ?, ?)",
                rows_to_insert,
            )

    def prune_missing_files(self, valid_paths: set) -> int:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT id, path FROM files").fetchall()
            removed = 0
            for r in rows:
                if r["path"].lower() not in valid_paths:
                    conn.execute("DELETE FROM chunks WHERE file_id = ?", (r["id"],))
                    conn.execute("DELETE FROM files WHERE id = ?", (r["id"],))
                    removed += 1
            return removed

    def stats(self) -> Dict[str, Any]:
        with self._lock, self._connect() as conn:
            files_count = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
            chunks_count = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
            embedded_count = conn.execute("SELECT COUNT(*) FROM chunks WHERE embedding IS NOT NULL").fetchone()[0]
            return {
                "files": files_count,
                "chunks": chunks_count,
                "semantic_ready": embedded_count > 0,
            }

    def hybrid_search(
        self,
        query: str,
        query_vec: Optional[np.ndarray],
        category: str = "all",
        limit: int = 24,
    ) -> List[Dict[str, Any]]:
        clean_q = query.strip()
        if not clean_q:
            return []

        cat_filter = ""
        cat_params: tuple = ()
        if category and category != "all":
            cat_filter = "AND f.category = ?"
            cat_params = (category,)

        scores: Dict[int, Dict[str, Any]] = {}

        with self._lock, self._connect() as conn:
            # 1. Keyword FTS5 search
            tokens = re.findall(r"[A-Za-z0-9_]+", clean_q)
            if tokens:
                fts_query = " OR ".join(f'"{t}"*' for t in tokens[:8])
                try:
                    fts_rows = conn.execute(
                        f"""
                        SELECT c.id, c.page_num, c.content, f.path, f.name, f.ext, f.category, bm25(chunks_fts) AS rank
                        FROM chunks_fts
                        JOIN chunks c ON c.id = chunks_fts.rowid
                        JOIN files f ON f.id = c.file_id
                        WHERE chunks_fts MATCH ? {cat_filter}
                        ORDER BY rank
                        LIMIT 60
                        """,
                        (fts_query, *cat_params),
                    ).fetchall()
                    for idx, r in enumerate(fts_rows):
                        kw_score = max(0.25, 1.0 - (idx * 0.015))
                        scores[r["id"]] = {
                            "chunk_id": r["id"],
                            "path": r["path"],
                            "name": r["name"],
                            "ext": r["ext"],
                            "category": r["category"],
                            "page": r["page_num"],
                            "content": r["content"],
                            "kw_score": kw_score,
                            "sem_score": 0.0,
                        }
                except sqlite3.OperationalError:
                    pass

            # 2. Semantic cosine similarity search
            if query_vec is not None:
                vec_rows = conn.execute(
                    f"""
                    SELECT c.id, c.page_num, c.content, c.embedding, f.path, f.name, f.ext, f.category
                    FROM chunks c
                    JOIN files f ON f.id = c.file_id
                    WHERE c.embedding IS NOT NULL {cat_filter}
                    """,
                    cat_params,
                ).fetchall()

                if vec_rows:
                    dim = len(query_vec)
                    valid_rows = []
                    matrix_list = []
                    for r in vec_rows:
                        arr = np.frombuffer(r["embedding"], dtype=np.float32)
                        if len(arr) == dim:
                            valid_rows.append(r)
                            matrix_list.append(arr)

                    if matrix_list:
                        mat = np.vstack(matrix_list)
                        sims = mat @ query_vec  # cosine similarity since both are unit-normalized
                        top_k = min(60, len(valid_rows))
                        top_indices = np.argpartition(-sims, top_k - 1)[:top_k]
                        for idx in top_indices:
                            sim = float(sims[idx])
                            if sim < 0.25:
                                continue
                            r = valid_rows[idx]
                            entry = scores.get(r["id"])
                            if entry:
                                entry["sem_score"] = sim
                            else:
                                scores[r["id"]] = {
                                    "chunk_id": r["id"],
                                    "path": r["path"],
                                    "name": r["name"],
                                    "ext": r["ext"],
                                    "category": r["category"],
                                    "page": r["page_num"],
                                    "content": r["content"],
                                    "kw_score": 0.0,
                                    "sem_score": sim,
                                }

        # Blend semantic + keyword scores and deduplicate to best 2 chunks per file
        ranked = []
        for item in scores.values():
            if item["sem_score"] > 0 and item["kw_score"] > 0:
                blended = 0.65 * item["sem_score"] + 0.35 * item["kw_score"]
                match_type = "Semantic + Exact"
            elif item["sem_score"] > 0:
                blended = item["sem_score"]
                match_type = "Semantic"
            else:
                blended = item["kw_score"] * 0.72
                match_type = "Exact match"

            item["score"] = min(99, max(1, int(round(blended * 100))))
            item["match_type"] = match_type
            ranked.append(item)

        ranked.sort(key=lambda x: x["score"], reverse=True)

        per_file: Dict[str, int] = {}
        final: List[Dict[str, Any]] = []
        for item in ranked:
            p = item["path"].lower()
            if per_file.get(p, 0) >= 2:
                continue
            per_file[p] = per_file.get(p, 0) + 1
            final.append(item)
            if len(final) >= limit:
                break

        return final
