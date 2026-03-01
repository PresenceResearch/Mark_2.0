"""
RAG engine — loads Clara's personality YAML and optionally retrieves memories
from the vector store. Gracefully degrades if no corpus is present.
"""

from pathlib import Path
from typing import List, Dict, Any

import yaml

from ..config import VECTORS_DIR
from .notion import NotionSearch
from .vectorstore import VectorStore
from .weather import format_weather

# Bundled personality YAML lives next to this package
_PROMPTS_DIR = Path(__file__).parent.parent / "prompts"
_DEFAULT_PERSONALITY = _PROMPTS_DIR / "clara.yaml"


class ClaraRAG:
    def __init__(self, settings: dict):
        personality_path = Path(
            settings.get("personality_path", str(_DEFAULT_PERSONALITY))
        )
        self.top_k = settings.get("top_k_results", 5)
        self.weather_location = settings.get("weather_location", "Baltimore,MD")
        self.personality = self._load_personality(personality_path)
        self.personality_chill = self._load_personality(_PROMPTS_DIR / "chill.yaml")
        self.personality_german = self._load_personality(_PROMPTS_DIR / "german.yaml")

        # Notion search — optional, gracefully skipped if no key
        self._notion = NotionSearch()

        # Vector store + embedder — optional
        self._store: VectorStore | None = None
        self._embedder = None
        self._try_load_vectorstore(settings)

    def _load_personality(self, path: Path) -> dict:
        try:
            return yaml.safe_load(path.read_text())
        except Exception as e:
            print(f"Warning: could not load personality YAML ({e}). Using minimal defaults.")
            return {}

    def _try_load_vectorstore(self, settings: dict):
        vectors_path = Path(settings.get("vectors_path", str(VECTORS_DIR)))
        try:
            from sentence_transformers import SentenceTransformer

            self._store = VectorStore(vectors_path)
            model_name = settings.get("embedding_model", "all-MiniLM-L6-v2")
            self._embedder = SentenceTransformer(model_name)
        except Exception as e:
            print(f"RAG not available: {e}")

    @property
    def has_corpus(self) -> bool:
        return self._store is not None and self._store.count > 0

    def retrieve(self, query: str, top_k: int = None) -> List[Dict[str, Any]]:
        if not self.has_corpus:
            return []
        k = top_k or self.top_k
        try:
            embedding = self._embedder.encode([query])[0].tolist()
            results = self._store.query(embedding, n_results=k)
            return [
                {"text": r["document"], "title": r["title"], "distance": r["distance"]}
                for r in results
            ]
        except Exception as e:
            print(f"RAG retrieval error: {e}")
            return []

    def build_system_prompt(self, query: str = "", persona_addition: str = "", mode: str = "work") -> str:
        """Build the full system prompt from personality YAML + retrieved memory."""

        # Pick persona based on mode
        if mode == "chill":
            personality = self.personality_chill
        elif mode == "german":
            personality = self.personality_german
        else:
            personality = self.personality
        system = personality.get("system_prompt", "You are Open Claw, Mark's second brain.")

        # Append vector store memories if corpus available
        if query:
            memories = self.retrieve(query, top_k=2)
            if memories:
                system += "\n\n## Relevant memory (do not summarize unless asked):\n\n"
                for m in memories:
                    system += f"[{m['title']}] {m['text'][:300]}\n\n"

        # Append Notion search results if available
        if query and self._notion.available:
            notion_hits = self._notion.search(query, max_results=3)
            if notion_hits:
                system += "\n\n## From your Notion workspace:\n\n"
                for hit in notion_hits:
                    system += f"[{hit['title']}] {hit['text']}\n\n"

        # Append current weather
        weather = format_weather(self.weather_location)
        if weather:
            system += f"\n\nCurrent weather in {self.weather_location}: {weather}"

        # Append any runtime persona additions
        if persona_addition:
            system += "\n\n" + persona_addition

        return system
