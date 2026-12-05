"""Shared pytest fixtures for offline workbench tests."""

from __future__ import annotations

from pathlib import Path

import pytest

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
TEST_VAULT = REPO_ROOT / "tests" / "vault"


@pytest.fixture()
def indexed_vault(tmp_path: Path) -> tuple[Path, KnowledgeTools]:
    """Creates a temporary copy of tests/vault (or fallback note) and indexes it with HashEmbedder."""
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir(parents=True, exist_ok=True)

    if TEST_VAULT.exists():
        for md_file in TEST_VAULT.rglob("*.md"):
            rel = md_file.relative_to(TEST_VAULT)
            dest = vault_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(md_file.read_text(encoding="utf-8"), encoding="utf-8")

    # Ensure at least one predictable note exists for deterministic tests
    sample_note = vault_dir / "Ink Rules.md"
    if not sample_note.exists():
        sample_note.write_text(
            "---\ntags: [ink, unity]\n---\n# Ink Rules\n\n## Naming\n"
            "Use snake_case for knots and variables in Ink.\n",
            encoding="utf-8",
        )

    embedder = HashEmbedder(dim=128)
    store = KnowledgeStore(
        chroma_path=tmp_path / "chroma",
        collection_name="test_kb",
        embedder=embedder,
    )
    for note in iter_notes(vault_dir):
        chunks = chunk_note(note, max_chars=1200)
        store.replace_note(note, chunks)

    tools = KnowledgeTools(
        vault_path=vault_dir,
        store=store,
        top_k=4,
        max_distance=1.5,
    )
    return vault_dir, tools


@pytest.fixture()
def offline_service(tmp_path: Path, indexed_vault: tuple[Path, KnowledgeTools]) -> WorkbenchService:
    """Returns a fully offline WorkbenchService backed by ScriptedLlm and ToolCallingLlm."""
    vault_dir, kb_tools = indexed_vault
    kb_llm = ToolCallingLlm()
    team_llm = ScriptedLlm(build_team_llm_routes())

    kb_assistant = build_kb_assistant(kb_llm, kb_tools)
    workflow = build_workflow(team_llm, kb_search=lambda q: kb_tools.search_knowledge(q))
    store = HistoryStore(tmp_path / "workbench.db")

    return WorkbenchService(
        kb_tools=kb_tools,
        kb_assistant=kb_assistant,
        workflow=workflow,
        store=store,
        vault_path=vault_dir,
        vault_name="test-vault",
    )
