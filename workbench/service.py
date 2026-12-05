"""High-level WorkbenchService coordinating KB Q&A, MAS runs, and Obsidian export."""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

from dotenv import load_dotenv
from google.adk.agents import Agent
from google.adk.models import Gemini
from google.adk.workflow import Workflow
from google.genai import types

from app.agent import build_workflow
from app.kb_assistant import build_kb_assistant
from app.nodes import _as_dict
from kb.config import load_config
from kb.tools import KnowledgeTools, build_tools
from workbench.exporters import save_to_vault, to_ink, to_vault_note
from workbench.runner import RunResult, run_agent
from workbench.storage import HistoryStore

WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#([^\]|]+))?(?:\|([^\]]+))?\]\]")
FRAGMENT_RE = re.compile(
    r'<fragment\s+source="([^"]+)"\s+path="([^"]+)"\s+distance="([^"]+)">\n(.*?)\n</fragment>',
    re.DOTALL,
)
NOTE_RE = re.compile(
    r'<note\s+source="([^"]+)"\s+path="([^"]+)"[^>]*>',
)


@dataclass
class Answer:
    """Result of a KB assistant question with verified Obsidian citations."""

    run_id: str
    text: str
    sources: list[str]
    invalid_citations: list[str]
    fragments: list[dict[str, Any]]
    vault_name: str
    result: RunResult

    @property
    def linked_text(self) -> str:
        """Replaces verified [[Note#Heading]] wikilinks with clickable obsidian:// links."""
        verified_set = set(self.sources)

        def _replace(match: re.Match[str]) -> str:
            note = match.group(1).strip()
            heading = (match.group(2) or "").strip()
            alias = (match.group(3) or "").strip()
            canonical = f"[[{note}#{heading}]]" if heading else f"[[{note}]]"
            base_only = f"[[{note}]]"
            if canonical not in verified_set and base_only not in verified_set:
                return match.group(0)
            label = alias or (f"{note}#{heading}" if heading else note)
            url = (
                f"obsidian://open?vault={quote(self.vault_name)}&file={quote(note)}"
            )
            return f"[{label}]({url})"

        return WIKILINK_RE.sub(_replace, self.text)


@dataclass
class TeamRun:
    """Result of running the narrative-team multi-agent workflow."""

    run_id: str
    scene: dict[str, Any]
    report: str
    ink_script: str
    result: RunResult


def _extract_fragments(tool_outputs: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], set[str]]:
    """Extracts retrieved fragment metadata and verified source strings from tool outputs."""
    fragments: list[dict[str, Any]] = []
    verified: set[str] = set()

    for out in tool_outputs:
        resp = out.get("response")
        if isinstance(resp, dict):
            raw_text = str(resp.get("result") or resp.get("output") or resp)
        else:
            raw_text = str(resp or "")

        for m in FRAGMENT_RE.finditer(raw_text):
            src, path, dist, body = m.group(1), m.group(2), m.group(3), m.group(4)
            verified.add(src)
            note_title = src.strip("[]").split("#", 1)[0]
            verified.add(f"[[{note_title}]]")
            fragments.append(
                {
                    "source": src,
                    "path": path,
                    "distance": float(dist),
                    "text": body.strip(),
                }
            )

        for m in NOTE_RE.finditer(raw_text):
            src = m.group(1)
            verified.add(src)

    return fragments, verified


def _verify_citations(text: str, verified: set[str]) -> tuple[list[str], list[str]]:
    """Splits [[...]] citations in text into verified sources and invalid citations."""
    found: list[str] = []
    invalid: list[str] = []
    seen: set[str] = set()

    for m in WIKILINK_RE.finditer(text):
        note = m.group(1).strip()
        heading = (m.group(2) or "").strip()
        canonical = f"[[{note}#{heading}]]" if heading else f"[[{note}]]"
        if canonical in seen:
            continue
        seen.add(canonical)
        if canonical in verified or f"[[{note}]]" in verified:
            found.append(canonical)
        else:
            invalid.append(canonical)

    return found, invalid


class WorkbenchService:
    """Facade for KB Q&A, multi-agent scene design, Obsidian export, and history."""

    def __init__(
        self,
        *,
        kb_tools: KnowledgeTools,
        kb_assistant: Agent,
        workflow: Workflow,
        store: HistoryStore,
        vault_path: Path,
        vault_name: str = "kb-vault",
    ) -> None:
        self.kb_tools = kb_tools
        self.kb_assistant = kb_assistant
        self.workflow = workflow
        self.store = store
        self.vault_path = Path(vault_path).resolve()
        self.vault_name = vault_name

    def obsidian_url(self, note: str, heading: str = "") -> str:
        """Builds an obsidian:// URI pointing to a note in the configured vault."""
        file_ref = f"{note}#{heading}" if heading else note
        return f"obsidian://open?vault={quote(self.vault_name)}&file={quote(file_ref)}"

    def ask(
        self,
        question: str,
        *,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> Answer:
        """Runs the KB assistant on a user question and logs the run."""
        result = run_agent(self.kb_assistant, question, on_event=on_event)
        fragments, verified = _extract_fragments(result.tool_outputs)
        sources, invalid_citations = _verify_citations(result.final_text, verified)

        run_id = self.store.add(
            kind="ask",
            input_text=question,
            output_text=result.final_text,
            llm_calls=result.llm_calls,
            tokens=result.tokens,
            seconds=result.seconds,
            stop_reason="answered",
            details={
                "sources": sources,
                "invalid_citations": invalid_citations,
                "fragments_count": len(fragments),
            },
        )
        return Answer(
            run_id=run_id,
            text=result.final_text,
            sources=sources,
            invalid_citations=invalid_citations,
            fragments=fragments,
            vault_name=self.vault_name,
            result=result,
        )

    def run_team(
        self,
        request: str,
        *,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> TeamRun:
        """Runs the narrative-team MAS workflow and logs the run."""
        result = run_agent(self.workflow, request, on_event=on_event)
        scene = _as_dict(result.state.get("scene"))
        report = str(result.state.get("report") or result.final_text or "")
        ink_script = to_ink(scene) if scene else ""
        stop_reason = str(result.state.get("stop_reason") or "")

        run_id = self.store.add(
            kind="team",
            input_text=request,
            output_text=report,
            llm_calls=result.llm_calls,
            tokens=result.tokens,
            seconds=result.seconds,
            stop_reason=stop_reason,
            details={
                "drafts": int(result.state.get("drafts", 0) or 0),
                "kb_context": str(result.state.get("kb_context") or ""),
            },
        )
        return TeamRun(
            run_id=run_id,
            scene=scene,
            report=report,
            ink_script=ink_script,
            result=result,
        )

    def save_scene(self, run: TeamRun, reviewer: str, folder: str = "Inbox") -> Path:
        """Saves an approved scene report to Obsidian Vault/folder after human review."""
        clean_reviewer = (reviewer or "").strip()
        if not clean_reviewer:
            raise ValueError("Ім'я рецензента є обов'язковим для збереження.")

        note_text = to_vault_note(run.scene, run.report, run.run_id, clean_reviewer)
        title = str(run.scene.get("title") or f"scene-{run.run_id}")
        saved_path = save_to_vault(self.vault_path, note_text, title, folder=folder)
        self.store.mark_saved(run.run_id, str(saved_path))
        return saved_path

    def rate(self, run_id: str, rating: int) -> None:
        """Records a 0/1 thumbs rating for a run."""
        self.store.rate(run_id, rating)


def build_service(env_path: Path | None = None) -> WorkbenchService:
    """Constructs a live WorkbenchService from .env configuration."""
    target_env = env_path or (Path(__file__).resolve().parent.parent / ".env")
    load_dotenv(target_env, override=False)

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ValueError("GEMINI_API_KEY is not set.")

    cfg = load_config(target_env)
    kb_tools = build_tools(cfg)

    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    model = Gemini(
        model=model_name,
        retry_options=types.HttpRetryOptions(attempts=3),
    )

    kb_assistant = build_kb_assistant(model, kb_tools)
    workflow = build_workflow(model, kb_search=lambda q: kb_tools.search_knowledge(q))
    db_path = Path(os.getenv("WORKBENCH_DB", "workbench.db"))
    store = HistoryStore(db_path)
    vault_name = os.getenv("OBSIDIAN_VAULT_NAME", cfg.vault_path.name)

    return WorkbenchService(
        kb_tools=kb_tools,
        kb_assistant=kb_assistant,
        workflow=workflow,
        store=store,
        vault_path=cfg.vault_path,
        vault_name=vault_name,
    )
