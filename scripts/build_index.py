"""Build/synchronize the dedicated GroundProof hybrid Qdrant collection.

Safe by default: creates the configured collection when absent, validates an
existing collection before writing, never deletes an existing collection, and
verifies the complete expected point-ID set after upsert.

Examples:
    python scripts/validate_dataset.py
    python scripts/build_index.py
    python scripts/build_index.py --prune-stale
    python scripts/build_index.py --recreate --confirm-recreate
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qdrant_client import QdrantClient, models  # noqa: E402

from app import sparse  # noqa: E402
from app.config import (  # noqa: E402
    CHUNKS_FILE, COLLECTION_NAME, DENSE_VECTOR, EMBEDDING_MODEL, PROCESSED_DIR,
    QDRANT_URL, SPARSE_VECTOR, VECTOR_SIZE, INDEXED_FRAMEWORK,
)
from app.embeddings import document_prompt, embed_batch  # noqa: E402
from scripts.dataset_schema import canonicalize_chunk, rejection_reason  # noqa: E402

CACHE_FILE = PROCESSED_DIR / "embedding_cache.jsonl"
BATCH_SIZE = max(1, int(os.getenv("EMBED_BATCH_SIZE", "12")))
EMBED_WORKERS = max(1, int(os.getenv("EMBED_WORKERS", "1")))
UPLOAD_BATCH_SIZE = max(1, int(os.getenv("QDRANT_UPLOAD_BATCH_SIZE", "64")))
POINT_NAMESPACE = uuid.UUID("a0c85f8e-57e0-4b74-93d5-9a1e16a92b31")


def load_chunks() -> list[dict[str, Any]]:
    if not CHUNKS_FILE.exists():
        raise SystemExit(f"Missing {CHUNKS_FILE}. Run scripts/ingest.py and scripts/chunking.py first.")

    chunks: list[dict[str, Any]] = []
    seen: set[str] = set()
    errors: list[str] = []
    rejected: list[dict[str, Any]] = []
    with CHUNKS_FILE.open("r", encoding="utf-8-sig") as fh:
        for line_no, line in enumerate(fh, start=1):
            if not line.strip():
                continue
            try:
                row = canonicalize_chunk(json.loads(line), line_number=line_no)
                cid = row["chunk_id"]
                if cid in seen:
                    errors.append(f"line {line_no}: duplicate chunk_id {cid}")
                else:
                    seen.add(cid)
                    if row["framework"] != INDEXED_FRAMEWORK:
                        errors.append(
                            f"line {line_no}: framework {row['framework']!r} is not allowed; "
                            f"expected {INDEXED_FRAMEWORK!r}. Select the OWASP-only corpus file."
                        )
                        continue
                    reason = rejection_reason(row)
                    if reason:
                        rejected.append({**row, "_rejection_reason": reason})
                    else:
                        chunks.append(row)
            except (json.JSONDecodeError, ValueError) as exc:
                errors.append(str(exc))

    if errors:
        raise SystemExit(
            f"Dataset validation failed with {len(errors)} issue(s). "
            f"First issues: {'; '.join(errors[:10])}"
        )
    quarantine_path = PROCESSED_DIR / "index_quarantine.jsonl"
    with quarantine_path.open("w", encoding="utf-8") as fh:
        for row in rejected:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Indexable chunks: {len(chunks)}; quarantined non-content chunks: {len(rejected)}")
    if not chunks:
        raise SystemExit("The processed dataset contains no indexable chunks.")
    return chunks


def _key(prompt: str) -> str:
    return hashlib.sha256(f"{EMBEDDING_MODEL}|{VECTOR_SIZE}|{prompt}".encode("utf-8")).hexdigest()


def load_cache() -> dict[str, list[float]]:
    cache: dict[str, list[float]] = {}
    if not CACHE_FILE.exists():
        return cache
    with CACHE_FILE.open("r", encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                vector = row.get("v")
                if (isinstance(row.get("k"), str) and isinstance(vector, list)
                        and len(vector) == VECTOR_SIZE
                        and all(isinstance(x, (int, float)) and __import__("math").isfinite(x) for x in vector)):
                    cache[row["k"]] = [float(x) for x in vector]
            except (json.JSONDecodeError, TypeError, AttributeError):
                print(f"Warning: ignoring malformed embedding-cache line {line_no}.")
    return cache


def _point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(POINT_NAMESPACE, chunk_id))


def ensure_collection(client: QdrantClient, recreate: bool, confirm_recreate: bool, create_indexes: bool = True) -> None:
    exists = client.collection_exists(COLLECTION_NAME)
    if recreate:
        if not confirm_recreate:
            raise SystemExit(
                "--recreate is destructive. Repeat with --recreate --confirm-recreate "
                "only after backing up the collection."
            )
        if exists:
            client.delete_collection(COLLECTION_NAME)
            exists = False

    if not exists:
        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config={
                DENSE_VECTOR: models.VectorParams(size=VECTOR_SIZE, distance=models.Distance.COSINE)
            },
            sparse_vectors_config={
                SPARSE_VECTOR: models.SparseVectorParams(modifier=models.Modifier.IDF)
            },
        )
        print(f"Created Qdrant collection: {COLLECTION_NAME}")
    else:
        info = client.get_collection(COLLECTION_NAME)
        vectors = info.config.params.vectors
        if not isinstance(vectors, dict) or DENSE_VECTOR not in vectors:
            raise SystemExit(
                f"Collection {COLLECTION_NAME!r} has an incompatible unnamed or differently named "
                "vector schema. It was not modified. Back it up and use a new collection name."
            )
        dense = vectors[DENSE_VECTOR]
        if dense.size != VECTOR_SIZE or dense.distance != models.Distance.COSINE:
            raise SystemExit(
                f"Collection {COLLECTION_NAME!r} dense vector config is "
                f"{dense.size}/{dense.distance}; expected {VECTOR_SIZE}/Cosine. "
                "No destructive migration was attempted."
            )
        sparse_config = info.config.params.sparse_vectors or {}
        if SPARSE_VECTOR not in sparse_config:
            raise SystemExit(
                f"Collection {COLLECTION_NAME!r} has no {SPARSE_VECTOR!r} sparse vector. "
                "Use a new collection name for a safe hybrid rebuild."
            )

    info = client.get_collection(COLLECTION_NAME)
    existing_indexes = set((info.payload_schema or {}).keys())
    required_indexes = ("identifiers", "framework", "doc_type", "chunk_id")
    missing_indexes = [field for field in required_indexes if field not in existing_indexes]
    if missing_indexes and not create_indexes:
        raise SystemExit(
            f"Collection {COLLECTION_NAME!r} is missing payload indexes: {missing_indexes}. "
            "Run scripts/build_index.py to create them."
        )
    if create_indexes:
        for field in missing_indexes:
            client.create_payload_index(
                collection_name=COLLECTION_NAME,
                field_name=field,
                field_schema=models.PayloadSchemaType.KEYWORD,
                wait=True,
            )


def verify_model_dimension() -> None:
    probe = embed_batch(["GroundProof embedding dimension verification"])
    if len(probe) != 1 or len(probe[0]) != VECTOR_SIZE:
        actual = len(probe[0]) if probe and probe[0] else "invalid"
        raise SystemExit(
            f"Embedding model {EMBEDDING_MODEL!r} returned dimension {actual}; "
            f"configured VECTOR_SIZE is {VECTOR_SIZE}. Update configuration only after verification."
        )
    print(f"Embedding model verified: {EMBEDDING_MODEL} → {VECTOR_SIZE} dimensions")


def verify_point_ids(client: QdrantClient, expected: set[str]) -> tuple[set[str], set[str]]:
    actual: set[str] = set()
    offset = None
    while True:
        records, offset = client.scroll(
            collection_name=COLLECTION_NAME,
            limit=512,
            offset=offset,
            with_payload=False,
            with_vectors=False,
        )
        actual.update(str(record.id) for record in records)
        if offset is None:
            break
    return expected - actual, actual - expected


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recreate", action="store_true", help="delete and recreate the configured collection")
    parser.add_argument("--confirm-recreate", action="store_true", help="required confirmation for --recreate")
    parser.add_argument("--prune-stale", action="store_true", help="delete points not represented in the current dataset after successful ID verification")
    parser.add_argument("--verify-only", action="store_true", help="verify the configured collection without embedding or uploading")
    args = parser.parse_args()

    chunks = load_chunks()
    if args.verify_only:
        client = QdrantClient(url=QDRANT_URL, timeout=120)
        if not client.collection_exists(COLLECTION_NAME):
            print(f"VERIFY FAILED: collection {COLLECTION_NAME!r} does not exist.")
            return 2
        ensure_collection(client, recreate=False, confirm_recreate=False, create_indexes=False)
        expected_ids = {_point_id(chunk["chunk_id"]) for chunk in chunks}
        missing, stale = verify_point_ids(client, expected_ids)
        count = client.count(collection_name=COLLECTION_NAME, exact=True).count
        if not missing and not stale and count == len(expected_ids):
            print(f"PASS: {COLLECTION_NAME} contains exactly {count} OWASP points.")
            return 0
        print(
            f"VERIFY FAILED: expected={len(expected_ids)}, actual={count}, "
            f"missing={len(missing)}, stale={len(stale)}."
        )
        return 2
    prompts = [document_prompt(c["title"], c["section_heading"], c["text"]) for c in chunks]
    cache = load_cache()
    todo = [i for i, prompt in enumerate(prompts)
            if _key(prompt) not in cache or len(cache[_key(prompt)]) != VECTOR_SIZE]

    print(f"Dataset: {len(chunks)} valid unique chunks")
    print(f"Embedding cache: {len(chunks) - len(todo)} reusable; {len(todo)} to generate")
    print(f"Target: {COLLECTION_NAME} at {QDRANT_URL}")
    print(f"Batch size: {BATCH_SIZE}; embedding workers: {EMBED_WORKERS}")

    verify_model_dimension()

    batches = [todo[i:i + BATCH_SIZE] for i in range(0, len(todo), BATCH_SIZE)]

    def work(indices: list[int]) -> list[tuple[str, list[float]]]:
        vectors = embed_batch([prompts[i] for i in indices])
        if len(vectors) != len(indices):
            raise RuntimeError(f"Embedding count mismatch: expected {len(indices)}, got {len(vectors)}")
        return [(_key(prompts[i]), vector) for i, vector in zip(indices, vectors)]

    if batches:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with CACHE_FILE.open("a", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=EMBED_WORKERS) as pool:
            for batch_no, result in enumerate(pool.map(work, batches), start=1):
                for key, vector in result:
                    if len(vector) != VECTOR_SIZE:
                        raise RuntimeError(f"Cache vector has dimension {len(vector)}, expected {VECTOR_SIZE}")
                    cache[key] = vector
                    fh.write(json.dumps({"k": key, "v": vector}, separators=(",", ":")) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
                print(f"Embedded batch {batch_no}/{len(batches)} ({len(cache)} cached total)")
    if any(_key(prompt) not in cache for prompt in prompts):
        raise RuntimeError("Embedding cache is incomplete after embedding stage.")

    client = QdrantClient(url=QDRANT_URL, timeout=120)
    ensure_collection(client, args.recreate, args.confirm_recreate)

    expected_ids = {_point_id(chunk["chunk_id"]) for chunk in chunks}
    for start in range(0, len(chunks), UPLOAD_BATCH_SIZE):
        points = []
        for chunk, prompt in zip(chunks[start:start + UPLOAD_BATCH_SIZE],
                                 prompts[start:start + UPLOAD_BATCH_SIZE]):
            sparse_text = f"{chunk['title']} {chunk['section_heading']} {chunk['text']}"
            points.append(models.PointStruct(
                id=_point_id(chunk["chunk_id"]),
                vector={
                    DENSE_VECTOR: cache[_key(prompt)],
                    SPARSE_VECTOR: sparse.encode_document(sparse_text),
                },
                payload=chunk,
            ))
        client.upsert(collection_name=COLLECTION_NAME, points=points, wait=True)
        print(f"Uploaded {min(start + len(points), len(chunks))}/{len(chunks)} points")

    missing, stale = verify_point_ids(client, expected_ids)
    if missing:
        raise RuntimeError(
            f"Qdrant verification failed: {len(missing)} expected point IDs are missing. "
            f"Examples: {sorted(missing)[:5]}"
        )

    if stale and args.prune_stale:
        print(f"Removing {len(stale)} stale points after expected IDs were verified.")
        client.delete(
            collection_name=COLLECTION_NAME,
            points_selector=models.PointIdsList(points=list(stale)),
            wait=True,
        )
        missing, stale = verify_point_ids(client, expected_ids)
        if missing or stale:
            raise RuntimeError("Post-prune Qdrant point-ID verification failed.")

    count = client.count(collection_name=COLLECTION_NAME, exact=True).count
    expected_count = len(expected_ids)
    print("\nINDEX VERIFICATION")
    print(f"Collection: {COLLECTION_NAME}")
    print(f"Expected dataset chunks: {len(chunks)}")
    print(f"Expected point IDs found: {len(expected_ids) - len(missing)}")
    print(f"Qdrant exact point count: {count}")
    print(f"Stale point IDs: {len(stale)}")
    if count != expected_count or stale:
        print("WARNING: expected points are present, but the collection also contains stale/extra points.")
        print("Review the stale IDs. Re-run with --prune-stale only if this collection is dedicated to this corpus.")
    else:
        print("PASS: exact point count and complete point-ID set verified.")
    return 0 if count == expected_count and not missing and not stale else 2


if __name__ == "__main__":
    raise SystemExit(main())
