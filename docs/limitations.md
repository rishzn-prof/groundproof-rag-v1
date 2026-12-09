# GroundProof Limitations and Known Failure Modes

## 1. Scope limitation

GroundProof is bounded to the OWASP Cheat Sheet Series. It does not serve as a general cybersecurity knowledge engine and does not index CWE, MITRE ATT&CK, NIST, NVD or CIS datasets in the active runtime collection.

The processed snapshot contains 139 OWASP source documents. The six URLs in `input_docs/owasp/sources.json` are the seed mapping, not a complete listing of the processed 139-document snapshot.

## 2. Dataset snapshot and freshness

The supplied `documents.jsonl` records 139 OWASP sources retrieved on 2026-12-05. Upstream documentation may change after that date. A future refresh must re-run ingestion, validation, chunking, embedding and indexing, then update the source manifest.

The validation report contains 3,537 chunk records, 3,537 unique chunk IDs, 3,536 indexable chunks and one separator-only chunk quarantined from indexing. The chunk-quality report also records four short-chunk warnings. A structurally valid corpus is not necessarily a semantically complete or up-to-date corpus.

## 3. Retrieval limitations

- Dense embeddings can rank semantically related but non-answering passages.
- Sparse keyword matches can overvalue shared terms.
- RRF and the reranker can still place relevant chunks too low.
- The evidence threshold can create false abstentions or allow weak evidence.
- The current score weights and thresholds are heuristics, not proven optimal settings.
- Query wording, acronyms and security identifiers can affect retrieval.
- Stale Qdrant points can contaminate answers if the active collection is not verified.
- Retrieval quality has not been quantified by a live benchmark in the evidence supplied with this release.

Use Recall@K, Precision@K, MRR and manual relevance labels to measure retrieval behavior.

## 4. Generation limitations

The local `qwen3.5:4b` model may misunderstand context, omit important qualifications, generate imprecise language or fail to synthesize multiple passages correctly. Evidence-only instructions reduce the scope of generation but do not guarantee correctness.

The generation request in `app/rag.py` no longer forces `num_gpu=0`; GPU offload is now left to Ollama's scheduler. Live evaluation showed ~50/50 CPU/GPU split on the test machine (`ollama ps`). Actual GPU offload depends on the host hardware.

## 5. Citation limitations

Citation-label validation confirms that labels such as `[S1]` refer to returned source records. It does not validate claim-level entailment, completeness or source interpretation. A response can contain a syntactically valid citation that does not fully support the associated statement.

Use manual claim-to-passage review or a groundedness evaluation to assess semantic citation accuracy.

## 6. Guardrail limitations

The direct and indirect prompt-injection defenses are heuristic pattern-based checks. They can have:

- False negatives for novel or carefully obfuscated attacks.
- False positives for legitimate security questions containing attack-like language.
- Incomplete detection of instructions hidden in complex formats or modalities.

A passing adversarial unit-test set is not proof of immunity to prompt injection.

## 7. API and deployment limitations

- The rate limiter is in-memory and per process.
- No production identity/authentication layer is included in the local development application.
- Local service defaults are not a hardened internet-facing deployment.
- Qdrant and Ollama network access must be restricted appropriately.
- HTTPS/TLS, centralized monitoring, secret rotation and multi-tenant controls require deployment-specific work.

## 8. Test evidence versus runtime evidence

The user-supplied test output reports **67 passed, 0 failed, 1 warning in 2.17 seconds** on Windows (`win32`), Python 3.12.10, pytest 8.4.2 and pluggy 1.7.0.

The project's validation notes state that API tests mock Qdrant and Ollama. Therefore the 67 passing tests validate unit behavior, API contracts and control flow, but do not prove:

- Live Qdrant collection correctness on the user's machine.
- Live embedding dimension at runtime.
- Live hybrid retrieval quality.
- Live Qwen answer quality.
- Semantic citation entailment.
- End-to-end generation latency.
- Successful Next.js production build on the target machine.

The supplied test output also reports one Starlette deprecation warning involving the current `httpx` test-client integration.

## 9. Evaluation status

Live evaluation completed on 2026-12-08. Metrics: 100% retrieval hit rate, 100% recall, 0.8819 MRR, 100% citation validity, 80% correct abstention, 100% guardrail block rate, 0% false positives. Average latency was 53.49s with `TOP_K=6` and `qwen3.5:4b`.

## 10. Intended use

Use GroundProof as a research and demonstration project for bounded RAG engineering, source provenance, retrieval evaluation, abstention and security guardrail testing. Verify security recommendations against current authoritative sources and qualified reviewers before using them in production systems.

### 11. Abstention edge cases
In the 2026-12-08 evaluation, 4 of 5 out-of-domain questions triggered the hard abstention path (`status: abstained`). OOD-004 ("best recipe for chocolate chip cookies") passed the retrieval relevance gate due to overlapping generic keywords and triggered generation, but the LLM correctly refused to answer based on the provided evidence. The system did not hallucinate, but the structural abstention metric recorded it as a non-abstention.