"""Offline demo mode for streamlit_app.py using ScriptedLlm, ToolCallingLlm, and HashEmbedder."""

from __future__ import annotations

import tempfile
from pathlib import Path

import streamlit as st

from app.agent import build_workflow
from app.kb_assistant import build_kb_assistant
from kb.chunker import chunk_note
from kb.embedder import HashEmbedder
from kb.store import KnowledgeStore
from kb.tools import KnowledgeTools
from kb.vault import iter_notes
from tests.fixtures import build_team_llm_routes
from tests.scripted import ScriptedLlm, ToolCallingLlm
from workbench.service import WorkbenchService
from workbench.storage import HistoryStore

REPO_ROOT = Path(__file__).resolve().parent.parent


@st.cache_resource
def build_demo_service() -> WorkbenchService:
    """Builds an offline demo WorkbenchService over tests/vault/ with no API key."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="lab04_demo_"))
    vault_dir = tmp_dir / "vault"
    vault_dir.mkdir(parents=True, exist_ok=True)

    src_vault = REPO_ROOT / "tests" / "vault"
    if src_vault.exists():
        for md in src_vault.rglob("*.md"):
            dest = vault_dir / md.relative_to(src_vault)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(md.read_text(encoding="utf-8"), encoding="utf-8")

    embedder = HashEmbedder(dim=128)
    store = KnowledgeStore(
        chroma_path=tmp_dir / "chroma",
        collection_name="demo_kb",
        embedder=embedder,
    )
    for note in iter_notes(vault_dir):
        store.replace_note(note, chunk_note(note, max_chars=1200))

    kb_tools = KnowledgeTools(
        vault_path=vault_dir,
        store=store,
        top_k=4,
        max_distance=1.5,
    )
    kb_assistant = build_kb_assistant(ToolCallingLlm(), kb_tools)
    workflow = build_workflow(
        ScriptedLlm(build_team_llm_routes()),
        kb_search=lambda q: kb_tools.search_knowledge(q),
    )
    history = HistoryStore(tmp_dir / "demo_workbench.db")

    return WorkbenchService(
        kb_tools=kb_tools,
        kb_assistant=kb_assistant,
        workflow=workflow,
        store=history,
        vault_path=vault_dir,
        vault_name="demo-vault",
    )


if "service" not in st.session_state:
    st.session_state["service"] = build_demo_service()

import streamlit_app  # noqa: E402,F401
