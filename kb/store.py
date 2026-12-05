from dataclasses import dataclass
from pathlib import Path

import chromadb

from kb.chunker import Chunk
from kb.embedder import Embedder
from kb.vault import Note


class EmbedderMismatch(RuntimeError):
    """Raised when an existing Chroma collection was built with a different embedder."""


@dataclass(frozen=True)
class Hit:
    """Single vector search result from KnowledgeStore."""

    id: str
    note_path: str
    title: str
    heading: str
    text: str
    distance: float
    tags: list[str]


class KnowledgeStore:
    """ChromaDB-backed vector store for Obsidian note chunks."""

    def __init__(
        self,
        chroma_path: Path,
        collection_name: str,
        embedder: Embedder,
    ) -> None:
        self.chroma_path = Path(chroma_path)
        self.collection_name = collection_name
        self.embedder = embedder

        self.chroma_path.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(self.chroma_path))
        self._collection = self._get_or_create_collection()

    def _get_or_create_collection(self):
        collection = self._client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=None,
            configuration={"hnsw": {"space": "cosine"}},
            metadata={"embedder": self.embedder.name},
        )
        stored_embedder = (collection.metadata or {}).get("embedder")
        if stored_embedder and stored_embedder != self.embedder.name:
            raise EmbedderMismatch(
                f"Collection '{self.collection_name}' uses embedder '{stored_embedder}', "
                f"but current embedder is '{self.embedder.name}'. Run with --rebuild."
            )
        return collection

    def reset(self) -> None:
        """Delete and recreate the collection."""
        try:
            self._client.delete_collection(name=self.collection_name)
        except Exception:
            pass
        self._collection = self._get_or_create_collection()

    def count(self) -> int:
        """Return total number of chunks in the collection."""
        return self._collection.count()

    def list_indexed_hashes(self) -> dict[str, str]:
        """Return mapping {note_path: content_hash} for all indexed notes."""
        total = self.count()
        if total == 0:
            return {}
        data = self._collection.get(include=["metadatas"])
        hashes: dict[str, str] = {}
        for meta in data.get("metadatas") or []:
            if not meta:
                continue
            note_path = meta.get("note_path")
            content_hash = meta.get("content_hash")
            if note_path and content_hash:
                hashes[note_path] = content_hash
        return hashes

    def delete_note(self, note_path: str) -> None:
        """Delete all chunks belonging to note_path."""
        self._collection.delete(where={"note_path": note_path})

    def replace_note(self, note: Note, chunks: list[Chunk]) -> None:
        """Replace all chunks for a note with newly embedded chunks."""
        self.delete_note(note.path)
        if not chunks:
            return

        embeddings = self.embedder.embed_documents([c.embed_text for c in chunks])
        ids = [c.id for c in chunks]
        documents = [c.text for c in chunks]
        metadatas = []
        for c in chunks:
            meta: dict = {
                "note_path": c.note_path,
                "title": c.title,
                "heading": c.heading,
                "content_hash": note.content_hash,
            }
            clean_tags = [t.strip().lower() for t in c.tags if t.strip()]
            if clean_tags:
                meta["tags"] = clean_tags
            metadatas.append(meta)

        self._collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

    def search(
        self,
        query: str,
        top_k: int = 4,
        tag: str | None = None,
    ) -> list[Hit]:
        """Search the collection by cosine distance, optionally filtered by tag."""
        total = self.count()
        if total == 0:
            return []

        query_vec = self.embedder.embed_query(query)
        where_clause = {"tags": {"$contains": tag.strip().lower()}} if tag and tag.strip() else None

        n_results = min(top_k, total)
        res = self._collection.query(
            query_embeddings=[query_vec],
            n_results=n_results,
            where=where_clause,
            include=["documents", "metadatas", "distances"],
        )

        ids_list = (res.get("ids") or [[]])[0]
        docs_list = (res.get("documents") or [[]])[0]
        metas_list = (res.get("metadatas") or [[]])[0]
        dists_list = (res.get("distances") or [[]])[0]

        hits: list[Hit] = []
        for cid, doc, meta, dist in zip(ids_list, docs_list, metas_list, dists_list):
            meta = meta or {}
            raw_tags = meta.get("tags") or []
            if isinstance(raw_tags, list):
                tags = [str(t).strip() for t in raw_tags if str(t).strip()]
            else:
                tags = [t.strip() for t in str(raw_tags).split(",") if t.strip()]
            hits.append(
                Hit(
                    id=cid,
                    note_path=str(meta.get("note_path") or ""),
                    title=str(meta.get("title") or ""),
                    heading=str(meta.get("heading") or ""),
                    text=doc or "",
                    distance=float(dist),
                    tags=tags,
                )
            )
        return hits
