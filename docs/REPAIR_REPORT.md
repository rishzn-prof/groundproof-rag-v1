# GroundProof ZIP inspection and repair report

## Scope

This report records the repairs made to the uploaded `groundproof_fix.zip`. It separates static validation and mocked tests from integrations that require the user's Windows machine.

## Defects found

1. **Framework validation caused misleading HTTP 503 responses.** The retrieval implementation allowed only `owasp-cheatsheets`, but the request schema accepted arbitrary strings. Swagger's placeholder `"string"` therefore reached a `ValueError`, which the endpoint converted into a generic 503.
2. **The runtime selected the wrong corpus by default.** `CHUNKS_FILE` defaulted to `chunks.jsonl`, a mixed OWASP/CWE dataset, despite the project's intended OWASP-only boundary.
3. **The frontend exposed unsupported corpus filters.** It offered CWE and all-source filtering even though the backend enforced OWASP-only retrieval.
4. **The Qdrant collection default was not isolated.** The application used the older general `groundproof_hybrid` name.
5. **Sparse document-vector indices were not explicitly sorted.** Qdrant sparse vectors require index/value pairs to be ordered by ascending index.
6. **The legacy document chunker contained undefined variables and invalid control flow.** `process_documents()` referenced `result`, `question` and `index` without defining them and failed its parser test.
7. **The retrieved-context scan covered only chunk bodies.** Instruction-like content in a retrieved title or heading was not inspected.
8. **Output-guardrail blocks were not fully propagated.** The non-streaming answer response did not consistently set its blocked status or suppress sources after an output leak was detected.
9. **The semantic-search CLI hardcoded the legacy `groundproof_chunks` collection.**
10. **The evaluation set contained questions for CWE, ATT&CK, NIST, CVE and other frameworks outside the desired OWASP-only deployment.**

## Repairs made

- Set the default corpus to `data/processed/chunks_owasp_only.jsonl`.
- Set the dedicated collection to `groundproof_owasp_hybrid`.
- Added an OWASP-only framework constant and strict validation in the indexer.
- Restricted the FastAPI request schema to the literal `owasp-cheatsheets`; invalid framework values now return HTTP 422.
- Updated the frontend selector and examples to OWASP-only.
- Sorted sparse-vector indices and kept their weights aligned.
- Repaired `scripts/chunking.py` to iterate over actual chunk records and preserve provenance.
- Expanded indirect-injection scanning to titles, headings and text.
- Propagated output-guardrail blocks to the API status and withheld sources.
- Replaced the stale semantic-search CLI with a wrapper around production hybrid retrieval; archived the dense-only backup.
- Replaced mixed-framework evaluation questions with 12 OWASP-supported questions and 5 out-of-domain controls.
- Added API tests for `/retrieve`, framework validation and output-guardrail blocking.
- Added one-click Windows setup/start and stop scripts.
- Rewrote README and operational documentation around the OWASP-only runtime.

## Corpus validation

The archive contains a dedicated OWASP-only corpus file with:

| Measure | Result |
|---|---:|
| Records | 3,537 |
| Unique chunk IDs | 3,537 |
| Unique source documents | 139 |
| Frameworks | `owasp-cheatsheets` only |
| Schema errors | 0 |
| Duplicate IDs | 0 |
| Indexable records | 3,536 |
| Separator-only records quarantined | 1 |

The historical mixed OWASP/CWE chunk snapshot was excluded from this OWASP-only release. The active `data/processed/` directory contains only the OWASP-only corpus; the indexer rejects mixed-framework data. Existing `groundproof_hybrid` and `groundproof_chunks` Qdrant collections are not deleted.

## Validation performed

- Python compile check: passed.
- OWASP-only dataset validation: passed.
- Full Python test suite: 67 passed.
- API tests run with Qdrant/Ollama mocked: passed.

## Not verified in this isolated environment

The following require the user's Windows machine and live services:

- Ollama model availability and the live EmbeddingGemma 768-dimensional probe.
- Qdrant collection creation and upload of 3,536 points.
- Live dense/sparse hybrid retrieval against Qdrant.
- Live Qwen answer generation and model latency.
- Next.js dependency installation and production build.
- Windows PowerShell launcher execution and Docker Desktop startup.

The included `RUN_GROUNDPROOF.bat` performs these checks and starts the local stack. The passing Python tests do not claim that the live Qdrant/Ollama integration or frontend production build has already been verified.
