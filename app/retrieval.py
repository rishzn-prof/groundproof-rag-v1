
"""Hybrid retrieval over Qdrant with exact-ID lookup, deduplication and reranking."""

from __future__ import annotations

import re
from typing import Any

from qdrant_client import QdrantClient, models

from app import sparse
from app.config import (
    COLLECTION_NAME,
    DENSE_VECTOR,
    MIN_KEYWORD_OVERLAP,
    QDRANT_URL,
    RELEVANCE_THRESHOLD,
    SPARSE_VECTOR,
    TOP_K,
)
from app.embeddings import cosine, embed_query
from app.text_utils import extract_identifiers, slugify, tokenize


_client: QdrantClient | None = None


def get_client() -> QdrantClient:
    global _client

    if _client is None:
        _client = QdrantClient(url=QDRANT_URL, timeout=30)

    return _client


def _filter(
    framework: str | None,
    extra: list[models.Condition] | None = None,
) -> models.Filter | None:
    must: list[models.Condition] = list(extra or [])

    if framework:
        must.append(
            models.FieldCondition(
                key="framework",
                match=models.MatchValue(value=framework),
            )
        )

    return models.Filter(must=must) if must else None


def deep_link(payload: dict[str, Any]) -> str | None:
    """Link directly to an OWASP section when an anchor is available."""

    url = payload.get("url")
    heading = payload.get("section_heading") or ""

    if (
        url
        and payload.get("doc_type") == "owasp_cheatsheet"
        and ">" in heading
    ):
        return f"{url}#{slugify(heading.split('>')[-1].strip())}"

    return url


def _query_tokens(query: str) -> set[str]:
    """Return meaningful query terms, excluding extracted identifiers."""

    return {
        token
        for token in tokenize(query)
        if not token.startswith("id:") and len(token) > 2
    }


def _keyword_overlap(query: str, payload: dict[str, Any]) -> float:
    """Fraction of meaningful query terms found in the candidate."""

    query_tokens = _query_tokens(query)

    if not query_tokens:
        return 0.0

    candidate_text = " ".join(
        str(payload.get(key, ""))
        for key in ("title", "section_heading", "text")
    )

    candidate_tokens = set(tokenize(candidate_text))

    return len(query_tokens & candidate_tokens) / len(query_tokens)


def _heading_overlap(query: str, payload: dict[str, Any]) -> float:
    """Measure query-term coverage in the title and section heading."""

    query_tokens = _query_tokens(query)

    if not query_tokens:
        return 0.0

    heading_text = " ".join(
        str(payload.get(key, ""))
        for key in ("title", "section_heading")
    )

    heading_tokens = set(tokenize(heading_text))

    return len(query_tokens & heading_tokens) / len(query_tokens)


def _normalized_text_key(payload: dict[str, Any]) -> str | None:
    """
    Generate an exact-content fingerprint for retrieval-time deduplication.

    Original Qdrant records and their metadata remain unchanged.
    """

    text = str(payload.get("text") or "")

    if not text.strip():
        return None

    normalized = re.sub(r"\s+", " ", text.lower()).strip()

    return normalized


def _to_chunk(
    payload: dict[str, Any],
    dense: float,
    exact: bool,
    fusion: float = 0.0,
    keyword_overlap: float = 0.0,
    heading_overlap: float = 0.0,
    rerank_score: float = 0.0,
) -> dict[str, Any]:

    return {
        **payload,
        "dense_score": round(dense, 4),
        "exact_match": exact,
        "fusion_score": round(fusion, 6),
        "keyword_overlap": round(keyword_overlap, 4),
        "heading_overlap": round(heading_overlap, 4),
        "rerank_score": round(rerank_score, 6),
        "deep_link": deep_link(payload),
    }


def _rerank_score(
    dense: float,
    fusion: float,
    max_fusion: float,
    keyword_overlap: float,
    heading_overlap: float,
) -> float:
    """
    Combine semantic, hybrid, lexical and section relevance.

    Dense similarity remains the strongest individual signal.
    Direct title/heading matches receive additional weight.
    """

    normalized_fusion = (
        fusion / max_fusion
        if max_fusion > 0
        else 0.0
    )

    return (
        0.55 * dense
        + 0.15 * normalized_fusion
        + 0.10 * keyword_overlap
        + 0.20 * heading_overlap
    )


def _deduplicate_chunks(
    candidates: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Keep the highest-ranked representative of identical text.

    Exact identifier results are handled separately and are not passed
    through this function.
    """

    best_by_text: dict[str, dict[str, Any]] = {}
    unique_without_text: list[dict[str, Any]] = []

    for chunk in candidates:
        key = _normalized_text_key(chunk)

        if key is None:
            unique_without_text.append(chunk)
            continue

        current = best_by_text.get(key)

        if (
            current is None
            or chunk["rerank_score"] > current["rerank_score"]
        ):
            best_by_text[key] = chunk

    return list(best_by_text.values()) + unique_without_text


def retrieve(
    query: str,
    top_k: int | None = None,
    threshold: float | None = None,
    framework: str | None = None,
) -> dict[str, Any]:
    """
    Return:
        {
            "chunks": [...],
            "identifiers": [...],
            "missing_identifiers": [...]
        }

    Exact identifier matches are preserved.

    Other candidates pass the evidence gate:
        dense similarity >= threshold
        OR dense similarity >= 0.20 AND keyword overlap >= max(configured minimum, 0.50).
    """

    k = TOP_K if top_k is None else top_k

    if k <= 0:
        return {
            "chunks": [],
            "identifiers": [],
            "missing_identifiers": [],
        }

    # --------------------------------------------------------------
    # GroundProof production corpus: OWASP Cheat Sheets only
    # --------------------------------------------------------------

    if framework not in (None, "owasp-cheatsheets"):
        raise ValueError(
            "This GroundProof deployment only supports "
            "the owasp-cheatsheets framework."
        )

    # Never allow an unfiltered retrieval request.
    framework = "owasp-cheatsheets"


    min_score = (
        RELEVANCE_THRESHOLD
        if threshold is None
        else threshold
    )

    min_keyword_overlap = MIN_KEYWORD_OVERLAP

    client = get_client()
    identifiers = extract_identifiers(query)

    # ------------------------------------------------------------------
    # 1. Exact identifier lookup
    # ------------------------------------------------------------------

    exact_chunks: list[dict[str, Any]] = []
    matched_ids: set[str] = set()

    if identifiers:
        records, _ = client.scroll(
            COLLECTION_NAME,
            scroll_filter=_filter(
                framework,
                [
                    models.FieldCondition(
                        key="identifiers",
                        match=models.MatchAny(any=identifiers),
                    )
                ],
            ),
            limit=k * 2,
            with_payload=True,
            with_vectors=False,
        )

        for record in records:
            payload = record.payload or {}

            matched_ids.update(
                identifier
                for identifier in payload.get("identifiers", [])
                if identifier in identifiers
            )

            exact_chunks.append(
                _to_chunk(
                    payload,
                    dense=1.0,
                    exact=True,
                )
            )

        exact_chunks.sort(
            key=lambda chunk: (
                identifiers[0] not in chunk.get("identifiers", []),
                chunk.get("chunk_index", 0),
            )
        )

    missing = [
        identifier
        for identifier in identifiers
        if identifier not in matched_ids
    ]

    # An identifier-only question about an unavailable ID must not
    # drift into unrelated documents.
    if identifiers and not exact_chunks:
        return {
            "chunks": [],
            "identifiers": identifiers,
            "missing_identifiers": missing,
        }

    # ------------------------------------------------------------------
    # 2. Hybrid dense + sparse retrieval
    # ------------------------------------------------------------------

    query_vector = embed_query(query)
    flt = _filter(framework)

    # A larger pool gives deduplication and reranking more candidates
    # to choose from instead of allowing duplicates to crowd out results.
    candidate_limit = max(40, k * 10)

    response = client.query_points(
        COLLECTION_NAME,
        prefetch=[
            models.Prefetch(
                query=query_vector,
                using=DENSE_VECTOR,
                limit=candidate_limit,
                filter=flt,
            ),
            models.Prefetch(
                query=sparse.encode_query(query),
                using=SPARSE_VECTOR,
                limit=candidate_limit,
                filter=flt,
            ),
        ],
        query=models.FusionQuery(
            fusion=models.Fusion.RRF
        ),
        limit=candidate_limit,
        with_payload=True,
        with_vectors=[DENSE_VECTOR],
    )

    # ------------------------------------------------------------------
    # 3. Score candidates
    # ------------------------------------------------------------------

    candidates: list[dict[str, Any]] = []

    max_fusion = max(
        (float(point.score or 0.0) for point in response.points),
        default=0.0,
    )

    exact_chunk_ids = {
        chunk.get("chunk_id")
        for chunk in exact_chunks
        if chunk.get("chunk_id")
    }

    for point in response.points:
        payload = point.payload or {}

        chunk_id = payload.get("chunk_id")

        if chunk_id and chunk_id in exact_chunk_ids:
            continue

        vector = (
            (point.vector or {}).get(DENSE_VECTOR)
            if isinstance(point.vector, dict)
            else point.vector
        )

        dense = (
            cosine(query_vector, vector)
            if vector is not None
            else 0.0
        )

        fusion = float(point.score or 0.0)

        keyword_overlap = _keyword_overlap(query, payload)
        heading_overlap = _heading_overlap(query, payload)

        # Evidence gate:
        # 1. Accept candidates meeting the configured semantic threshold.
        # 2. Allow a lexical fallback only when semantic similarity is
        #    at least 0.20 and keyword coverage is sufficiently strong.
        #
        # This prevents generic keyword overlap from admitting unrelated
        # documents with near-zero or negative semantic similarity.

        lexical_fallback = (
            dense >= 0.20
            and keyword_overlap >= max(min_keyword_overlap, 0.50)
        )

        if dense < min_score and not lexical_fallback:
            continue

        score = _rerank_score(
            dense=dense,
            fusion=fusion,
            max_fusion=max_fusion,
            keyword_overlap=keyword_overlap,
            heading_overlap=heading_overlap,
        )

        candidates.append(
            _to_chunk(
                payload,
                dense=dense,
                exact=False,
                fusion=fusion,
                keyword_overlap=keyword_overlap,
                heading_overlap=heading_overlap,
                rerank_score=score,
            )
        )

    # ------------------------------------------------------------------
    # 4. Deduplicate identical content
    # ------------------------------------------------------------------

    candidates = _deduplicate_chunks(candidates)

    # ------------------------------------------------------------------
    # 5. Final relevance ordering
    # ------------------------------------------------------------------

    candidates.sort(
        key=lambda chunk: (
            chunk["rerank_score"],
            chunk["dense_score"],
            chunk["fusion_score"],
        ),
        reverse=True,
    )

    # Exact identifier evidence retains priority.
    final_chunks = exact_chunks[:k]

    remaining_slots = k - len(final_chunks)

    if remaining_slots > 0:
        final_chunks.extend(candidates[:remaining_slots])

    return {
        "chunks": final_chunks,
        "identifiers": identifiers,
        "missing_identifiers": missing,
    }


def corpus_stats() -> dict[str, Any]:
    """Return corpus counts grouped by framework."""

    client = get_client()

    counts: dict[str, int] = {}
    offset = None

    while True:
        records, offset = client.scroll(
            COLLECTION_NAME,
            limit=512,
            offset=offset,
            with_payload=["framework"],
            with_vectors=False,
        )

        for record in records:
            framework_name = (
                (record.payload or {}).get("framework", "unknown")
            )

            counts[framework_name] = (
                counts.get(framework_name, 0) + 1
            )

        if offset is None:
            break

    return {
        "total_chunks": sum(counts.values()),
        "by_framework": dict(sorted(counts.items())),
    }

