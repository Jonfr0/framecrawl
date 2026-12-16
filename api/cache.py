from __future__ import annotations

from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
from typing import Any


class TranscriptCache:
    """Lightweight local SQLite cache for self-hosted Framecrawl instances."""

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = Path(db_path or os.getenv("FRAMECRAWL_CACHE_DB", "framecrawl_cache.db"))
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS transcripts (
                    cache_key TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    title TEXT NOT NULL,
                    duration TEXT,
                    duration_seconds REAL,
                    source TEXT NOT NULL,
                    segments_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )
            conn.commit()

    @staticmethod
    def key_for(url: str) -> str:
        return hashlib.sha256(url.strip().encode("utf-8")).hexdigest()

    def get(self, url: str) -> dict[str, Any] | None:
        key = self.key_for(url)
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM transcripts WHERE cache_key = ?", (key,)).fetchone()
            if not row:
                return None
            return {
                "url": row["url"],
                "platform": row["platform"],
                "title": row["title"],
                "duration": row["duration"],
                "duration_seconds": row["duration_seconds"],
                "source": row["source"],
                "segments": json.loads(row["segments_json"]),
            }

    def set(self, url: str, data: dict[str, Any]) -> None:
        key = self.key_for(url)
        with closing(self._connect()) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO transcripts
                    (cache_key, url, platform, title, duration, duration_seconds, source, segments_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    key,
                    url,
                    str(data.get("platform") or "web"),
                    str(data.get("title") or "Untitled"),
                    data.get("duration"),
                    data.get("duration_seconds"),
                    str(data.get("source") or "transcription"),
                    json.dumps(data.get("segments") or []),
                    time.time(),
                ),
            )
            conn.commit()
