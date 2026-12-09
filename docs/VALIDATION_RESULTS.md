# Repaired GroundProof archive validation

Validation date: 2026-12-06.

## OWASP-only corpus validation

| Check | Result |
|---|---:|
| OWASP JSONL records | 3,537 |
| Unique chunk IDs | 3,537 |
| Missing/invalid schema records | 0 |
| Duplicate chunk IDs | 0 |
| Unique source documents | 139 |
| Frameworks present | `owasp-cheatsheets` only |
| Indexable chunks | 3,536 |
| Separator-only records quarantined | 1 |

The one quarantined record contains only `---`. It remains in the source JSONL for auditability and is excluded from Qdrant indexing.

## Automated tests

| Check | Result |
|---|---:|
| Full pytest suite | 67 passed |
| Python compile check | Passed || TypeScript/TSX syntax transpilation | 9 files passed |
| OWASP dataset validator | Passed |

The tests include parser/chunker, API contract, guardrail, sparse vector, schema and ingestion checks. The API tests mock live Qdrant/Ollama dependencies.

## Not verified in this isolated environment

| Check | Reason |
|---|---|
## Live verification (2026-12-08)

| Check | Result |
|---|---|
| Ollama `embeddinggemma` 768-dim | Passed |
| Qdrant `groundproof_owasp_hybrid` | 3,536 points, green |
| Live hybrid retrieval | 100% hit rate, 100% recall, 0.8819 MRR |
| Live generation (`qwen3.5:4b`) | 100% answer rate, 100% citation valid |
| Avg latency | 53.49s |
| Next.js production build / full type-check | npm dependency installation could not complete because package network access is unavailable here; TypeScript/TSX syntax transpilation passed for all 9 source files |
| Windows one-click launcher | Requires Windows PowerShell, Docker Desktop and Ollama |

The one-click launcher performs these machine-specific checks when run on Windows. The 66 passing tests do not claim that live model generation or the frontend production build has been verified.
