# GroundProof API

Base URL: `http://127.0.0.1:8000`

Interactive OpenAPI documentation: `/docs`

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Service identity |
| GET | `/health` | Qdrant schema, point count and Ollama model checks |
| GET | `/sources` | Indexed chunks grouped by framework |
| GET | `/collection/stats` | Active Qdrant collection statistics |
| GET | `/ingestion/status` | Local OWASP corpus and validation report |
| POST | `/retrieve` | Retrieve evidence without generation |
| POST | `/ask` | Generate a grounded answer |
| POST | `/ask/stream` | Stream a grounded answer as SSE |

## Request body

```json
{
  "question": "How do parameterized queries prevent SQL injection?",
  "top_k": 5,
  "relevance_threshold": 0.35,
  "framework": "owasp-cheatsheets"
}
```

- `question`: required, 1–2,000 characters.
- `top_k`: optional, 1–15; default comes from `.env`.
- `relevance_threshold`: optional cosine threshold from -1 to 1.
- `framework`: only `owasp-cheatsheets` is accepted; it defaults to that value.

An invalid framework such as `"string"` or `"cwe"` is rejected by FastAPI with HTTP 422. It is not a retrieval-service failure.

## POST /retrieve

Runs the input guardrail and hybrid retrieval, then returns evidence, scores and citation metadata. It does not invoke Qwen generation.

A normal response includes:
- `status`
- `guardrail`
- `sources` with `S1`, `S2`, etc. labels
- `chunks` with dense, fusion, lexical and reranking scores

A blocked or abstained request returns the corresponding status and no evidence sources.

## POST /ask

Runs guardrails, hybrid retrieval, evidence scanning, Qwen generation and structural citation-label validation.

Possible statuses:
- `answered`
- `abstained`
- `blocked`

The response includes `question`, `answer`, `sources`, `guardrail`, `cited_labels`, `citation_ok`, `blocked` and `abstained`.

`citation_ok` means that at least one cited label exists in the returned source list and no invalid label was found. It does not prove semantic entailment.

Live evaluation on 2026-12-08 returned 100% answer rate and 100% citation validity across 17 test questions. Average end-to-end latency was 58.75s with `TOP_K=6` and `qwen3.5:4b` on a CPU/GPU split host.

## POST /ask/stream

Server-Sent Events:
- `guardrail`
- `sources`
- zero or more `token`
- terminal `done`

Other terminal events: `blocked`, `abstained`, `error`.

## HTTP errors

| Status | Meaning |
|---|---|
| 200 | Request processed; check `status` for answered/abstained/blocked |
| 422 | Invalid request schema or unsupported framework |
| 429 | Per-IP in-memory rate limit reached |
| 503 | Qdrant, Ollama or retrieval dependency unavailable; inspect API terminal logs |
