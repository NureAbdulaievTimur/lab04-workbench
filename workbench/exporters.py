"""Deterministic exporters for Ink scripts and Obsidian vault notes."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Any

import frontmatter

_CYRILLIC_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "h", "ґ": "g", "д": "d", "е": "e",
    "є": "ye", "ж": "zh", "з": "z", "и": "y", "і": "i", "ї": "yi", "й": "y",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch",
    "ш": "sh", "щ": "shch", "ь": "", "ю": "yu", "я": "ya", "ъ": "", "ы": "y",
    "э": "e", "ё": "yo",
}


def slugify(title: str) -> str:
    """Converts a title (including Cyrillic) into a safe filename slug up to 80 chars."""
    text = (title or "").strip().lower()
    text = re.sub(r"[\s_]+", "-", text)
    text = re.sub(r"[^a-z0-9а-яіїєґёъыэ-]+", "", text)
    text = re.sub(r"-{2,}", "-", text).strip("-")
    if len(text) > 80:
        text = text[:80].rstrip("-")
    return text or "narrative-scene"


def _to_ink_knot(title: str) -> str:
    """Produces a valid ASCII Ink knot identifier from a scene title."""
    translit = "".join(_CYRILLIC_MAP.get(ch, ch) for ch in (title or "").lower())
    ident = re.sub(r"[^a-z0-9]+", "_", translit).strip("_")
    if not ident:
        return "scene_start"
    if ident[0].isdigit():
        ident = f"scene_{ident}"
    return ident[:64]


def to_ink(scene: dict[str, Any]) -> str:
    """Deterministically converts a SceneDraft dict into a valid `.ink` scene script."""
    title = str(scene.get("title") or "Untitled Scene").strip()
    narrative_role = str(scene.get("narrative_role") or "N/A").strip()
    blocks = scene.get("dialogue_blocks") or []
    choices = scene.get("choices") or []
    assumptions = scene.get("assumptions") or []

    knot = _to_ink_knot(title)
    lines: list[str] = [
        f"// Title: {title}",
        f"// Role: {narrative_role}",
    ]
    for item in assumptions:
        lines.append(f"// Assumption: {str(item).strip()}")

    lines.extend(["", f"=== {knot} ===", ""])

    for block in blocks:
        block_text = str(block).strip()
        if block_text:
            lines.append(block_text)
            lines.append("")

    if choices:
        for raw_choice in choices:
            choice = raw_choice if isinstance(raw_choice, dict) else {}
            cid = str(choice.get("id") or "choice").strip()
            ctext = str(choice.get("text") or "...").strip()
            effect = str(choice.get("ink_effect") or "").strip()

            lines.append(f"* [{ctext}] // {cid}")
            if effect:
                for part in [p.strip() for p in effect.split(";") if p.strip()]:
                    lines.append(f"    {part}")
                if "->" not in effect:
                    lines.append("    -> END")
            else:
                lines.append("    -> END")
        lines.append("")

    lines.append("-> END")
    return "\n".join(lines).strip() + "\n"


def to_vault_note(
    scene: dict[str, Any],
    report: str,
    run_id: str,
    reviewer: str,
) -> str:
    """Formats an approved scene report as an Obsidian Markdown note with YAML frontmatter."""
    title = str(scene.get("title") or f"Scene {run_id}").strip()
    post = frontmatter.Post(
        content=report.strip(),
        title=title,
        tags=["scene", "generated", "approved"],
        source="narrative-team",
        run_id=run_id,
        approved_by=reviewer.strip(),
        updated=date.today().isoformat(),
    )
    return frontmatter.dumps(post) + "\n"


def save_to_vault(
    vault: Path,
    note_text: str,
    title: str,
    folder: str = "Inbox",
) -> Path:
    """Writes note_text to vault/folder without overwriting or escaping the vault."""
    vault_root = Path(vault).resolve()
    folder_path = Path(folder)
    if folder_path.is_absolute():
        raise ValueError(f"Absolute folder paths are not allowed: {folder}")

    target_dir = (vault_root / folder_path).resolve()
    if not target_dir.is_relative_to(vault_root):
        raise ValueError(f"Path traversal detected outside vault: {folder}")

    target_dir.mkdir(parents=True, exist_ok=True)
    base_slug = slugify(title)
    candidate = (target_dir / f"{base_slug}.md").resolve()
    if not candidate.is_relative_to(vault_root):
        raise ValueError(f"Path traversal detected outside vault: {candidate}")

    counter = 2
    while candidate.exists():
        candidate = (target_dir / f"{base_slug} ({counter}).md").resolve()
        counter += 1

    candidate.write_text(note_text, encoding="utf-8")
    return candidate
