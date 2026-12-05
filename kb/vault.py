import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import frontmatter

WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:#([^\]|]+))?(?:\|([^\]]+))?\]\]")
INLINE_TAG = re.compile(r"(?<!\S)#([A-Za-zА-Яа-яІіЇїЄєҐґ0-9_/-]+)")


@dataclass(frozen=True)
class Note:
    """Parsed Markdown note from the Obsidian vault."""

    path: str
    title: str
    tags: list[str]
    aliases: list[str]
    links: list[str]
    body: str
    content_hash: str
    metadata: dict


def strip_wikilinks(text: str) -> str:
    """Replace [[Target#Heading|Alias]] or [[Target]] with human-readable display text."""

    def _replace(match: re.Match[str]) -> str:
        target, heading, alias = match.group(1), match.group(2), match.group(3)
        if alias:
            return alias.strip()
        if heading:
            return f"{target.strip()} ({heading.strip()})"
        return target.strip()

    return WIKILINK.sub(_replace, text)


def _normalize_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [v.strip() for v in value.split(",") if v.strip()]
    if isinstance(value, (list, tuple, set)):
        return [str(v).strip() for v in value if str(v).strip()]
    return []


def resolve_note_path(vault_root: Path, rel_path: str) -> Path:
    """Resolve a relative note path inside vault_root, rejecting traversal or absolute paths."""
    if not rel_path or not isinstance(rel_path, str):
        raise ValueError("Note path must be a non-empty string.")
    candidate_raw = Path(rel_path)
    if candidate_raw.is_absolute():
        raise ValueError(f"Absolute paths are not allowed: {rel_path}")

    root_resolved = vault_root.resolve()
    resolved = (root_resolved / candidate_raw).resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise ValueError(f"Path traversal detected outside vault: {rel_path}") from exc
    return resolved


def parse_note(file_path: Path, vault_root: Path) -> Note:
    """Parse a Markdown file with YAML frontmatter into a Note dataclass."""
    raw = file_path.read_text(encoding="utf-8")
    post = frontmatter.loads(raw)
    meta = dict(post.metadata or {})
    body = post.content or ""

    rel_path = file_path.resolve().relative_to(vault_root.resolve()).as_posix()

    title = str(meta.get("title") or "").strip()
    if not title:
        for line in body.splitlines():
            stripped = line.strip()
            if stripped.startswith("# "):
                title = stripped[2:].strip()
                break
    if not title:
        title = file_path.stem

    fm_tags = _normalize_list(meta.get("tags"))
    inline_tags = [m.group(1).lower() for m in INLINE_TAG.finditer(body)]
    tags = sorted({t.lstrip("#").lower() for t in fm_tags + inline_tags})

    aliases = _normalize_list(meta.get("aliases"))
    links = sorted({m.group(1).strip() for m in WIKILINK.finditer(body) if m.group(1).strip()})
    content_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()

    return Note(
        path=rel_path,
        title=title,
        tags=tags,
        aliases=aliases,
        links=links,
        body=body,
        content_hash=content_hash,
        metadata=meta,
    )


def iter_notes(vault_root: Path) -> Iterator[Note]:
    """Yield all Markdown notes in vault_root, skipping '.' and '_' prefixed dirs/files."""
    root = vault_root.resolve()
    if not root.exists():
        return

    for file_path in sorted(root.rglob("*.md")):
        rel_parts = file_path.relative_to(root).parts
        if any(part.startswith((".", "_")) for part in rel_parts):
            continue
        yield parse_note(file_path, root)
