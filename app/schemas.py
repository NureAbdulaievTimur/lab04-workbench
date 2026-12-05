"""Pydantic v2 schemas for the narrative-team multi-agent system."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel
from pydantic import Field


class Choice(BaseModel):
    """A player choice in an interactive fiction scene."""

    id: str = Field(
        description="Unique Ink/Unity identifier for the choice (e.g., 'choice_inspect_log')."
    )
    text: str = Field(
        description="Player-facing choice label written in Ukrainian."
    )
    ink_effect: str = Field(
        description=(
            "Ink state mutation or knot/stitch transition triggered by this choice "
            "(e.g., '~ trust += 1; -> bunker_door')."
        )
    )


class SceneDraft(BaseModel):
    """Structured draft of a Narrative Interactive Fiction scene for Unity + Ink."""

    title: str = Field(
        description="Scene title in Ukrainian."
    )
    narrative_role: str = Field(
        description="Role of the scene in the story arc (e.g., inciting incident, climax) in Ukrainian."
    )
    dialogue_blocks: list[str] = Field(
        description="3-5 narrative/dialogue blocks in Ukrainian; each block at most 4 lines."
    )
    choices: list[Choice] = Field(
        description="2-4 branching player choices with Ink effects."
    )
    assumptions: list[str] = Field(
        description="Explicit narrative or technical assumptions made by the writer in Ukrainian."
    )


class TechReview(BaseModel):
    """Technical Ink/Unity architecture review of a scene draft."""

    readiness: int = Field(
        ge=1,
        le=5,
        description="Technical readiness score from 1 (not ready) to 5 (production-ready).",
    )
    missing_cases: list[str] = Field(
        description="Missing Ink variables, edge cases, fallback knots, or Unity integration gaps in Ukrainian."
    )
    test_cases: list[str] = Field(
        description="3-5 concrete Ink/Unity playtest or unit test cases in Ukrainian."
    )


class UxIssue(BaseModel):
    """A single UX or accessibility issue found in a scene draft."""

    category: Literal[
        "ReadingPace",
        "PlayerAgency",
        "WCAG_Contrast",
        "WCAG_Navigation",
        "ScreenReader",
    ] = Field(
        description="UX or WCAG accessibility category."
    )
    description: str = Field(
        description="Description of the UX/accessibility issue in Ukrainian."
    )
    fix: str = Field(
        description="Actionable recommendation to fix the issue in Ukrainian."
    )


class UxReview(BaseModel):
    """UX and accessibility audit of a scene draft."""

    issues: list[UxIssue] = Field(
        description="2-5 UX and accessibility issues identified in the scene."
    )


class Verdict(BaseModel):
    """Editorial gate verdict from the Narrative Lead."""

    decision: Literal["APPROVE", "REVISE"] = Field(
        description="APPROVE if readiness >= 4 and there are no critical blockers; otherwise REVISE."
    )
    comments: list[str] = Field(
        description="Up to 5 concise editorial comments or revision instructions in Ukrainian."
    )
