"""
Persistent per-user conversation memory.
Supports both JSON (legacy) and SQLite backends.
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Iterator

from ..config import CONV_DIR, DB_FILE


class ConversationMemory:
    """
    Conversation storage with SQLite backend and JSON export/import.
    
    Each conversation is stored with:
    - user_id (int)
    - role (user|assistant|system)
    - content (text)
    - timestamp (ISO format)
    - metadata (JSON dict)
    """

    def __init__(self, settings: dict):
        self.storage_dir = CONV_DIR
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = Path(settings.get("db_path", str(DB_FILE)))
        self.max_in_memory = settings.get("max_messages_in_memory", 50)
        self.max_in_prompt = settings.get("max_messages_in_prompt", 20)
        self._cache: Dict[int, List[dict]] = {}
        self._init_db()

    def _init_db(self):
        """Initialize SQLite schema if not exists."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    metadata TEXT
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_user_timestamp 
                ON conversations(user_id, timestamp)
            """)
            conn.commit()

    def _json_path(self, user_id: int) -> Path:
        """Legacy JSON path for backward compatibility."""
        return self.storage_dir / f"user_{user_id}.json"

    def _migrate_from_json(self, user_id: int) -> bool:
        """Migrate legacy JSON file to SQLite. Returns True if migrated."""
        json_path = self._json_path(user_id)
        if not json_path.exists():
            return False

        try:
            data = json.loads(json_path.read_text())
            messages = data.get("messages", [])
            
            with sqlite3.connect(self.db_path) as conn:
                for msg in messages:
                    conn.execute(
                        """INSERT INTO conversations 
                           (user_id, role, content, timestamp, metadata)
                           VALUES (?, ?, ?, ?, ?)""",
                        (user_id, msg["role"], msg["content"],
                         msg.get("timestamp", datetime.now().isoformat()),
                         json.dumps(msg.get("metadata", {})))
                    )
                conn.commit()
            
            # Archive the old JSON file
            archive_path = json_path.with_suffix(".json.migrated")
            json_path.rename(archive_path)
            return True
        except Exception as e:
            print(f"Migration error for user {user_id}: {e}")
            return False

    def load(self, user_id: int) -> List[dict]:
        """Load conversation history for a user."""
        if user_id in self._cache:
            return self._cache[user_id]

        # Try migration first
        self._migrate_from_json(user_id)

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                """SELECT role, content, timestamp, metadata 
                   FROM conversations 
                   WHERE user_id = ?
                   ORDER BY timestamp""",
                (user_id,)
            )
            rows = cursor.fetchall()
            
            messages = []
            for row in rows[-self.max_in_memory:]:
                msg = {
                    "role": row["role"],
                    "content": row["content"],
                    "timestamp": row["timestamp"],
                }
                if row["metadata"]:
                    try:
                        msg["metadata"] = json.loads(row["metadata"])
                    except json.JSONDecodeError:
                        pass
                messages.append(msg)

        self._cache[user_id] = messages
        return messages

    def add(self, user_id: int, role: str, content: str, metadata: dict = None):
        """Add a message to the conversation."""
        timestamp = datetime.now().isoformat()
        
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """INSERT INTO conversations 
                   (user_id, role, content, timestamp, metadata)
                   VALUES (?, ?, ?, ?, ?)""",
                (user_id, role, content, timestamp,
                 json.dumps(metadata) if metadata else None)
            )
            conn.commit()

        # Update cache
        msgs = self._cache.get(user_id, [])
        msg = {"role": role, "content": content, "timestamp": timestamp}
        if metadata:
            msg["metadata"] = metadata
        msgs.append(msg)
        
        if len(msgs) > self.max_in_memory:
            self._cache[user_id] = msgs[-self.max_in_memory:]
        else:
            self._cache[user_id] = msgs

    def for_prompt(self, user_id: int) -> List[dict]:
        """Return the last N messages in {role, content} format (no timestamps)."""
        msgs = self.load(user_id)[-self.max_in_prompt:]
        return [{"role": m["role"], "content": m["content"]} for m in msgs]

    def clear(self, user_id: int) -> int:
        """Clear conversation history. Returns count of deleted messages."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                "SELECT COUNT(*) FROM conversations WHERE user_id = ?",
                (user_id,)
            )
            count = cursor.fetchone()[0]
            conn.execute("DELETE FROM conversations WHERE user_id = ?", (user_id,))
            conn.commit()
        
        self._cache[user_id] = []
        return count

    def summary(self, user_id: int) -> dict:
        """Get conversation statistics."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                """SELECT 
                    COUNT(*) as total,
                    SUM(CASE WHEN role = 'user' THEN 1 ELSE 0 END) as user_count,
                    SUM(CASE WHEN role = 'assistant' THEN 1 ELSE 0 END) as assistant_count,
                    MIN(timestamp) as first,
                    MAX(timestamp) as last
                   FROM conversations 
                   WHERE user_id = ?""",
                (user_id,)
            )
            row = cursor.fetchone()

        return {
            "total": row["total"] or 0,
            "user": row["user_count"] or 0,
            "assistant": row["assistant_count"] or 0,
            "first": row["first"],
            "last": row["last"],
        }

    def export(self, user_id: int, format: str = "json") -> dict:
        """
        Export conversation for a user.
        
        Args:
            user_id: The user to export
            format: 'json' or 'markdown'
        
        Returns:
            dict with 'content', 'filename', and 'count'
        """
        msgs = self.load(user_id)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        if format == "json":
            data = {
                "user_id": user_id,
                "exported_at": datetime.now().isoformat(),
                "message_count": len(msgs),
                "messages": msgs
            }
            content = json.dumps(data, indent=2, ensure_ascii=False)
            filename = f"openclaw_export_{user_id}_{timestamp}.json"
        else:  # markdown
            lines = [
                f"# Open Claw Conversation Export",
                f"",
                f"**User ID:** {user_id}",
                f"**Exported:** {datetime.now().isoformat()}",
                f"**Messages:** {len(msgs)}",
                f"",
                "---",
                f"",
            ]
            for msg in msgs:
                role_label = "🧑 Mark" if msg["role"] == "user" else "🤖 Open Claw"
                ts = msg.get("timestamp", "")
                lines.append(f"### {role_label} · {ts}")
                lines.append("")
                lines.append(msg["content"])
                lines.append("")
                lines.append("---")
                lines.append("")
            content = "\n".join(lines)
            filename = f"openclaw_export_{user_id}_{timestamp}.md"

        return {"content": content, "filename": filename, "count": len(msgs)}

    def export_all(self, format: str = "json") -> Iterator[tuple[int, dict]]:
        """Export all users' conversations. Yields (user_id, export_data)."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                "SELECT DISTINCT user_id FROM conversations ORDER BY user_id"
            )
            user_ids = [row[0] for row in cursor.fetchall()]
        
        for user_id in user_ids:
            yield user_id, self.export(user_id, format)

    def import_json(self, user_id: int, json_content: str, merge: bool = False) -> dict:
        """
        Import conversation from JSON.
        
        Args:
            user_id: Target user ID
            json_content: JSON string to import
            merge: If True, append to existing; if False, replace
        
        Returns:
            dict with 'imported' count and status
        """
        try:
            data = json.loads(json_content)
            messages = data.get("messages", [])
            
            if not merge:
                self.clear(user_id)

            imported = 0
            with sqlite3.connect(self.db_path) as conn:
                for msg in messages:
                    conn.execute(
                        """INSERT INTO conversations 
                           (user_id, role, content, timestamp, metadata)
                           VALUES (?, ?, ?, ?, ?)""",
                        (user_id, msg["role"], msg["content"],
                         msg.get("timestamp", datetime.now().isoformat()),
                         json.dumps(msg.get("metadata", {})))
                    )
                    imported += 1
                conn.commit()

            # Invalidate cache
            if user_id in self._cache:
                del self._cache[user_id]

            return {"imported": imported, "success": True}
        except json.JSONDecodeError as e:
            return {"imported": 0, "success": False, "error": f"Invalid JSON: {e}"}
        except Exception as e:
            return {"imported": 0, "success": False, "error": str(e)}

    def search(self, user_id: int, query: str) -> List[dict]:
        """Search conversation history for a user."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                """SELECT role, content, timestamp 
                   FROM conversations 
                   WHERE user_id = ? AND content LIKE ?
                   ORDER BY timestamp DESC
                   LIMIT 20""",
                (user_id, f"%{query}%")
            )
            return [dict(row) for row in cursor.fetchall()]
