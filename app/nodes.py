"""Deterministic workflow nodes and formatting helpers for narrative-team."""

from __future__ import annotations

from typing import Any

from google.adk.agents.context import Context
from pydantic import BaseModel

MAX_DRAFTS = 3
MAX_REQUEST_CHARS = 2000
MIN_REQUEST_CHARS = 15


def _as_dict(value: Any) -> dict[str, Any]:
    """Converts a Pydantic model or mapping into a plain dict."""
    if isinstance(value, BaseModel):
        return value.model_dump()
    if isinstance(value, dict):
        return value
    return {}


def _extract_request_text(ctx: Context, node_input: Any) -> str:
    """Extracts the user's request text from node_input or session user_content."""
    if isinstance(node_input, str):
        return node_input.strip()
    if hasattr(node_input, "parts") and getattr(node_input, "parts", None):
        parts_text = [
            getattr(part, "text", "") or ""
            for part in node_input.parts
        ]
        joined = "\n".join(t for t in parts_text if t).strip()
        if joined:
            return joined
    if isinstance(node_input, dict) and "text" in node_input:
        return str(node_input["text"]).strip()

    user_content = getattr(ctx, "user_content", None)
    if user_content is not None and getattr(user_content, "parts", None):
        parts_text = [
            getattr(part, "text", "") or ""
            for part in user_content.parts
        ]
        joined = "\n".join(t for t in parts_text if t).strip()
        if joined:
            return joined

    return str(node_input or "").strip()


def intake(ctx: Context, node_input: Any) -> None:
    """Validates request length and initializes workflow state."""
    text = _extract_request_text(ctx, node_input)
    if len(text) < MIN_REQUEST_CHARS or len(text) > MAX_REQUEST_CHARS:
        ctx.state["request"] = text
        ctx.state["stop_reason"] = "rejected"
        ctx.state["rejection_reason"] = (
            f"Запит має містити від {MIN_REQUEST_CHARS} до {MAX_REQUEST_CHARS} "
            f"символів (отримано {len(text)})."
        )
        ctx.route = "reject"
        return

    ctx.state["drafts"] = 0
    ctx.state["feedback"] = ""
    ctx.state["format_issues"] = []
    ctx.state["request"] = text
    ctx.route = "ok"


def format_issues(scene: dict[str, Any]) -> list[str]:
    """Validates structural formatting constraints on a SceneDraft dict."""
    issues: list[str] = []
    data = _as_dict(scene)

    title = str(data.get("title") or "").strip()
    narrative_role = str(data.get("narrative_role") or "").strip()
    if not title:
        issues.append("title must be non-empty")
    if not narrative_role:
        issues.append("narrative_role must be non-empty")

    blocks = data.get("dialogue_blocks") or []
    if not (3 <= len(blocks) <= 5):
        issues.append(f"dialogue_blocks must contain 3-5 blocks (got {len(blocks)})")
    for idx, block in enumerate(blocks, start=1):
        lines = str(block).splitlines()
        if len(lines) > 4:
            issues.append(
                f"dialogue_blocks[{idx}] exceeds 4 lines (got {len(lines)})"
            )

    choices = data.get("choices") or []
    if not (2 <= len(choices) <= 4):
        issues.append(f"choices must contain 2-4 choices (got {len(choices)})")
    for idx, raw_choice in enumerate(choices, start=1):
        choice = _as_dict(raw_choice)
        if not str(choice.get("text") or "").strip():
            issues.append(f"choices[{idx}].text must be non-empty")
        if not str(choice.get("ink_effect") or "").strip():
            issues.append(f"choices[{idx}].ink_effect must be non-empty")

    return issues


def format_check(ctx: Context, node_input: Any) -> None:
    """Increments draft counter and checks SceneDraft formatting before reviews."""
    drafts = int(ctx.state.get("drafts", 0)) + 1
    ctx.state["drafts"] = drafts

    scene = _as_dict(ctx.state.get("scene"))
    issues = format_issues(scene)
    ctx.state["format_issues"] = issues

    if issues and drafts < MAX_DRAFTS:
        ctx.state["feedback"] = "Виправ помилки формату:\n" + "\n".join(
            f"- {issue}" for issue in issues
        )
        ctx.route = "fix"
        return

    ctx.route = "ok"


def gate(ctx: Context, node_input: Any) -> None:
    """Routes to publish on APPROVE or MAX_DRAFTS; otherwise requests revision."""
    verdict = _as_dict(ctx.state.get("verdict"))
    decision = verdict.get("decision")
    drafts = int(ctx.state.get("drafts", 0))

    if decision == "APPROVE":
        ctx.state["stop_reason"] = "approved"
        ctx.route = "publish"
        return

    if drafts >= MAX_DRAFTS:
        ctx.state["stop_reason"] = "max_drafts"
        ctx.route = "publish"
        return

    comments = verdict.get("comments") or []
    ctx.state["feedback"] = (
        "\n".join(f"- {comment}" for comment in comments)
        if comments
        else "Доопрацюйте сцену відповідно до технічного та UX-аудиту."
    )
    ctx.route = "revise"


def render_report(state: dict[str, Any]) -> str:
    """Renders the final Markdown report from workflow state."""
    scene = _as_dict(state.get("scene"))
    tech = _as_dict(state.get("tech_review"))
    ux = _as_dict(state.get("ux_review"))
    verdict = _as_dict(state.get("verdict"))

    lines: list[str] = [
        f"# {scene.get('title') or 'Untitled Scene'}",
        "",
        f"**Narrative Role:** {scene.get('narrative_role') or 'N/A'}",
        "",
        "## Dialogue",
        "",
    ]
    for idx, block in enumerate(scene.get("dialogue_blocks") or [], start=1):
        lines.append(f"### Block {idx}")
        lines.append(str(block))
        lines.append("")

    lines.extend(["## Choices", ""])
    for choice in scene.get("choices") or []:
        c = _as_dict(choice)
        lines.append(
            f"- **{c.get('id', '')}**: {c.get('text', '')} (`{c.get('ink_effect', '')}`)"
        )
    lines.append("")

    assumptions = scene.get("assumptions") or []
    if assumptions:
        lines.extend(["## Assumptions", ""])
        for item in assumptions:
            lines.append(f"- {item}")
        lines.append("")

    lines.extend([
        "## Technical Review",
        "",
        f"**Readiness:** {tech.get('readiness', 'N/A')}/5",
        "",
        "### Missing Cases",
    ])
    for item in tech.get("missing_cases") or []:
        lines.append(f"- {item}")
    lines.extend(["", "### Test Cases"])
    for item in tech.get("test_cases") or []:
        lines.append(f"- {item}")
    lines.append("")

    lines.extend(["## UX & Accessibility Review", ""])
    for issue in ux.get("issues") or []:
        i = _as_dict(issue)
        lines.append(
            f"- **[{i.get('category', '')}]** {i.get('description', '')} — *Fix:* {i.get('fix', '')}"
        )
    lines.append("")

    lines.extend([
        "## Decision",
        "",
        f"- **Verdict:** {verdict.get('decision', 'N/A')}",
        f"- **Stop Reason:** {state.get('stop_reason', 'N/A')}",
        f"- **Drafts:** {state.get('drafts', 0)}",
    ])
    for comment in verdict.get("comments") or []:
        lines.append(f"- {comment}")

    return "\n".join(lines).strip() + "\n"


def publish(ctx: Context, node_input: Any) -> str:
    """Publishes the final Markdown report to state and node output."""
    report = render_report(ctx.state.to_dict())
    ctx.state["report"] = report
    return report


def reject(ctx: Context, node_input: Any) -> str:
    """Returns a rejection message when the request fails intake validation."""
    reason = str(ctx.state.get("rejection_reason") or "Request rejected.")
    report = f"# Request Rejected\n\n{reason}\n"
    ctx.state["report"] = report
    return report
