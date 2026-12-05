"""Offline Streamlit AppTest suite for streamlit_app.py."""

from __future__ import annotations

import pytest
from streamlit.testing.v1 import AppTest

from workbench.service import WorkbenchService


def test_ui_renders_three_tabs_without_errors(offline_service: WorkbenchService) -> None:
    at = AppTest.from_file("../streamlit_app.py", default_timeout=30)
    at.session_state["service"] = offline_service
    at.run()

    assert not at.exception
    assert len(at.tabs) == 3


def test_ui_kb_chat_shows_obsidian_links(offline_service: WorkbenchService) -> None:
    at = AppTest.from_file("../streamlit_app.py", default_timeout=30)
    at.session_state["service"] = offline_service
    at.run()

    at.chat_input[0].set_value("snake_case naming rules in Ink").run()
    assert not at.exception

    assistant_msgs = [m for m in at.chat_message if m.avatar == "assistant"]
    assert assistant_msgs
    body = "\n".join(md.value for md in assistant_msgs[-1].markdown)
    assert "obsidian://open?vault=test-vault&file=" in body


def test_ui_team_run_and_human_approval_gate(offline_service: WorkbenchService) -> None:
    at = AppTest.from_file("../streamlit_app.py", default_timeout=30)
    at.session_state["service"] = offline_service
    at.run()

    at.text_area[0].input("Сцена входу в покинуту лабораторію з терміналом.")
    run_btn = next(b for b in at.button if b.label == "Запустити команду")
    run_btn.click().run()
    assert not at.exception

    save_btn = next(b for b in at.button if b.label == "Зберегти в Obsidian (Inbox)")
    assert save_btn.disabled is True

    at.text_input(key="reviewer_name").set_value("Олена").run()
    save_btn = next(b for b in at.button if b.label == "Зберегти в Obsidian (Inbox)")
    assert save_btn.disabled is True

    at.checkbox(key="confirm_save").check().run()
    save_btn = next(b for b in at.button if b.label == "Зберегти в Obsidian (Inbox)")
    assert save_btn.disabled is False

    save_btn.click().run()
    assert not at.exception
    inbox = offline_service.vault_path / "Inbox"
    assert inbox.exists()
    assert len(list(inbox.glob("*.md"))) == 1


def test_ui_missing_config_shows_error_and_info(monkeypatch: pytest.MonkeyPatch) -> None:
    import streamlit as st

    st.cache_resource.clear()
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OBSIDIAN_VAULT", raising=False)
    monkeypatch.setattr("workbench.service.load_dotenv", lambda *a, **kw: False)

    at = AppTest.from_file("../streamlit_app.py", default_timeout=30)
    at.run()

    assert len(at.error) >= 1
    assert len(at.info) >= 1
