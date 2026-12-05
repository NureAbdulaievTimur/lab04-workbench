"""Offline tests for workbench.service."""

from __future__ import annotations

from pathlib import Path

import pytest

from workbench.service import WorkbenchService


def test_ask_verifies_sources_and_builds_obsidian_links(offline_service: WorkbenchService) -> None:
    ans = offline_service.ask("snake_case naming rules in Ink")

    assert ans.sources, "Expected at least one verified source citation"
    assert ans.invalid_citations == []
    assert "obsidian://open?vault=test-vault&file=" in ans.linked_text

    stored = offline_service.store.get(ans.run_id)
    assert stored is not None
    assert stored["kind"] == "ask"


def test_run_team_populates_kb_context_and_save_requires_reviewer(
    offline_service: WorkbenchService,
    tmp_path: Path,
) -> None:
    events: list[str] = []
    run = offline_service.run_team(
        "Сцена входу в покинуту лабораторію з терміналом та двома виборами.",
        on_event=lambda rec: events.append(str(rec.get("node") or "").split("@")[0]),
    )

    assert "retrieve_context" in events
    assert run.result.state.get("kb_context")
    assert run.result.state.get("stop_reason") == "approved"
    assert "=== " in run.ink_script

    with pytest.raises(ValueError):
        offline_service.save_scene(run, reviewer="   ")

    saved = offline_service.save_scene(run, reviewer="Олена")
    assert saved.exists()
    assert saved.parent.name == "Inbox"

    stored = offline_service.store.get(run.run_id)
    assert stored is not None
    assert stored["saved_path"] == str(saved)
