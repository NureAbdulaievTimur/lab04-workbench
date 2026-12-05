"""Offline tests for workbench.exporters."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.fixtures import sample_scene_draft
from workbench.exporters import save_to_vault, slugify, to_ink, to_vault_note


def test_slugify_cyrillic_and_fallback() -> None:
    assert slugify("Вхід у лабораторію №1!") == "вхід-у-лабораторію-1"
    assert slugify("   ---   ") == "narrative-scene"
    long_title = "а" * 120
    assert len(slugify(long_title)) == 80


def test_to_ink_generates_valid_knot_and_choices() -> None:
    scene = sample_scene_draft().model_dump()
    ink = to_ink(scene)
    assert "=== vkhid_u_pokynutu_laboratoriyu ===" in ink
    assert "* [Оглянути журнал термінала] // choice_inspect_terminal" in ink
    assert "~ clue_terminal = true" in ink
    assert "-> terminal_log" in ink
    assert "-> END" in ink


def test_save_to_vault_non_overwriting_and_traversal(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    scene = sample_scene_draft().model_dump()
    note = to_vault_note(scene, "# Report\n\nBody.", "run123", "Олена")

    p1 = save_to_vault(vault, note, scene["title"])
    p2 = save_to_vault(vault, note, scene["title"])

    assert p1.parent == vault / "Inbox"
    assert p1.name.endswith(".md")
    assert p2.name.endswith("(2).md")
    assert "approved_by: Олена" in p1.read_text(encoding="utf-8")

    with pytest.raises(ValueError):
        save_to_vault(vault, note, "bad", folder="../escape")

    with pytest.raises(ValueError):
        save_to_vault(vault, note, "bad", folder="/tmp/outside")
