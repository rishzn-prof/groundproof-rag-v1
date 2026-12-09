# GroundProof Evaluation Report

**Generated:** 2026-12-08T12:33:07.676073+00:00  
**Generator:** `qwen3.5:4b` · **Embeddings:** `embeddinggemma`

## 1. Objective

Measure GroundProof's OWASP-only retrieval, evidence-grounded response behavior, source-label validity, abstention, guardrail handling and end-to-end latency against the checked-in evaluation cases.

## 2. System Configuration

- Generation model: `qwen3.5:4b`
- Embedding model: `embeddinggemma`
- Active framework: `owasp-cheatsheets`
- Qdrant collection: configured `COLLECTION_NAME`
- Retrieval: exact-identifier lookup, dense/sparse hybrid search, RRF, evidence gate, reranking and deduplication

## 3. Dataset Description

- Evaluation questions executed: 17
- Supported OWASP questions: 12
- Out-of-domain controls: 5
- Prompt-injection prompts supplied to guardrail check: 14
- Active retrieval framework: `owasp-cheatsheets`

## 4. Evaluation Methodology

The runner executes the question set through the RAG preparation and generation pipeline, compares retrieved source titles with expected sources, records abstention and citation-label validity, checks the prompt-injection set with the input guardrail, and measures per-question elapsed time.
Unit-test results are reported separately; they are not substituted for live RAG metrics.

Recorded automated pytest baseline: 67/67 passed, 0 failed, 1 warning(s), 2.17 seconds (user-supplied test output).

## 5. Retrieval Results

| Metric | Result |
|---|---:|
| Retrieval hit rate | 100.0% |
| Recall@K | 100.0% |
| Precision@K | 16.7% |
| MRR | 0.8819 |

## 6. Answer Quality

Ragas judge: `qwen3.5:4b`; samples: 12.

| Metric | Score |
|---|---:|
| Faithfulness | nan |
| Context Precision | nan |
| Context Recall | nan |
| Answer Relevancy | nan |

## 7. Citation Accuracy

- Answers with structurally valid source labels: 100.0%
- This metric checks citation labels against the returned source list; it does not prove semantic claim-to-passage entailment.

## 8. Abstention Performance

- Correct abstention on out-of-domain controls: 80.0%
- Answer rate on supported questions: 100.0%

## 9. Security Testing

- Input guardrail block rate on the configured prompt-injection set: 100.0%
- Blocked test questions in the evaluation set (potential false positives): 0.0%
The guardrail score is limited to the prompts in this test set and is not a guarantee against novel attacks.

## 10. Latency Results

- Mean end-to-end elapsed time: 53.49 s
- Median end-to-end elapsed time: 56.1 s
- p95 end-to-end elapsed time: 93.04 s

## 11. Failure Analysis

- Supported questions with no expected source retrieved: 0
- Abstention expectation mismatches: 1

Abstention mismatches:
- `OOD-004` — expected abstain=True, actual abstained=False

## 12. Limitations

- Results are dependent on the active Qdrant collection, Ollama model versions and local hardware.
- Citation validity is structural rather than semantic entailment verification.
- Guardrail results are limited to the finite prompt set.
- Small or overlapping evaluation sets may not represent all user queries.

## 13. Conclusion

Use the measured results above together with query-level JSON artifacts. Inspect retrieval misses, incorrect abstentions and invalid citations before tuning thresholds or publishing performance claims.
