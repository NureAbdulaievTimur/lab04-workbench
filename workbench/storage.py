"""SQLite persistence for workbench ask and team runs."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('ask', 'team')),
    created TEXT NOT NULL,
    input TEXT NOT NULL,
    output TEXT NOT NULL,
    llm_calls INTEGER NOT NULL DEFAULT 0,
    tokens INTEGER NOT NULL DEFAULT 0,
    seconds REAL NOT NULL DEFAULT 0.0,
    stop_reason TEXT NOT NULL DEFAULT '',
    rating INTEGER CHECK (rating IN (0, 1)),
    saved_path TEXT NOT NULL DEFAULT '',
    details TEXT NOT NULL DEFAULT '{}'
);
"""


class HistoryStore:
    """SQLite-backed history and metrics store for workbench runs."""

    def __init__(self, db_path: Path | str = "workbench.db") -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(SCHEMA_SQL)
            conn.commit()

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        raw_details = data.get("details") or "{}"
        try:
            data["details"] = json.loads(raw_details)
        except (TypeError, ValueError):
            data["details"] = {}
        return data

    def add(
        self,
        *,
        kind: str,
        input_text: str,
        output_text: str,
        llm_calls: int = 0,
        tokens: int = 0,
        seconds: float = 0.0,
        stop_reason: str = "",
        details: dict[str, Any] | None = None,
        run_id: str | None = None,
    ) -> str:
        """Inserts a new run record and returns its ID."""
        rid = run_id or uuid4().hex[:12]
        created = datetime.now(timezone.utc).isoformat(timespec="seconds")
        details_json = json.dumps(details or {}, ensure_ascii=False)

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO runs (
                    id, kind, created, input, output, llm_calls, tokens, seconds,
                    stop_reason, rating, saved_path, details
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, '', ?)
                """,
                (
                    rid,
                    kind,
                    created,
                    input_text,
                    output_text,
                    int(llm_calls),
                    int(tokens),
                    float(seconds),
                    stop_reason,
                    details_json,
                ),
            )
            conn.commit()
        return rid

    def rate(self, run_id: str, rating: int) -> None:
        """Sets thumbs rating (0 or 1) for a run."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE runs SET rating = ? WHERE id = ?",
                (rating, run_id),
            )
            conn.commit()

    def mark_saved(self, run_id: str, saved_path: str) -> None:
        """Records the Obsidian vault path where an approved artifact was saved."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE runs SET saved_path = ? WHERE id = ?",
                (saved_path, run_id),
            )
            conn.commit()

    def get(self, run_id: str) -> dict[str, Any] | None:
        """Fetches a single run record by ID, or None if not found."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return self._row_to_dict(row) if row is not None else None

    def list(self, limit: int = 100, kind: str | None = None) -> list[dict[str, Any]]:
        """Lists recent runs ordered newest-first, optionally filtered by kind."""
        with self._connect() as conn:
            if kind is not None:
                rows = conn.execute(
                    "SELECT * FROM runs WHERE kind = ? ORDER BY created DESC, rowid DESC LIMIT ?",
                    (kind, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM runs ORDER BY created DESC, rowid DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def summary(self) -> dict[str, Any]:
        """Computes aggregate metrics across all stored runs."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_runs,
                    SUM(CASE WHEN kind = 'ask' THEN 1 ELSE 0 END) AS ask_runs,
                    SUM(CASE WHEN kind = 'team' THEN 1 ELSE 0 END) AS team_runs,
                    COALESCE(AVG(seconds), 0.0) AS avg_seconds,
                    COALESCE(SUM(tokens), 0) AS total_tokens,
                    COALESCE(SUM(llm_calls), 0) AS total_llm_calls,
                    SUM(CASE WHEN rating IS NOT NULL THEN 1 ELSE 0 END) AS rated_count,
                    SUM(CASE WHEN rating = 1 THEN 1 ELSE 0 END) AS positive_ratings,
                    SUM(CASE WHEN saved_path != '' THEN 1 ELSE 0 END) AS saved_count
                FROM runs
                """
            ).fetchone()

        total_runs = int(row["total_runs"] or 0)
        rated_count = int(row["rated_count"] or 0)
        positive_ratings = int(row["positive_ratings"] or 0)
        approval_rate = (positive_ratings / rated_count) if rated_count > 0 else 0.0

        return {
            "total_runs": total_runs,
            "ask_runs": int(row["ask_runs"] or 0),
            "team_runs": int(row["team_runs"] or 0),
            "avg_seconds": round(float(row["avg_seconds"] or 0.0), 2),
            "total_tokens": int(row["total_tokens"] or 0),
            "total_llm_calls": int(row["total_llm_calls"] or 0),
            "rated_count": rated_count,
            "positive_ratings": positive_ratings,
            "approval_rate": round(approval_rate, 3),
            "saved_count": int(row["saved_count"] or 0),
        }
