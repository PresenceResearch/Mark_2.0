"""
Ingestor — adds URLs, PDFs, and raw text into the vector store.
"""

import hashlib
from pathlib import Path

from ..config import VECTORS_DIR
from .vectorstore import VectorStore

_CHUNK_SIZE = 500
_CHUNK_OVERLAP = 50


class Ingestor:
    def __init__(self, settings: dict):
        self._store: VectorStore | None = None
        self._embedder = None
        self._try_init(settings)

    def _try_init(self, settings: dict):
        vectors_path = Path(settings.get("vectors_path", str(VECTORS_DIR)))
        try:
            from sentence_transformers import SentenceTransformer

            self._store = VectorStore(vectors_path)
            model_name = settings.get("embedding_model", "all-MiniLM-L6-v2")
            self._embedder = SentenceTransformer(model_name)
        except Exception as e:
            print(f"Ingestor: unavailable ({e})")

    @property
    def available(self) -> bool:
        return self._store is not None and self._embedder is not None

    # ── public ingestion methods ───────────────────────────────────────────────

    def ingest_url(self, url: str) -> dict:
        if not self.available:
            return {"error": "Vector store not available."}
        try:
            import trafilatura

            downloaded = trafilatura.fetch_url(url)
            if not downloaded:
                return {"error": "Could not fetch URL."}

            text = trafilatura.extract(downloaded) or ""
            if not text:
                return {"error": "Could not extract text from URL."}

            title = url[:60]
            try:
                meta = trafilatura.extract_metadata(downloaded)
                if meta and meta.title:
                    title = meta.title[:80]
            except Exception:
                pass

            chunks = self._chunk(text)
            self._add_to_store(chunks, title=title, source=url)
            return {"title": title, "chunks": len(chunks), "chars": len(text)}
        except ImportError:
            return {"error": "trafilatura not installed."}
        except Exception as e:
            return {"error": str(e)}

    def ingest_pdf(self, file_path: str, title: str = "") -> dict:
        if not self.available:
            return {"error": "Vector store not available."}
        try:
            import pdfplumber

            text = ""
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    text += (page.extract_text() or "") + "\n"

            if not text.strip():
                return {"error": "No text found in PDF."}

            title = title or Path(file_path).stem[:80]
            chunks = self._chunk(text)
            self._add_to_store(chunks, title=title, source=file_path)
            return {"title": title, "chunks": len(chunks), "chars": len(text)}
        except ImportError:
            return {"error": "pdfplumber not installed."}
        except Exception as e:
            return {"error": str(e)}

    def ingest_text(self, text: str, title: str, source: str = "") -> dict:
        if not self.available:
            return {"error": "Vector store not available."}
        try:
            chunks = self._chunk(text)
            self._add_to_store(chunks, title=title, source=source)
            return {"title": title, "chunks": len(chunks), "chars": len(text)}
        except Exception as e:
            return {"error": str(e)}

    # ── internals ─────────────────────────────────────────────────────────────

    def _chunk(self, text: str) -> list[str]:
        chunks = []
        start = 0
        while start < len(text):
            chunk = text[start : start + _CHUNK_SIZE].strip()
            if len(chunk) > 50:
                chunks.append(chunk)
            start += _CHUNK_SIZE - _CHUNK_OVERLAP
        return chunks

    def _add_to_store(self, chunks: list[str], title: str, source: str):
        embeddings = self._embedder.encode(chunks).tolist()
        ids = [
            hashlib.md5(f"{source}:{i}:{c[:50]}".encode()).hexdigest()
            for i, c in enumerate(chunks)
        ]
        self._store.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=chunks,
            metadatas=[{"title": title, "source": source} for _ in chunks],
        )
