import hashlib
import json
import re
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any


_SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"(?i)\b(password|passphrase|api[_ -]?key|access[_ -]?token)\s*[:=]\s*\S+"),
)
_WORD = re.compile(r"[A-Za-z0-9_]{2,}")


def redact_secrets(text: str) -> tuple[str, int]:
    redactions = 0
    for pattern in _SECRET_PATTERNS:
        text, count = pattern.subn("[REDACTED]", text)
        redactions += count
    return text, redactions


class MemoryStore:
    def __init__(self, path: str, chroma_path: str) -> None:
        project_root = Path(__file__).resolve().parents[2]
        self.db_path = Path(path)
        if not self.db_path.is_absolute():
            self.db_path = project_root / self.db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.chroma_path = Path(chroma_path)
        if not self.chroma_path.is_absolute():
            self.chroma_path = project_root / self.chroma_path
        self._lock = threading.RLock()
        self._chroma_collection = None
        self._initialize()

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    memory_type TEXT NOT NULL,
                    source TEXT NOT NULL,
                    verified INTEGER NOT NULL DEFAULT 0,
                    related_id TEXT,
                    content_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    vector_indexed INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(memory_type, content_hash)
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                    memory_id UNINDEXED, content, memory_type
                );
                CREATE TABLE IF NOT EXISTS commands (
                    id TEXT PRIMARY KEY,
                    original_text TEXT NOT NULL,
                    parsed_intent TEXT NOT NULL,
                    requested_action TEXT,
                    result TEXT NOT NULL,
                    error TEXT,
                    sensor_snapshot TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE TABLE IF NOT EXISTS feedback (
                    id TEXT PRIMARY KEY,
                    command_id TEXT NOT NULL REFERENCES commands(id) ON DELETE CASCADE,
                    outcome TEXT NOT NULL,
                    correction TEXT,
                    verified INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE TABLE IF NOT EXISTS memory_preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                INSERT OR IGNORE INTO memory_preferences(key, value)
                    VALUES ('enabled', 'false');
                """
            )
            fts_count = connection.execute("SELECT COUNT(*) FROM memories_fts").fetchone()[0]
            memory_count = connection.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
            if fts_count == 0 and memory_count:
                connection.execute(
                    "INSERT INTO memories_fts(memory_id, content, memory_type) "
                    "SELECT id, content, memory_type FROM memories"
                )

    def _row(self, row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["verified"] = bool(data["verified"])
        data["vector_indexed"] = bool(data["vector_indexed"])
        return data

    def add_memory(
        self,
        content: str,
        memory_type: str,
        source: str,
        verified: bool = False,
        related_id: str | None = None,
    ) -> dict[str, Any]:
        safe_content, redactions = redact_secrets(content.strip())
        if not safe_content:
            raise ValueError("Memory content is empty after secret filtering.")
        if memory_type not in {"conversation", "robot", "learning", "configuration", "troubleshooting"}:
            raise ValueError("Unsupported memory type.")
        content_hash = hashlib.sha256(" ".join(safe_content.lower().split()).encode()).hexdigest()
        memory_id = str(uuid.uuid4())
        with self._lock, self._connect() as connection:
            existing = connection.execute(
                "SELECT * FROM memories WHERE memory_type = ? AND content_hash = ?",
                (memory_type, content_hash),
            ).fetchone()
            if existing:
                return {"memory": self._row(existing), "created": False, "redactions": redactions}
            connection.execute(
                "INSERT INTO memories(id, content, memory_type, source, verified, related_id, content_hash) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (memory_id, safe_content, memory_type, source, int(verified), related_id, content_hash),
            )
            connection.execute(
                "INSERT INTO memories_fts(memory_id, content, memory_type) VALUES (?, ?, ?)",
                (memory_id, safe_content, memory_type),
            )
            row = connection.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
        return {"memory": self._row(row), "created": True, "redactions": redactions}

    def search(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        words = _WORD.findall(query)
        if not words:
            return []
        expression = " OR ".join(f'"{word.replace(chr(34), chr(34) * 2)}"' for word in words[:16])
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT m.* FROM memories_fts f JOIN memories m ON m.id=f.memory_id "
                "WHERE memories_fts MATCH ? ORDER BY bm25(memories_fts) LIMIT ?",
                (expression, max(1, min(limit, 50))),
            ).fetchall()
        return [self._row(row) for row in rows]

    def get_memory(self, memory_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM memories WHERE id=?", (memory_id,)).fetchone()
        return self._row(row) if row else None

    def update_memory(self, memory_id: str, content: str) -> dict[str, Any] | None:
        safe_content, _ = redact_secrets(content.strip())
        if not safe_content:
            raise ValueError("Memory content is empty after secret filtering.")
        content_hash = hashlib.sha256(
            " ".join(safe_content.lower().split()).encode()
        ).hexdigest()
        with self._lock:
            with self._connect() as connection:
                row = connection.execute(
                    "SELECT vector_indexed FROM memories WHERE id=?", (memory_id,)
                ).fetchone()
                if not row:
                    return None
                duplicate = connection.execute(
                    "SELECT id FROM memories WHERE memory_type=(SELECT memory_type FROM memories WHERE id=?) "
                    "AND content_hash=? AND id<>?",
                    (memory_id, content_hash, memory_id),
                ).fetchone()
                if duplicate:
                    raise ValueError("An equivalent memory already exists.")
                if row["vector_indexed"]:
                    self._collection().delete(ids=[memory_id])
                connection.execute(
                    "UPDATE memories SET content=?, content_hash=?, vector_indexed=0 WHERE id=?",
                    (safe_content, content_hash, memory_id),
                )
                connection.execute("DELETE FROM memories_fts WHERE memory_id=?", (memory_id,))
                connection.execute(
                    "INSERT INTO memories_fts(memory_id, content, memory_type) "
                    "SELECT id, content, memory_type FROM memories WHERE id=?",
                    (memory_id,),
                )
            return self.get_memory(memory_id)

    def memory_enabled(self) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT value FROM memory_preferences WHERE key='enabled'"
            ).fetchone()
        return bool(row and row["value"] == "true")

    def set_memory_enabled(self, enabled: bool) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO memory_preferences(key, value) VALUES ('enabled', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                ("true" if enabled else "false",),
            )

    def list_memories(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM memories ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 10000)),),
            ).fetchall()
        return [self._row(row) for row in rows]

    def mark_vector_indexed(self, memory_id: str, indexed: bool) -> None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE memories SET vector_indexed=? WHERE id=?",
                (int(indexed), memory_id),
            )

    def _collection(self):
        if self._chroma_collection is not None:
            return self._chroma_collection
        try:
            import chromadb
        except ImportError as exc:
            raise RuntimeError("ChromaDB is not installed; install backend/requirements-memory.txt.") from exc
        client = chromadb.PersistentClient(path=str(self.chroma_path))
        self._chroma_collection = client.get_or_create_collection(
            name="gorkhe_memories",
            metadata={"hnsw:space": "cosine"},
            embedding_function=None,
        )
        return self._chroma_collection

    def add_vector(self, memory_id: str, content: str, embedding: list[float]) -> None:
        self._collection().upsert(
            ids=[memory_id],
            documents=[content],
            embeddings=[embedding],
        )
        self.mark_vector_indexed(memory_id, True)

    def semantic_search(self, embedding: list[float], limit: int = 8) -> list[dict[str, Any]]:
        result = self._collection().query(
            query_embeddings=[embedding],
            n_results=max(1, min(limit, 50)),
            include=["distances"],
        )
        ids = result.get("ids", [[]])[0]
        if not ids:
            return []
        placeholders = ",".join("?" for _ in ids)
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM memories WHERE id IN ({placeholders})",
                ids,
            ).fetchall()
        by_id = {row["id"]: self._row(row) for row in rows}
        return [by_id[memory_id] for memory_id in ids if memory_id in by_id]

    def delete_memory(self, memory_id: str) -> bool:
        with self._lock:
            with self._connect() as connection:
                row = connection.execute(
                    "SELECT id, vector_indexed FROM memories WHERE id=?", (memory_id,)
                ).fetchone()
                if not row:
                    return False
                if row["vector_indexed"]:
                    self._collection().delete(ids=[memory_id])
                connection.execute("DELETE FROM memories_fts WHERE memory_id=?", (memory_id,))
                connection.execute("DELETE FROM memories WHERE id=?", (memory_id,))
        return True

    def clear(self) -> int:
        with self._lock:
            with self._connect() as connection:
                count = connection.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
                vector_count = connection.execute(
                    "SELECT COUNT(*) FROM memories WHERE vector_indexed=1"
                ).fetchone()[0]
            collection = self._chroma_collection
            if collection is None and (vector_count or self.chroma_path.exists()):
                collection = self._collection()
            if collection is not None:
                ids = collection.get(include=[])["ids"]
                if ids:
                    collection.delete(ids=ids)
            with self._connect() as connection:
                connection.execute("DELETE FROM memories_fts")
                connection.execute("DELETE FROM memories")
                connection.execute("DELETE FROM feedback")
                connection.execute("DELETE FROM commands")
        return count

    def stats(self) -> dict[str, Any]:
        with self._connect() as connection:
            total = connection.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
            vector = connection.execute("SELECT COUNT(*) FROM memories WHERE vector_indexed=1").fetchone()[0]
            commands = connection.execute("SELECT COUNT(*) FROM commands").fetchone()[0]
            feedback = connection.execute("SELECT COUNT(*) FROM feedback").fetchone()[0]
            types = connection.execute(
                "SELECT memory_type, COUNT(*) AS count FROM memories GROUP BY memory_type"
            ).fetchall()
        return {
            "database": "sqlite-local",
            "sqlite_available": True,
            "total_memories": total,
            "vector_indexed_memories": vector,
            "memory_types": {row["memory_type"]: row["count"] for row in types},
            "commands": commands,
            "feedback": feedback,
        }

    def record_command(
        self,
        original_text: str,
        parsed_intent: dict[str, Any],
        result: str,
        error: str | None,
        sensors: dict[str, Any],
    ) -> str:
        safe_text, _ = redact_secrets(original_text)
        command_id = str(uuid.uuid4())
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO commands(id, original_text, parsed_intent, requested_action, result, error, sensor_snapshot) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    command_id,
                    safe_text,
                    json.dumps(parsed_intent, separators=(",", ":")),
                    parsed_intent.get("action"),
                    result,
                    error,
                    json.dumps(sensors, separators=(",", ":")),
                ),
            )
        return command_id

    def add_feedback(
        self,
        command_id: str,
        outcome: str,
        correction: str | None,
        verified: bool,
    ) -> dict[str, Any]:
        safe_correction, redactions = redact_secrets(correction.strip()) if correction else (None, 0)
        with self._connect() as connection:
            command = connection.execute("SELECT * FROM commands WHERE id=?", (command_id,)).fetchone()
            if not command:
                raise ValueError("Command history entry not found.")
            feedback_id = str(uuid.uuid4())
            connection.execute(
                "INSERT INTO feedback(id, command_id, outcome, correction, verified) VALUES (?, ?, ?, ?, ?)",
                (feedback_id, command_id, outcome, safe_correction, int(verified)),
            )
        memory = None
        if safe_correction and outcome == "correction" and self.memory_enabled():
            content = (
                f"User correction to command '{command['original_text']}': {safe_correction}. "
                f"Original interpretation: {command['parsed_intent']}."
            )
            memory = self.add_memory(
                content,
                "learning",
                "user_feedback",
                verified=verified,
                related_id=command_id,
            )
        return {"feedback_id": feedback_id, "memory": memory, "redactions": redactions}

    def command_history(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as connection:
            commands = connection.execute(
                "SELECT * FROM commands ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
            result = []
            for command in commands:
                item = dict(command)
                item["parsed_intent"] = json.loads(item["parsed_intent"])
                item["sensor_snapshot"] = json.loads(item["sensor_snapshot"])
                item["feedback"] = [
                    dict(row) for row in connection.execute(
                        "SELECT id, outcome, correction, verified, created_at FROM feedback "
                        "WHERE command_id=? ORDER BY created_at",
                        (item["id"],),
                    ).fetchall()
                ]
                result.append(item)
        return result
