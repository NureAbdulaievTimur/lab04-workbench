"""Offline tests for workbench.storage."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from workbench.storage import HistoryStore


def test_storage_crud_and_summary(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "test.db")

    r1 = store.add(
        kind="ask",
        input_text="Як іменувати вузли?",
        output_text="У snake_case.",
        llm_calls=2,
        tokens=60,
        seconds=1.5,
        stop_reason="answered",
    )
    r2 = store.add(
        kind="team",
        input_text="Сцена в бункері",
        output_text="# Сцена",
        llm_calls=4,
        tokens=140,
        seconds=2.5,
        stop_reason="approved",
    )

    store.rate(r1, 1)
    store.rate(r2, 0)
    store.mark_saved(r2, "Inbox/scene.md")

    fetched = store.get(r2)
    assert fetched is not None
    assert fetched["saved_path"] == "Inbox/scene.md"
    assert fetched["rating"] == 0

    rows = store.list(limit=10)
    assert len(rows) == 2
    assert len(store.list(kind="ask")) == 1

    summary = store.summary()
    assert summary["total_runs"] == 2
    assert summary["ask_runs"] == 1
    assert summary["team_runs"] == 1
    assert summary["total_tokens"] == 200
    assert summary["total_llm_calls"] == 6
    assert summary["rated_count"] == 2
    assert summary["positive_ratings"] == 1
    assert summary["approval_rate"] == 0.5
    assert summary["saved_count"] == 1


def test_storage_check_constraints(tmp_path: Path) -> None:
    store = HistoryStore(tmp_path / "constraints.db")

    with pytest.raises(sqlite3.IntegrityError):
        store.add(kind="invalid_kind", input_text="x", output_text="y")

    rid = store.add(kind="ask", input_text="q", output_text="a")
    with pytest.raises(sqlite3.IntegrityError):
        store.rate(rid, 5)
