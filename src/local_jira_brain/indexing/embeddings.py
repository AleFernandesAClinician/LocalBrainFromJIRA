from __future__ import annotations

import os
from typing import Iterable

from ..assistant.ollama_client import OllamaClient


class Embedder:
    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2") -> None:
        # Ensure no outbound Hugging Face calls at runtime.
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        os.environ.setdefault("HF_DATASETS_OFFLINE", "1")

        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError(
                "sentence-transformers is required for embedding generation."
            ) from exc

        try:
            self.model = SentenceTransformer(model_name, local_files_only=True)
        except Exception as exc:
            raise RuntimeError(
                "Embedding model is not available in local cache. Run one-time model download during setup."
            ) from exc

    def encode(self, texts: Iterable[str]) -> list[list[float]]:
        vectors = self.model.encode(list(texts), normalize_embeddings=True)
        return vectors.tolist()


class OllamaEmbedder:
    def __init__(self, model_name: str = "nomic-embed-text", base_url: str = "http://localhost:11434") -> None:
        self.model_name = model_name
        self.client = OllamaClient(base_url=base_url)

    def encode(self, texts: Iterable[str]) -> list[list[float]]:
        payload = [text for text in texts]
        if not payload:
            return []
        return self.client.embed(self.model_name, payload)
