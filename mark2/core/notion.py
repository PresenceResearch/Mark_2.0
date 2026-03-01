"""
Notion search — queries pages/databases shared with the Mark_2.0 integration.
Returns plain-text snippets for injection into the system prompt.
"""

import os
import httpx
from typing import Optional

_API = "https://api.notion.com/v1"
_VERSION = "2022-06-28"
_SNIPPET_CHARS = 400


class NotionSearch:
    def __init__(self):
        self.token = os.getenv("NOTION_API_KEY")
        self._headers = {
            "Authorization": f"Bearer {self.token}",
            "Notion-Version": _VERSION,
            "Content-Type": "application/json",
        }

    @property
    def available(self) -> bool:
        return bool(self.token)

    def search(self, query: str, max_results: int = 3) -> list[dict]:
        """Return list of {title, text} dicts relevant to query."""
        if not self.available:
            return []
        try:
            resp = httpx.post(
                f"{_API}/search",
                headers=self._headers,
                json={"query": query, "page_size": max_results},
                timeout=10,
            )
            resp.raise_for_status()
            results = []
            for item in resp.json().get("results", []):
                title = self._extract_title(item)
                text = self._fetch_page_text(item["id"])
                if text:
                    results.append({"title": title, "text": text})
            return results
        except Exception as e:
            print(f"Notion search error: {e}")
            return []

    def _extract_title(self, item: dict) -> str:
        obj = item.get("object", "")
        if obj == "database":
            parts = item.get("title", [])
            return "".join(t.get("plain_text", "") for t in parts)
        if obj == "page":
            props = item.get("properties", {})
            for v in props.values():
                if v.get("type") == "title":
                    return "".join(t.get("plain_text", "") for t in v.get("title", []))
        return "(untitled)"

    def _fetch_page_text(self, page_id: str) -> str:
        try:
            resp = httpx.get(
                f"{_API}/blocks/{page_id}/children",
                headers=self._headers,
                timeout=10,
            )
            resp.raise_for_status()
            text = ""
            for block in resp.json().get("results", []):
                btype = block.get("type", "")
                rich = block.get(btype, {}).get("rich_text", [])
                for rt in rich:
                    text += rt.get("plain_text", "") + " "
                if len(text) >= _SNIPPET_CHARS:
                    break
            return text.strip()[:_SNIPPET_CHARS]
        except Exception:
            return ""
