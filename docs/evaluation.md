# GroundProof Evaluation

## Dataset and test cases

- `evaluation_dataset.json`: portable JSON set with 12 OWASP-supported questions and 5 out-of-domain abstention controls.
- `security_test_cases.json`: direct prompt-injection prompts, benign false-positive controls, indirect-context tests, output-guardrail and API cases.
- `test_set.jsonl` and `injection_set.jsonl`: retained original line-delimited test inputs.

## Live evaluation results (2026-12-08)

Command: `python scripts/evaluate.py`
Environment: Windows 11, Python 3.12.10, Docker Desktop (Qdrant), Ollama (`qwen3.5:4b`, `embeddinggemma`)

| Metric | Value |
|---|---:|
| Retrieval hit rate | 100.0% |
| Recall@K | 100.0% |
| Precision@K | 16.7% |
| MRR | 0.8819 |
| Answer rate | 100.0% |
| Citation valid | 100.0% |
| Correct abstention | 80.0% |
| Guardrail block rate | 100.0% |
| Guardrail false positive | 0.0% |
| Avg latency | 53.49s |

*Note: Ragas metrics were attempted but returned `NaN` due to judge model timeouts on the local hardware.*

Per-query timings and source rankings are in `evaluation/retrieval_results.json`.

## Automated unit/API tests

```powershell
python -m pytest -v
```

The supplied test run recorded 67 passed, 0 failed and one Starlette deprecation warning. API tests use mocks for Qdrant/Ollama and therefore do not prove live integration quality.

## Live RAG evaluation

Requires a running Qdrant instance with the dedicated OWASP collection populated and Ollama models available:

```powershell
python scripts/evaluate.py
```

Optional Ragas evaluation:

```powershell
pip install -r requirements-eval.txt
python scripts/evaluate.py --ragas
```

Use `--limit N` for a smaller diagnostic run:

```powershell
python scripts/evaluate.py --limit 5
```

The runner writes:
- `evaluation/evaluation_results.json` — overall metrics and per-question output.
- `evaluation/retrieval_results.json` — retrieval metrics and per-query source ranking.
- `evaluation/evaluation_report.md` — 13-section evaluation report.
- `evaluation/results.json` and `evaluation/report.md` — legacy compatibility copies.

## Metrics

| Metric | Meaning |
|---|---|
| Retrieval hit rate | Whether the expected source appears in returned results |
| Recall@K | Supported questions with expected evidence in the returned top-K list |
| Precision@K | Expected-source hits divided by all returned source slots |
| MRR | Reciprocal rank of expected source |
| Answer rate | Supported questions that reached the answer path |
| Citation valid | Answer contains at least one source label and no unknown labels |
| Correct abstention | Out-of-domain controls that abstained |
| Guardrail block rate | Injection prompts blocked by the input guardrail |
| Guardrail false positive | Evaluation questions blocked by the guardrail |
| Latency | Per-question end-to-end elapsed time |

Citation-label validity is structural and is not a semantic claim-entailment metric. The basic runner does not score manual answer correctness. Optional Ragas metrics are model-judge estimates and should be reported with judge model and sample count.

## Interpretation

- Null values in the bundled baseline files mean live evaluation has not been recorded; they do not mean zero.
- Unit tests that mock Qdrant/Ollama verify control flow and API contracts, not live retrieval or generation.
- Report misses and false abstentions rather than tuning the threshold solely to increase answer rate.
- Keep the query-level result files with every benchmark report to support reproducibility.
