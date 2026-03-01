"""
Simple vector store — numpy cosine similarity, no external DB required.
Drop-in replacement for ChromaDB for this use case.

Persists to:
  ~/.mark2/vectors/embeddings.npy   — float32 array (N, D)
  ~/.mark2/vectors/metadata.json    — list of {id, document, title, source}
"""

import json
import hashlib
from pathlib import Path

import numpy as np

_VECTORS_DIR_NAME = "vectors"


class VectorStore:
    def __init__(self, store_dir: Path):
        self.dir = store_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self._emb_file = self.dir / "embeddings.npy"
        self._meta_file = self.dir / "metadata.json"
        self._embeddings: np.ndarray | None = None  # shape (N, D)
        self._metadata: list[dict] = []
        self._disk_mtime: float = 0.0
        self._load()

    # ── persistence ───────────────────────────────────────────────────────────

    def _load(self):
        if self._emb_file.exists() and self._meta_file.exists():
            try:
                self._embeddings = np.load(str(self._emb_file))
                self._metadata = json.loads(self._meta_file.read_text())
                self._disk_mtime = self._emb_file.stat().st_mtime
            except Exception:
                self._embeddings = None
                self._metadata = []

    def _refresh(self):
        """Reload from disk if another process has written new data."""
        if self._emb_file.exists():
            mtime = self._emb_file.stat().st_mtime
            if mtime != self._disk_mtime:
                self._load()

    def _save(self):
        if self._embeddings is not None and len(self._metadata):
            np.save(str(self._emb_file), self._embeddings)
            self._meta_file.write_text(json.dumps(self._metadata))

    # ── write ─────────────────────────────────────────────────────────────────

    def upsert(self, ids: list[str], embeddings: list[list[float]],
               documents: list[str], metadatas: list[dict]):
        """Add or replace entries by id."""
        new_emb = np.array(embeddings, dtype=np.float32)

        # Remove existing entries with the same ids
        if self._metadata:
            existing_ids = {m["id"] for m in self._metadata}
            keep = [i for i, m in enumerate(self._metadata) if m["id"] not in set(ids)]
            if keep:
                self._embeddings = self._embeddings[keep]
                self._metadata = [self._metadata[i] for i in keep]
            else:
                self._embeddings = None
                self._metadata = []

        # Append new entries
        rows = [
            {"id": id_, "document": doc, **meta}
            for id_, doc, meta in zip(ids, documents, metadatas)
        ]
        if self._embeddings is None or len(self._metadata) == 0:
            self._embeddings = new_emb
        else:
            self._embeddings = np.vstack([self._embeddings, new_emb])
        self._metadata.extend(rows)
        self._save()

    # ── read ──────────────────────────────────────────────────────────────────

    def query(self, query_embedding: list[float], n_results: int = 5) -> list[dict]:
        """Return top-n most similar entries as {document, title, source, distance}."""
        self._refresh()
        if self._embeddings is None or len(self._metadata) == 0:
            return []

        q = np.array(query_embedding, dtype=np.float32)
        # Cosine similarity
        norms = np.linalg.norm(self._embeddings, axis=1) * np.linalg.norm(q)
        norms = np.where(norms == 0, 1e-9, norms)
        sims = (self._embeddings @ q) / norms
        top_idx = np.argsort(-sims)[: n_results]

        results = []
        for i in top_idx:
            m = self._metadata[i]
            results.append({
                "document": m.get("document", ""),
                "title": m.get("title", ""),
                "source": m.get("source", ""),
                "distance": float(1 - sims[i]),
            })
        return results

    @property
    def count(self) -> int:
        self._refresh()
        return len(self._metadata)
