"""Lazy-loaded local ONNX embedding model via fastembed (no PyTorch required)."""

import threading
from typing import List, Optional

import numpy as np

MODEL_NAME = "BAAI/bge-small-en-v1.5"


class LocalEmbedder:
    def __init__(self) -> None:
        self._model = None
        self._lock = threading.Lock()
        self.error: Optional[str] = None

    def _ensure_model(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            try:
                from fastembed import TextEmbedding

                self._model = TextEmbedding(model_name=MODEL_NAME)
                self.error = None
            except Exception as exc:
                self.error = str(exc)
                self._model = None
        return self._model

    @property
    def is_ready(self) -> bool:
        return self._model is not None

    def embed_texts(self, texts: List[str]) -> Optional[np.ndarray]:
        if not texts:
            return None
        model = self._ensure_model()
        if model is None:
            return None
        vecs = list(model.embed(texts))
        arr = np.asarray(vecs, dtype=np.float32)
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return arr / norms

    def embed_query(self, query: str) -> Optional[np.ndarray]:
        arr = self.embed_texts([query])
        if arr is None or len(arr) == 0:
            return None
        return arr[0]
