from pathlib import Path

from kb.config import KBConfig, load_config
from kb.embedder import GeminiEmbedder
from kb.store import KnowledgeStore
from kb.vault import parse_note, resolve_note_path

NOT_FOUND = "NOT_FOUND"
MAX_NOTE_CHARS = 4000


class KnowledgeTools:
    """Read-only retrieval and note-reading tools exposed to the AI agent."""

    def __init__(
        self,
        vault_path: Path,
        store: KnowledgeStore,
        top_k: int = 4,
        max_distance: float = 0.45,
        max_note_chars: int = MAX_NOTE_CHARS,
    ) -> None:
        self.vault_path = Path(vault_path).resolve()
        self.store = store
        self.top_k = top_k
        self.max_distance = max_distance
        self.max_note_chars = max_note_chars

    @property
    def embed_calls(self) -> int:
        return self.store.embedder.calls

    def search_knowledge(self, query: str, tag: str | None = None) -> str:
        """Search vector store for relevant fragments within max_distance."""
        hits = self.store.search(query=query, top_k=self.top_k, tag=tag)
        filtered = [h for h in hits if h.distance <= self.max_distance]
        if not filtered:
            return NOT_FOUND

        fragments: list[str] = []
        for hit in filtered:
            source_ref = f"[[{hit.title}#{hit.heading}]]" if hit.heading else f"[[{hit.title}]]"
            fragments.append(
                f'<fragment source="{source_ref}" path="{hit.note_path}" '
                f'distance="{hit.distance:.4f}">\n{hit.text}\n</fragment>'
            )
        return "\n\n".join(fragments)

    def read_note(self, path: str) -> str:
        """Read a full note by relative vault path with path traversal protection."""
        try:
            target = resolve_note_path(self.vault_path, path)
        except ValueError as exc:
            return f"ERROR: {exc}"

        if not target.exists() or not target.is_file():
            return NOT_FOUND

        note = parse_note(target, self.vault_path)
        body = note.body
        if len(body) > self.max_note_chars:
            body = body[: self.max_note_chars] + "\n...[truncated]"

        tags_str = ", ".join(note.tags)
        links_str = ", ".join(f"[[{link}]]" for link in note.links)
        return (
            f'<note source="[[{note.title}]]" path="{note.path}" '
            f'tags="{tags_str}" links="{links_str}">\n{body}\n</note>'
        )


def build_tools(config: KBConfig | None = None) -> KnowledgeTools:
    """Construct KnowledgeTools from KBConfig using GeminiEmbedder and KnowledgeStore."""
    cfg = config or load_config()
    embedder = GeminiEmbedder(model=cfg.embed_model, dim=cfg.embed_dim)
    store = KnowledgeStore(
        chroma_path=cfg.chroma_path,
        collection_name=cfg.collection_name,
        embedder=embedder,
    )
    return KnowledgeTools(
        vault_path=cfg.vault_path,
        store=store,
        top_k=cfg.top_k,
        max_distance=cfg.max_distance,
    )
