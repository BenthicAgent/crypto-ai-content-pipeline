"""SQLite persistence for source items, topic states, and artifacts."""

from __future__ import annotations

from pathlib import Path
import sqlite3
from typing import Any

from content_pipeline.models import SourceItem, dumps_json, loads_json, utc_now_iso, validate_transition


class QueueStore:
    """Small SQLite data store used by the CLI and tests."""

    def __init__(self, database_path: str) -> None:
        self.database_path = database_path
        if database_path != ":memory:":
            Path(database_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(database_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.initialize()

    def close(self) -> None:
        self.conn.close()

    def initialize(self) -> None:
        """Create tables if they do not already exist."""

        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS source_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                unique_key TEXT NOT NULL UNIQUE,
                source_name TEXT NOT NULL,
                source_type TEXT NOT NULL,
                external_id TEXT,
                title TEXT NOT NULL,
                url TEXT,
                author TEXT,
                content TEXT,
                published_at TEXT,
                fetched_at TEXT NOT NULL,
                raw_json TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS topics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fingerprint TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                summary TEXT,
                urls_json TEXT NOT NULL,
                source_item_ids_json TEXT NOT NULL,
                relevance_score REAL NOT NULL,
                freshness_score REAL NOT NULL,
                source_quality_score REAL NOT NULL,
                novelty_score REAL NOT NULL,
                risk_score REAL NOT NULL,
                total_score REAL NOT NULL,
                confidence TEXT NOT NULL,
                risk_level TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS artifacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                content TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                path TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(topic_id) REFERENCES topics(id) ON DELETE CASCADE
            );
            """
        )
        self.conn.commit()

    def reset(self) -> None:
        """Drop and recreate all local pipeline tables."""

        self.conn.executescript(
            """
            DROP TABLE IF EXISTS artifacts;
            DROP TABLE IF EXISTS topics;
            DROP TABLE IF EXISTS source_items;
            """
        )
        self.conn.commit()
        self.initialize()

    def upsert_source_item(self, item: SourceItem) -> int:
        """Insert or update a source item and return its database id."""

        now = utc_now_iso()
        unique_key = item.unique_key()
        self.conn.execute(
            """
            INSERT INTO source_items (
                unique_key, source_name, source_type, external_id, title, url,
                author, content, published_at, fetched_at, raw_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(unique_key) DO UPDATE SET
                source_name=excluded.source_name,
                source_type=excluded.source_type,
                external_id=excluded.external_id,
                title=excluded.title,
                url=excluded.url,
                author=excluded.author,
                content=excluded.content,
                published_at=excluded.published_at,
                fetched_at=excluded.fetched_at,
                raw_json=excluded.raw_json
            """,
            (
                unique_key,
                item.source_name,
                item.source_type,
                item.external_id,
                item.title,
                item.url,
                item.author,
                item.content,
                item.published_at,
                now,
                dumps_json(item.raw),
            ),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT id FROM source_items WHERE unique_key = ?", (unique_key,)).fetchone()
        if row is None:
            raise RuntimeError(f"Failed to upsert source item: {unique_key}")
        return int(row["id"])

    def existing_topic_fingerprints(self) -> set[str]:
        rows = self.conn.execute("SELECT fingerprint FROM topics").fetchall()
        return {str(row["fingerprint"]) for row in rows}

    def upsert_topic(self, record: dict[str, Any]) -> int:
        """Insert or refresh topic scoring while preserving the current queue state."""

        now = utc_now_iso()
        existing = self.conn.execute(
            "SELECT id, status, created_at FROM topics WHERE fingerprint = ?",
            (record["fingerprint"],),
        ).fetchone()
        status = existing["status"] if existing else record.get("status", "discovered")
        created_at = existing["created_at"] if existing else now
        self.conn.execute(
            """
            INSERT INTO topics (
                fingerprint, title, summary, urls_json, source_item_ids_json,
                relevance_score, freshness_score, source_quality_score,
                novelty_score, risk_score, total_score, confidence, risk_level,
                status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(fingerprint) DO UPDATE SET
                title=excluded.title,
                summary=excluded.summary,
                urls_json=excluded.urls_json,
                source_item_ids_json=excluded.source_item_ids_json,
                relevance_score=excluded.relevance_score,
                freshness_score=excluded.freshness_score,
                source_quality_score=excluded.source_quality_score,
                novelty_score=excluded.novelty_score,
                risk_score=excluded.risk_score,
                total_score=excluded.total_score,
                confidence=excluded.confidence,
                risk_level=excluded.risk_level,
                status=excluded.status,
                updated_at=excluded.updated_at
            """,
            (
                record["fingerprint"],
                record["title"],
                record.get("summary", ""),
                dumps_json(record.get("urls", [])),
                dumps_json(record.get("source_item_ids", [])),
                float(record["relevance_score"]),
                float(record["freshness_score"]),
                float(record["source_quality_score"]),
                float(record["novelty_score"]),
                float(record["risk_score"]),
                float(record["total_score"]),
                record["confidence"],
                record["risk_level"],
                status,
                created_at,
                now,
            ),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT id FROM topics WHERE fingerprint = ?", (record["fingerprint"],)).fetchone()
        if row is None:
            raise RuntimeError(f"Failed to upsert topic: {record['fingerprint']}")
        return int(row["id"])

    def get_topic(self, topic_id: int) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM topics WHERE id = ?", (topic_id,)).fetchone()
        if row is None:
            raise KeyError(f"Topic not found: {topic_id}")
        return self._topic_from_row(row)

    def get_topic_by_fingerprint(self, fingerprint: str) -> dict[str, Any]:
        row = self.conn.execute("SELECT * FROM topics WHERE fingerprint = ?", (fingerprint,)).fetchone()
        if row is None:
            raise KeyError(f"Topic not found: {fingerprint}")
        return self._topic_from_row(row)

    def list_topics(self, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if status:
            rows = self.conn.execute(
                "SELECT * FROM topics WHERE status = ? ORDER BY total_score DESC, updated_at DESC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM topics ORDER BY total_score DESC, updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._topic_from_row(row) for row in rows]

    def update_topic_status(self, topic_id: int, next_status: str) -> dict[str, Any]:
        topic = self.get_topic(topic_id)
        validate_transition(topic["status"], next_status)
        self.conn.execute(
            "UPDATE topics SET status = ?, updated_at = ? WHERE id = ?",
            (next_status, utc_now_iso(), topic_id),
        )
        self.conn.commit()
        return self.get_topic(topic_id)

    def get_source_items_for_topic(self, topic_id: int) -> list[SourceItem]:
        topic = self.get_topic(topic_id)
        ids = topic["source_item_ids"]
        if not ids:
            return []
        placeholders = ",".join(["?"] * len(ids))
        rows = self.conn.execute(f"SELECT * FROM source_items WHERE id IN ({placeholders})", ids).fetchall()
        return [self._source_item_from_row(row) for row in rows]

    def add_artifact(
        self,
        topic_id: int,
        kind: str,
        content: str,
        metadata: dict[str, Any] | None = None,
        path: str | None = None,
    ) -> int:
        """Persist generated research notes, drafts, and asset specs."""

        cursor = self.conn.execute(
            """
            INSERT INTO artifacts (topic_id, kind, content, metadata_json, path, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (topic_id, kind, content, dumps_json(metadata or {}), path, utc_now_iso()),
        )
        self.conn.commit()
        return int(cursor.lastrowid)

    def list_artifacts(self, topic_id: int) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM artifacts WHERE topic_id = ? ORDER BY created_at ASC, id ASC",
            (topic_id,),
        ).fetchall()
        return [
            {
                "id": int(row["id"]),
                "topic_id": int(row["topic_id"]),
                "kind": row["kind"],
                "content": row["content"],
                "metadata": loads_json(row["metadata_json"], {}),
                "path": row["path"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def _topic_from_row(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": int(row["id"]),
            "fingerprint": row["fingerprint"],
            "title": row["title"],
            "summary": row["summary"],
            "urls": loads_json(row["urls_json"], []),
            "source_item_ids": loads_json(row["source_item_ids_json"], []),
            "relevance_score": float(row["relevance_score"]),
            "freshness_score": float(row["freshness_score"]),
            "source_quality_score": float(row["source_quality_score"]),
            "novelty_score": float(row["novelty_score"]),
            "risk_score": float(row["risk_score"]),
            "total_score": float(row["total_score"]),
            "confidence": row["confidence"],
            "risk_level": row["risk_level"],
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _source_item_from_row(self, row: sqlite3.Row) -> SourceItem:
        return SourceItem(
            source_name=row["source_name"],
            source_type=row["source_type"],
            title=row["title"],
            url=row["url"] or "",
            author=row["author"] or "",
            content=row["content"] or "",
            published_at=row["published_at"] or "",
            external_id=row["external_id"] or "",
            raw=loads_json(row["raw_json"], {}),
        )
