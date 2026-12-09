"""GroundProof FastAPI application (REST + Server-Sent-Events streaming)."""
from __future__ import annotations

import json
import logging
from pathlib import Path
import time
from collections import defaultdict, deque
from typing import Any, Iterator, Literal

import requests
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app import rag
from app.config import (
    COLLECTION_NAME,
    CORS_ORIGINS,
    EMBEDDING_MODEL,
    GENERATION_MODEL,
    MAX_QUESTION_CHARS,
    OLLAMA_HOST,
    VECTOR_SIZE,
    DENSE_VECTOR,
    SPARSE_VECTOR,
    CHUNKS_FILE,
    PROCESSED_DIR,
)
from app.retrieval import corpus_stats, get_client

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("groundproof")

app = FastAPI(
    title="GroundProof API",
    description="Citation-grounded cybersecurity RAG with hybrid search and a prompt-injection guardrail.",
    version="2.0.0",
)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])

# --- tiny in-memory rate limiter (per client IP) --------------------------------------------
RATE_LIMIT, RATE_WINDOW = 30, 60.0
_hits: dict[str, deque[float]] = defaultdict(deque)


def _rate_limit(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    now, hits = time.monotonic(), _hits[ip]
    while hits and now - hits[0] > RATE_WINDOW:
        hits.popleft()
    if len(hits) >= RATE_LIMIT:
        raise HTTPException(status_code=429, detail="Too many requests. Please slow down.")
    hits.append(now)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=MAX_QUESTION_CHARS)
    top_k: int | None = Field(default=None, ge=1, le=15)
    relevance_threshold: float | None = Field(default=None, ge=-1.0, le=1.0)
    framework: Literal["owasp-cheatsheets"] = Field(
        default="owasp-cheatsheets",
        description="The only indexed framework in this GroundProof deployment.",
    )


@app.get("/")
def root() -> dict[str, str]:
    return {"name": "GroundProof", "version": app.version, "docs": "/docs", "health": "/health"}


@app.get("/health")
def health() -> dict[str, Any]:
    checks: dict[str, Any] = {"qdrant": "unavailable", "ollama": "unavailable"}
    errors: dict[str, str] = {}
    try:
        info = get_client().get_collection(COLLECTION_NAME)
        vectors = info.config.params.vectors
        sparse_vectors = info.config.params.sparse_vectors or {}
        dense_ok = (
            isinstance(vectors, dict)
            and DENSE_VECTOR in vectors
            and vectors[DENSE_VECTOR].size == VECTOR_SIZE
        )
        sparse_ok = SPARSE_VECTOR in sparse_vectors
        if not dense_ok or not sparse_ok:
            raise RuntimeError(
                f"Collection schema mismatch: expected named {DENSE_VECTOR}({VECTOR_SIZE}) "
                f"and {SPARSE_VECTOR} vectors."
            )
        if not info.points_count:
            raise RuntimeError("The configured Qdrant collection is empty; build the OWASP index first.")
        checks.update(
            qdrant="ok",
            collection=COLLECTION_NAME,
            points_count=info.points_count,
            dense_vector_dimension=vectors[DENSE_VECTOR].size,
            sparse_vector=SPARSE_VECTOR in sparse_vectors,
        )
    except Exception as exc:  # noqa: BLE001
        errors["qdrant"] = str(exc)
    try:
        r = requests.get(f"{OLLAMA_HOST}/api/tags", timeout=5)
        r.raise_for_status()
        names = [m.get("name", "") for m in r.json().get("models", [])]
        base = lambda n: n.split(":")[0]  # noqa: E731
        generation_present = any(
            n == GENERATION_MODEL or base(n) == base(GENERATION_MODEL) for n in names
        )
        embedding_present = any(base(n) == base(EMBEDDING_MODEL) for n in names)
        checks.update(
            ollama="ok" if generation_present and embedding_present else "degraded",
            generation_model=GENERATION_MODEL,
            generation_model_present=generation_present,
            embedding_model=EMBEDDING_MODEL,
            embedding_model_present=embedding_present,
        )
    except Exception as exc:  # noqa: BLE001
        errors["ollama"] = str(exc)
    status = "ok" if checks["qdrant"] == "ok" and checks["ollama"] == "ok" else "degraded"
    return {"status": status, "checks": checks, **({"errors": errors} if errors else {})}


@app.get("/sources")
def sources() -> dict[str, Any]:
    try:
        return corpus_stats()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail="Index unavailable. Run scripts/build_index.py.") from exc




@app.get("/collection/stats")
def collection_stats() -> dict[str, Any]:
    """Return indexed corpus counts and the active Qdrant collection configuration."""
    try:
        client = get_client()
        info = client.get_collection(COLLECTION_NAME)
        stats = corpus_stats()
        vectors = info.config.params.vectors
        if isinstance(vectors, dict):
            vector_config = {
                name: {"size": cfg.size, "distance": str(cfg.distance)}
                for name, cfg in vectors.items()
            }
        else:
            vector_config = {"default": {"size": vectors.size, "distance": str(vectors.distance)}}
        return {
            **stats,
            "collection": COLLECTION_NAME,
            "status": str(info.status),
            "points_count": info.points_count,
            "indexed_vectors_count": info.indexed_vectors_count,
            "vectors": vector_config,
        }
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail="Qdrant collection statistics are unavailable.") from exc


@app.get("/ingestion/status")
def ingestion_status() -> dict[str, Any]:
    """Inspect local processed-corpus artifacts; this endpoint does not start ingestion."""
    report_path = PROCESSED_DIR / "dataset_validation_owasp.json"
    validation = None
    if report_path.exists():
        try:
            validation = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            validation = {"status": "unreadable"}
    chunks = {
        "exists": CHUNKS_FILE.exists(),
        "path": str(CHUNKS_FILE),
        "bytes": CHUNKS_FILE.stat().st_size if CHUNKS_FILE.exists() else 0,
    }
    return {"chunks_file": chunks, "validation_report": validation}


@app.post("/retrieve")
def inspect_retrieval(body: AskRequest, request: Request) -> dict[str, Any]:
    """Return retrieved evidence and citations without invoking the generation model."""
    _rate_limit(request)
    try:
        plan = rag.prepare(body.question, body.top_k, body.relevance_threshold, body.framework)
        return {
            "status": plan["status"],
            "guardrail": plan.get("guardrail"),
            "sources": plan.get("sources", []),
            "chunks": plan.get("chunks", []),
            "answer": plan.get("answer"),
        }
    except requests.RequestException as exc:
        log.exception("embedding request failed during retrieval inspection")
        raise HTTPException(status_code=503, detail="Embedding service is unavailable.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("retrieval inspection failed (collection=%s)", COLLECTION_NAME)
        raise HTTPException(
            status_code=503,
            detail="GroundProof retrieval is unavailable. Check the API terminal for the underlying error.",
        ) from exc


@app.post("/ask")
def ask(body: AskRequest, request: Request) -> dict[str, Any]:
    _rate_limit(request)
    try:
        return rag.answer_question(body.question, body.top_k, body.relevance_threshold, body.framework)
    except requests.RequestException as exc:
        log.exception("Ollama request failed")
        raise HTTPException(status_code=503, detail="The language/embedding service is unavailable.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("ask failed (collection=%s)", COLLECTION_NAME)
        raise HTTPException(status_code=503, detail="GroundProof could not complete the request. Check service logs.") from exc


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.post("/ask/stream")
def ask_stream(body: AskRequest, request: Request) -> StreamingResponse:
    """Events: ``guardrail`` → ``sources`` → ``token``* → ``done`` (or ``blocked`` / ``abstained`` / ``error``)."""
    _rate_limit(request)

    def events() -> Iterator[str]:
        try:
            plan = rag.prepare(body.question, body.top_k, body.relevance_threshold, body.framework)
            if plan["status"] == "blocked":
                yield _sse("blocked", {"answer": plan["answer"], "guardrail": plan["guardrail"]})
                return
            if plan["status"] == "abstained":
                yield _sse("abstained", {"answer": plan["answer"], "guardrail": plan["guardrail"]})
                return
            yield _sse("guardrail", plan["guardrail"])
            yield _sse("sources", {"sources": plan["sources"]})
            parts: list[str] = []
            for token in rag.stream_tokens(body.question, plan["chunks"]):
                parts.append(token)
                yield _sse("token", {"text": token})
            final = rag.finalize("".join(parts).strip(), plan["sources"])
            yield _sse("done", final)
        except requests.RequestException:
            log.exception("Ollama request failed during stream")
            yield _sse("error", {"detail": "The language/embedding service is unavailable."})
        except Exception:  # noqa: BLE001
            log.exception("stream failed")
            yield _sse("error", {"detail": "GroundProof could not complete the request."})

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
