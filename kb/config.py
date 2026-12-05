import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class KBConfig:
    """Configuration for the Obsidian knowledge base and Chroma vector store."""

    vault_path: Path
    chroma_path: Path
    collection_name: str
    embed_model: str
    embed_dim: int
    top_k: int
    max_distance: float
    chunk_chars: int = 1200


def load_config(env_path: Path | None = None) -> KBConfig:
    """Load KBConfig from .env and environment variables."""
    target_env = env_path or (Path(__file__).resolve().parent.parent / ".env")
    load_dotenv(target_env, override=False)

    vault_raw = os.getenv("OBSIDIAN_VAULT", "")
    if not vault_raw:
        raise ValueError("OBSIDIAN_VAULT environment variable is not set.")

    return KBConfig(
        vault_path=Path(vault_raw).expanduser().resolve(),
        chroma_path=Path(os.getenv("CHROMA_PATH", "./chroma_data")).expanduser().resolve(),
        collection_name=os.getenv("KB_COLLECTION", "narrative_if_kb"),
        embed_model=os.getenv("EMBED_MODEL", "gemini-embedding-001"),
        embed_dim=int(os.getenv("EMBED_DIM", "768")),
        top_k=int(os.getenv("KB_TOP_K", "4")),
        max_distance=float(os.getenv("KB_MAX_DISTANCE", "0.45")),
        chunk_chars=int(os.getenv("KB_CHUNK_CHARS", "1200")),
    )
