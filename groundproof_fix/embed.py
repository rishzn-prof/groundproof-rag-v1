"""Embedding stage. Refuses to run on anything that has not passed validation."""
import hashlib
import json
import math
import re
import urllib.request
import urllib.error


class ValidationError(RuntimeError):
    pass


class HashingEmbedder:
    """Deterministic, dependency-free embedder for tests and dry runs only."""
    def __init__(self, dim=256):
        self.dim = dim

    def embed(self, texts):
        out = []
        for t in texts:
            v = [0.0] * self.dim
            for tok in re.findall(r"\w+", t.lower()):
                h = int(hashlib.sha256(tok.encode()).hexdigest(), 16)
                v[h % self.dim] += 1.0 if (h >> 8) & 1 else -1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / n for x in v])
        return out


class SentenceTransformerEmbedder:
    def __init__(self, model):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as e:
            raise SystemExit(
                "pip install sentence-transformers (or use --embed hashing)"
            ) from e
        self.model = SentenceTransformer(model)

    def embed(self, texts):
        return self.model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False
        ).tolist()


class OllamaEmbedder:
    """Generate embeddings using a locally running Ollama model."""

    def __init__(self, model, host="http://localhost:11434"):
        self.model = model
        self.host = host.rstrip("/")

    def _post(self, endpoint, payload):
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.host + endpoint,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(request, timeout=180) as response:
            return json.loads(response.read().decode("utf-8"))

    def embed(self, texts):
        if not texts:
            return []

        # Newer Ollama API supports embedding a batch of input texts.
        try:
            result = self._post(
                "/api/embed",
                {"model": self.model, "input": texts}
            )
            vectors = result.get("embeddings")
            if vectors is not None:
                return vectors
        except (urllib.error.HTTPError, urllib.error.URLError,
                TimeoutError, KeyError, ValueError):
            pass

        # Compatibility fallback for older Ollama versions.
        vectors = []
        for text in texts:
            result = self._post(
                "/api/embeddings",
                {"model": self.model, "prompt": text}
            )
            vector = result.get("embedding")
            if vector is None:
                raise ValidationError(
                    "Ollama response did not contain an embedding."
                )
            vectors.append(vector)

        return vectors


def get_embedder(spec):
    if spec == "hashing":
        return HashingEmbedder()

    if spec.startswith("st:"):
        return SentenceTransformerEmbedder(spec[3:])

    if spec.startswith("ollama:"):
        return OllamaEmbedder(spec[len("ollama:"):])

    raise SystemExit(
        f"unknown embedder {spec!r}; use 'hashing', "
        "'st:<model-name>' or 'ollama:<model-name>'"
    )


def embed_validated(chunks, embedder, batch=64):
    bad = [c.id for c in chunks if c.tier not in ("ok", "warn")]
    if bad:
        raise ValidationError(
            f"{len(bad)} chunk(s) are unvalidated or rejected "
            f"(e.g. {bad[:3]})"
        )

    vectors = []
    for i in range(0, len(chunks), batch):
        batch_texts = [
            c.embed_text() for c in chunks[i:i + batch]
        ]
        batch_vectors = embedder.embed(batch_texts)

        if len(batch_vectors) != len(batch_texts):
            raise ValidationError(
                f"Embedding count mismatch: expected {len(batch_texts)}, "
                f"received {len(batch_vectors)}"
            )

        vectors.extend(batch_vectors)

    if len(vectors) != len(chunks):
        raise ValidationError(
            f"Invalid embeddings: expected {len(chunks)}, "
            f"received {len(vectors)}"
        )

    dimensions = set()

    for index, vector in enumerate(vectors):
        if not isinstance(vector, (list, tuple)) or not vector:
            raise ValidationError(
                f"Invalid or empty embedding at index {index}"
            )

        dimensions.add(len(vector))

        if not all(
            isinstance(value, (int, float)) and math.isfinite(value)
            for value in vector
        ):
            raise ValidationError(
                f"Non-numeric or non-finite embedding at index {index}"
            )

    if len(dimensions) != 1:
        raise ValidationError(
            f"Inconsistent embedding dimensions: {sorted(dimensions)}"
        )

    return vectors
