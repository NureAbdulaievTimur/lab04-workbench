import hashlib
import math
import os
from typing import Protocol

from google import genai
from google.genai import types


class Embedder(Protocol):
    """Protocol for text embedding providers."""

    name: str
    dim: int
    calls: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0.0:
        return vec
    return [x / norm for x in vec]


class GeminiEmbedder:
    """Google Gemini embedding provider using RETRIEVAL_DOCUMENT and RETRIEVAL_QUERY."""

    def __init__(
        self,
        model: str = "gemini-embedding-001",
        dim: int = 768,
        api_key: str | None = None,
    ) -> None:
        self.model = model
        self.dim = dim
        self.name = f"gemini:{model}:{dim}"
        self.calls = 0
        key = api_key or os.getenv("GEMINI_API_KEY")
        self._client = genai.Client(api_key=key) if key else genai.Client()

    def _embed(self, contents: list[str], task_type: str) -> list[list[float]]:
        if not contents:
            return []
        self.calls += 1
        response = self._client.models.embed_content(
            model=self.model,
            contents=contents,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=self.dim,
            ),
        )
        return [_l2_normalize(list(emb.values)) for emb in response.embeddings]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        # Batch in chunks of 50 to stay well within API limits
        vectors: list[list[float]] = []
        batch_size = 50
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            vectors.extend(self._embed(batch, "RETRIEVAL_DOCUMENT"))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]


class HashEmbedder:
    """Deterministic character-trigram embedder for offline unit tests."""

    def __init__(self, dim: int = 128) -> None:
        self.dim = dim
        self.name = f"hash-trigram:{dim}"
        self.calls = 0

    def _vectorize(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        normalized = f"  {text.lower()}  "
        for i in range(max(0, len(normalized) - 2)):
            trigram = normalized[i : i + 3]
            digest = hashlib.blake2b(trigram.encode("utf-8"), digest_size=4).digest()
            idx = int.from_bytes(digest, "little") % self.dim
            vec[idx] += 1.0
        return _l2_normalize(vec)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        self.calls += 1
        return [self._vectorize(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        self.calls += 1
        return self._vectorize(text)
