import re
from dataclasses import dataclass

from kb.vault import Note, strip_wikilinks

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
FENCE_RE = re.compile(r"^\s*```")


@dataclass(frozen=True)
class Chunk:
    """A section-aware text chunk derived from a Note."""

    id: str
    note_path: str
    title: str
    heading: str
    text: str
    embed_text: str
    tags: list[str]


def split_sections(body: str, default_heading: str = "") -> list[tuple[str, str]]:
    """Split Markdown body by headings, ignoring headings inside fenced code blocks."""
    sections: list[tuple[str, str]] = []
    heading_stack: list[tuple[int, str]] = []
    current_lines: list[str] = []
    in_code_block = False

    def _current_heading() -> str:
        if not heading_stack:
            return default_heading
        return " > ".join(h for _, h in heading_stack)

    for line in body.splitlines():
        if FENCE_RE.match(line):
            in_code_block = not in_code_block
            current_lines.append(line)
            continue

        if not in_code_block:
            match = HEADING_RE.match(line)
            if match:
                text = "\n".join(current_lines).strip()
                if text:
                    sections.append((_current_heading(), text))
                level = len(match.group(1))
                title = match.group(2).strip()
                while heading_stack and heading_stack[-1][0] >= level:
                    heading_stack.pop()
                heading_stack.append((level, title))
                current_lines = []
                continue

        current_lines.append(line)

    tail = "\n".join(current_lines).strip()
    if tail:
        sections.append((_current_heading(), tail))

    return sections


def _pack(text: str, max_chars: int = 1200) -> list[str]:
    """Split oversized section text into chunks <= max_chars along paragraph/line boundaries."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned) if p.strip()]
    packed: list[str] = []
    buffer: list[str] = []
    buffer_len = 0

    for para in paragraphs:
        if len(para) > max_chars:
            if buffer:
                packed.append("\n\n".join(buffer))
                buffer = []
                buffer_len = 0
            # Hard-split oversized single paragraph by sentences or max_chars
            start = 0
            while start < len(para):
                end = min(start + max_chars, len(para))
                packed.append(para[start:end].strip())
                start = end
            continue

        added_len = len(para) + (2 if buffer else 0)
        if buffer and buffer_len + added_len > max_chars:
            packed.append("\n\n".join(buffer))
            buffer = [para]
            buffer_len = len(para)
        else:
            buffer.append(para)
            buffer_len += added_len

    if buffer:
        packed.append("\n\n".join(buffer))

    return packed


def chunk_note(note: Note, max_chars: int = 1200) -> list[Chunk]:
    """Convert a Note into one or more indexed Chunks."""
    sections = split_sections(note.body, default_heading=note.title)
    if not sections and note.body.strip():
        sections = [(note.title, note.body.strip())]

    chunks: list[Chunk] = []
    counter = 0
    tags_str = ", ".join(note.tags)

    for heading, sec_text in sections:
        for piece in _pack(sec_text, max_chars=max_chars):
            counter += 1
            clean_piece = strip_wikilinks(piece)
            header_parts = [f"Title: {note.title}"]
            if heading:
                header_parts.append(f"Section: {heading}")
            if tags_str:
                header_parts.append(f"Tags: {tags_str}")
            embed_text = "\n".join(header_parts) + "\n\n" + clean_piece

            chunks.append(
                Chunk(
                    id=f"{note.path}::{counter}",
                    note_path=note.path,
                    title=note.title,
                    heading=heading or note.title,
                    text=piece,
                    embed_text=embed_text,
                    tags=list(note.tags),
                )
            )

    return chunks
