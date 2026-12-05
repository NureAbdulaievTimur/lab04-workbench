"""Root workflow definition and App export for narrative-team."""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from google.adk.agents.context import Context
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.models.base_llm import BaseLlm
from google.adk.workflow import JoinNode
from google.adk.workflow import START
from google.adk.workflow import Workflow
from google.genai import types

from .agents import build_agents
from .nodes import format_check
from .nodes import gate
from .nodes import intake
from .nodes import publish
from .nodes import reject


KbSearch = Callable[[str], str]


def build_workflow(
    model: BaseLlm | str,
    kb_search: KbSearch | None = None,
) -> Workflow:
    """Builds the narrative-team Workflow graph."""
    agents = build_agents(model)
    writer = agents["writer"]
    ink_architect = agents["ink_architect"]
    ux_auditor = agents["ux_auditor"]
    narrative_lead = agents["narrative_lead"]
    reviews = JoinNode(name="reviews")

    def retrieve_context(ctx: Context, node_input: Any) -> Any:
        """Retrieves relevant KB fragments for the request and stores them in state."""
        request = str(ctx.state.get("request", "") or "")
        ctx.state["kb_context"] = (
            kb_search(request) if kb_search is not None else "NOT_FOUND: no knowledge base"
        )
        return node_input

    return Workflow(
        name="narrative_team",
        max_concurrency=2,
        edges=[
            (START, intake, {"ok": retrieve_context, "reject": reject}),
            (retrieve_context, writer),
            (writer, format_check, {"ok": (ink_architect, ux_auditor), "fix": writer}),
            (ink_architect, reviews),
            (ux_auditor, reviews),
            (reviews, narrative_lead, gate, {"revise": writer, "publish": publish}),
        ],
    )


MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

root_agent = build_workflow(
    Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(attempts=3),
    )
)

app = App(
    root_agent=root_agent,
    name="app",
)
