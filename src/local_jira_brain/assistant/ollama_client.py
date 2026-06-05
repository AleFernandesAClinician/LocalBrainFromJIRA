from __future__ import annotations

from urllib.parse import urlparse
from typing import Any

import requests


class OllamaClientError(RuntimeError):
    pass


class OllamaClient:
    def __init__(self, base_url: str = "http://localhost:11434", timeout_seconds: int = 300) -> None:
        self.base_url = self._normalize_local_url(base_url.rstrip("/"))
        self._assert_local_url(self.base_url)
        self.timeout_seconds = timeout_seconds
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers.update({"Content-Type": "application/json"})

    def embed(self, model: str, texts: list[str]) -> list[list[float]]:
        payload = {"model": model, "input": texts}
        try:
            data = self._post("/api/embed", payload)
            embeddings = self._extract_embeddings(data)
            if embeddings:
                return embeddings
        except OllamaClientError as exc:
            # Older Ollama builds may only support /api/embeddings.
            if "404" not in str(exc):
                raise

        legacy_embeddings: list[list[float]] = []
        for text in texts:
            legacy_data = self._post("/api/embeddings", {"model": model, "prompt": text})
            vector = legacy_data.get("embedding")
            if isinstance(vector, list) and vector:
                legacy_embeddings.append(vector)

        if not legacy_embeddings:
            raise OllamaClientError("Ollama returned no embeddings.")
        return legacy_embeddings

    def chat(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 220,
    ) -> str:
        payload = {
            "model": model,
            "stream": False,
            "messages": messages,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }
        data = self._post("/api/chat", payload)
        message = data.get("message") or {}
        content = message.get("content")
        if not isinstance(content, str):
            raise OllamaClientError("Ollama chat response did not contain text content.")
        return content.strip()

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        try:
            response = self.session.post(url, json=payload, timeout=self.timeout_seconds)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise OllamaClientError(f"Request to Ollama failed: {exc}") from exc

        try:
            return response.json()
        except ValueError as exc:
            raise OllamaClientError("Ollama returned a non-JSON response.") from exc

    @staticmethod
    def _extract_embeddings(data: dict[str, Any]) -> list[list[float]]:
        embeddings = data.get("embeddings")
        if isinstance(embeddings, list) and embeddings:
            if isinstance(embeddings[0], list):
                return embeddings

        embedding = data.get("embedding")
        if isinstance(embedding, list) and embedding:
            return [embedding]

        return []

    @staticmethod
    def _assert_local_url(base_url: str) -> None:
        parsed = urlparse(base_url)
        hostname = (parsed.hostname or "").lower()
        if hostname not in {"localhost", "127.0.0.1", "::1", "0.0.0.0"}:
            raise OllamaClientError(
                "Only local Ollama URLs are allowed. Use localhost/127.0.0.1/::1/0.0.0.0."
            )

    @staticmethod
    def _normalize_local_url(base_url: str) -> str:
        # Prefer IPv4 loopback to avoid localhost resolving to ::1 on hosts where Ollama listens on IPv4 only.
        return base_url.replace("://localhost", "://127.0.0.1", 1)
