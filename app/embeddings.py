"""Ollama embedding client with dimension, finiteness and retry validation."""
from __future__ import annotations

import math
import time

import requests

from app.config import EMBEDDING_MODEL, OLLAMA_HOST, VECTOR_SIZE

TIMEOUT = (10, 180)
RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}


def query_prompt(text: str) -> str:
    return f"task: search result | query: {text}" if "embeddinggemma" in EMBEDDING_MODEL.lower() else text


def document_prompt(title: str, section: str, text: str) -> str:
    if "embeddinggemma" in EMBEDDING_MODEL.lower():
        return f"title: {title} — {section} | text: {text}"
    return f"{title} — {section}\\n\\n{text}"


def _validate(vector: object) -> list[float]:
    if not isinstance(vector, list) or len(vector) != VECTOR_SIZE:
        actual = len(vector) if isinstance(vector, list) else "invalid"
        raise ValueError(f"Expected a {VECTOR_SIZE}-dimensional embedding for {EMBEDDING_MODEL}; received {actual}.")
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in vector):
        raise ValueError("Embedding contains non-finite or non-numeric values.")
    return [float(v) for v in vector]


def _post(url: str, payload: dict) -> requests.Response:
    last_error: Exception | None = None
    for attempt in range(4):
        try:
            response = requests.post(url, json=payload, timeout=TIMEOUT)
            if response.status_code not in RETRYABLE_STATUS:
                return response
            last_error = requests.HTTPError(f"Retryable Ollama response: {response.status_code}", response=response)
        except requests.RequestException as exc:
            last_error = exc
        if attempt < 3:
            time.sleep(min(2 ** attempt, 8))
    if last_error:
        raise last_error
    raise RuntimeError("Embedding request failed without an error detail.")


def embed_batch(prompts: list[str]) -> list[list[float]]:
    """Embed a batch with the modern endpoint and a legacy compatibility fallback."""
    if not prompts:
        return []

    response = _post(
        f"{OLLAMA_HOST}/api/embed",
        {"model": EMBEDDING_MODEL, "input": prompts},
    )
    if response.status_code == 404:
        vectors = []
        for prompt in prompts:
            legacy = _post(
                f"{OLLAMA_HOST}/api/embeddings",
                {"model": EMBEDDING_MODEL, "prompt": prompt},
            )
            legacy.raise_for_status()
            vectors.append(_validate(legacy.json().get("embedding")))
        return vectors

    response.raise_for_status()
    raw_vectors = response.json().get("embeddings")
    if not isinstance(raw_vectors, list) or len(raw_vectors) != len(prompts):
        raise ValueError(
            f"Ollama returned {len(raw_vectors) if isinstance(raw_vectors, list) else 'invalid'} "
            f"vectors for {len(prompts)} input texts."
        )
    return [_validate(vector) for vector in raw_vectors]


def embed_query(text: str) -> list[float]:
    vectors = embed_batch([query_prompt(text)])
    if len(vectors) != 1:
        raise ValueError("Ollama did not return exactly one query embedding.")
    return vectors[0]


def cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        raise ValueError(f"Cannot compare vectors with dimensions {len(a)} and {len(b)}.")
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0
