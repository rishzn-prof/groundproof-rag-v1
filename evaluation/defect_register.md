# GroundProof Defect and Verification Register

**Last updated:** 2026-12-08

| ID | Type | Severity | Item | Evidence / impact | Recommended action | Status |
|---|---|---|---|---|---|---|
| GP-001 | Dependency warning | Low | Starlette TestClient deprecation warning | User-supplied `pytest -v` output reports one warning; tests still pass | Review compatible Starlette/httpx versions | Open |
| GP-002 | Verification gap | Medium | Live Qdrant retrieval benchmark | **Resolved.** 100% Hit Rate, 100% Recall@K, 16.7% Precision@K, 0.8819 MRR. | None. | **Closed** |
| GP-003 | Verification gap | Medium | Live generation and latency | **Resolved.** 100% Answer Rate, 100% Citation Valid, 80% Correct Abstention. Avg Latency 53.49s. | None. | **Closed** |
| GP-004 | Verification gap | Medium | Semantic citation entailment | Structural validation is 100% valid. Semantic entailment remains manually unverified. | Manual claim-to-passage review. | Open |
| GP-005 | Content QA item | Low | Four short chunks flagged | Corpus quality report identifies 4 short chunks. | Review `chunk_quality_report.json`. | Open |
| GP-006 | Verification gap | Medium | Frontend build and launcher | **Resolved.** `npm run lint` (tsc) passed with zero errors. `npm run build` (Next.js 15.5.29) compiled successfully. | None. | **Closed** |

## Live Evaluation Results (2026-12-08)

- **Command:** `python scripts/evaluate.py`
- **Environment:** Windows 11, Python 3.12.10, Docker Desktop (Qdrant), Ollama (`qwen3.5:4b`, `embeddinggemma`).
- **Retrieval Metrics:** Hit Rate 100.0%, Recall@K 100.0%, Precision@K 16.7%, MRR 0.8819.
- **Generation Metrics:** Answer Rate 100.0%, Citation Valid 100.0%, Correct Abstention 80.0%, Guardrail Block Rate 100.0%, Guardrail False Positive 0.0%.
- **Performance:** Average latency 53.49s with `TOP_K=6`.

## Live Frontend Build (2026-12-08)

- **Command:** `npm run lint && npm run build` in `frontend/`
- **Environment:** Node.js (Windows 11), Next.js 15.5.29.
- **Result:** TypeScript check passed (0 errors). Production build compiled successfully in 2.2s. Static pages generated (4/4).

## Dataset validation findings

- 3,537 records.
- 3,537 unique chunk IDs.
- 139 source documents.
- OWASP Cheat Sheets framework only.
- 3,536 indexable chunks.
- One separator-only chunk quarantined.
- No missing/invalid schema records or duplicate chunk IDs reported.

## Closure policy

Close an item only after recording the command or test, date, environment, result and any relevant artifact. Do not close the live-evaluation items using unit-test results alone.