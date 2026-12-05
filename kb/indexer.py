import argparse
from dataclasses import dataclass
from pathlib import Path

from kb.chunker import chunk_note
from kb.config import load_config
from kb.embedder import GeminiEmbedder
from kb.store import KnowledgeStore
from kb.vault import iter_notes


@dataclass(frozen=True)
class IndexReport:
    """Summary of an incremental or full vault indexing run."""

    added: int
    updated: int
    unchanged: int
    deleted: int
    total_chunks: int
    embed_calls: int


def index_vault(
    vault_path: Path,
    store: KnowledgeStore,
    chunk_chars: int = 1200,
    rebuild: bool = False,
) -> IndexReport:
    """Incrementally index all Markdown notes in vault_path into store."""
    if rebuild:
        store.reset()

    existing_hashes = store.list_indexed_hashes()
    seen_paths: set[str] = set()
    calls_before = store.embedder.calls

    added = 0
    updated = 0
    unchanged = 0
    deleted = 0

    for note in iter_notes(vault_path):
        seen_paths.add(note.path)
        prev_hash = existing_hashes.get(note.path)
        if prev_hash is None:
            chunks = chunk_note(note, max_chars=chunk_chars)
            store.replace_note(note, chunks)
            added += 1
        elif prev_hash != note.content_hash:
            chunks = chunk_note(note, max_chars=chunk_chars)
            store.replace_note(note, chunks)
            updated += 1
        else:
            unchanged += 1

    for old_path in set(existing_hashes.keys()) - seen_paths:
        store.delete_note(old_path)
        deleted += 1

    return IndexReport(
        added=added,
        updated=updated,
        unchanged=unchanged,
        deleted=deleted,
        total_chunks=store.count(),
        embed_calls=store.embedder.calls - calls_before,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Index Obsidian vault into ChromaDB")
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Drop existing collection and rebuild from scratch",
    )
    args = parser.parse_args()

    cfg = load_config()
    embedder = GeminiEmbedder(model=cfg.embed_model, dim=cfg.embed_dim)
    store = KnowledgeStore(
        chroma_path=cfg.chroma_path,
        collection_name=cfg.collection_name,
        embedder=embedder,
    )
    report = index_vault(
        vault_path=cfg.vault_path,
        store=store,
        chunk_chars=cfg.chunk_chars,
        rebuild=args.rebuild,
    )
    print(
        f"Index complete: added={report.added}, updated={report.updated}, "
        f"unchanged={report.unchanged}, deleted={report.deleted}, "
        f"total_chunks={report.total_chunks}, embed_calls={report.embed_calls}"
    )


if __name__ == "__main__":
    main()
