import argparse

from kb.config import load_config
from kb.embedder import GeminiEmbedder
from kb.store import KnowledgeStore


def main() -> None:
    parser = argparse.ArgumentParser(description="Debug semantic search over ChromaDB")
    parser.add_argument("query", type=str, help="Search query")
    parser.add_argument("--tag", type=str, default=None, help="Optional tag filter")
    parser.add_argument("-k", "--top-k", type=int, default=6, help="Number of results (default: 6)")
    args = parser.parse_args()

    cfg = load_config()
    embedder = GeminiEmbedder(model=cfg.embed_model, dim=cfg.embed_dim)
    store = KnowledgeStore(
        chroma_path=cfg.chroma_path,
        collection_name=cfg.collection_name,
        embedder=embedder,
    )

    hits = store.search(query=args.query, top_k=args.top_k, tag=args.tag)
    if not hits:
        print("No hits found.")
        return

    for idx, hit in enumerate(hits, start=1):
        status = "OK" if hit.distance <= cfg.max_distance else "OVER_THRESHOLD"
        preview = hit.text.replace("\n", " ")[:140]
        print(
            f"[{idx}] dist={hit.distance:.4f} ({status}) | "
            f"[[{hit.title}#{hit.heading}]] | path={hit.note_path}"
        )
        print(f"    {preview}...")


if __name__ == "__main__":
    main()
