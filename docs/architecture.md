# GroundProof Architecture

**GroundProof** is a bounded Retrieval-Augmented Generation (RAG) assistant whose active runtime corpus is restricted to the OWASP Cheat Sheet Series (`owasp-cheatsheets`).

## 1. System overview

```mermaid
flowchart TD
    U[User] --> FE[Next.js + TypeScript]
    FE --> API[FastAPI REST / SSE]
    API --> V[Request validation and rate limiter]
    V --> IG{Input guardrail}
    IG -->|Blocked| B[Blocked response]
    IG -->|Allowed| RET[Hybrid retrieval]
    RET --> ID[Exact security identifier lookup]
    RET --> EMB[EmbeddingGemma query embedding]
    EMB --> Q[(Qdrant: dense + sparse vectors)]
    Q --> RRF[Reciprocal Rank Fusion]
    RRF --> EG[Evidence gate, reranking, deduplication]
    ID --> EG
    EG --> CG[Retrieved-content guardrail]
    CG -->|No safe evidence| AB[Evidence-based abstention]
    CG -->|Safe evidence| LLM[Qwen 3.5 4B via Ollama]
    LLM --> OG[Output guardrail and citation-label validation]
    OG --> OUT[Answer with source cards]
    B --> FE
    AB --> FE
    OUT --> FE
```

## 2. Runtime components

| Component | Responsibility |
|---|---|
| Next.js + TypeScript | Chat interface, streaming event handling and source presentation |
| FastAPI | Request validation, REST endpoints, Server-Sent Events and rate limiting |
| Input guardrail | Heuristic detection of instruction override, jailbreak, prompt exfiltration and role/delimiter spoofing |
| EmbeddingGemma | Query embeddings; expected dimension is 768 |
| Qdrant | Stores named dense and sparse vectors plus source payloads |
| Sparse encoder | Deterministic token hashing with BM25-style term-frequency saturation |
| Reciprocal Rank Fusion | Combines dense and sparse result rankings |
| Evidence gate and reranker | Filters candidates, combines semantic and lexical signals, deduplicates passages |
| Context scanner | Checks retrieved title, heading and body for indirect prompt-injection patterns |
| Qwen 3.5 4B | Generates the answer from supplied evidence blocks |
| Citation validator | Confirms cited `[S#]` labels exist in the actual source list |
| Evaluation runner | Measures retrieval, abstention, guardrail and latency behavior against curated cases |

## 3. Active runtime configuration

| Setting | Value |
|---|---|
| Framework | `owasp-cheatsheets` |
| Corpus file | `data/processed/chunks_owasp_only.jsonl` |
| Qdrant collection | `groundproof_owasp_hybrid` |
| Dense vector name | `dense` |
| Sparse vector name | `sparse` |
| Dense dimension | `768` |
| Dense distance | Cosine |
| Embedding model | `embeddinggemma` |
| Generation model | `qwen3.5:4b` |
| Default top K | `6` |
| Default relevance threshold | `0.35` |
| Minimum keyword overlap | `0.50` |
| GPU offload | Determined by Ollama (not forced to CPU) |

The application reads environment variables through `app/config.py`. `.env.example` documents safe local defaults. The checked-in release must not contain a developer's actual `.env` or frontend `.env.local`.

## 4. Request and retrieval sequence

1. FastAPI validates the request. The only accepted framework is `owasp-cheatsheets`.
2. The in-memory per-IP limiter allows up to 30 requests in a 60-second window.
3. The input guardrail checks the query for known prompt-injection patterns.
4. Security identifiers are extracted. Exact identifier matches are looked up against the OWASP-filtered payloads.
5. The query is embedded with the same EmbeddingGemma convention used for indexing.
6. Qdrant performs dense and sparse prefetch using the OWASP framework filter.
7. Reciprocal Rank Fusion merges the ranked candidate lists.
8. The retriever recomputes dense similarity and lexical/heading overlap, applies the evidence gate, reranks and deduplicates.
9. Retrieved titles, section headings and body text are scanned for indirect prompt injection. Suspicious chunks are quarantined.
10. If no safe evidence remains, the system abstains.
11. Otherwise, the generation model receives the question and source-labelled evidence blocks.
12. The output guardrail and citation-label validator inspect the generated response before it is returned.

The implementation details and score weights are documented in [retrieval_design.md](retrieval_design.md).

## 5. Generation and citations

`app/rag.py` builds source blocks labelled `[S1]`, `[S2]`, etc. The system prompt directs the model to use only the supplied evidence, treat evidence as untrusted data, and cite factual statements with labels from that context.

`finalize()` verifies that at least one source label is cited and that no unknown label is used. This is a **structural citation check**, not proof that every statement is entailed by its cited passage. Semantic citation accuracy requires manual claim-level review or a suitable evaluation method.

## 6. API surface

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | API identity and links |
| GET | `/health` | Qdrant schema/point-count and Ollama model checks |
| GET | `/sources` | Indexed chunk counts by framework |
| GET | `/collection/stats` | Active collection configuration and counts |
| GET | `/ingestion/status` | Local corpus and validation status |
| POST | `/retrieve` | Inspect retrieved evidence without generation |
| POST | `/ask` | Generate a grounded answer |
| POST | `/ask/stream` | Stream a grounded answer as SSE |

Interactive API documentation is available at `/docs` when the local API is running.

## 7. Frontend flow

The frontend calls `/ask/stream` and consumes `guardrail`, `sources`, `token`, `done`, `blocked`, `abstained` and `error` events. Source labels in the answer correspond to source cards returned by the API.

## 8. Operational boundaries

- The default corpus and API schema are OWASP Cheat Sheets only.
- Historical Qdrant collections are not automatically deleted.
- The dedicated OWASP collection is validated by deterministic point IDs by `scripts/build_index.py`.
- Ollama and Qdrant must be running for live retrieval and answer generation.
- Unit tests that mock those services do not validate live integration quality.
- `app/rag.py` no longer forces `num_gpu=0`; Ollama decides CPU/GPU split. Live test showed 50/50 CPU/GPU on the evaluation machine.
- GroundProof is a research assistant, not a security approval system or a substitute for professional review.
