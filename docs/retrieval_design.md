# GroundProof Retrieval Design

## 1. Design objective

GroundProof retrieval is designed to return a small set of relevant OWASP Cheat Sheet passages, preserve traceable source metadata, and reject weak evidence rather than force an answer. The deployed framework boundary is `owasp-cheatsheets`.

## 2. Inputs and configuration

The API accepts a question and optional `top_k`, `relevance_threshold` and `framework`. The API schema restricts `framework` to the literal `owasp-cheatsheets`.

Defaults in `app/config.py`:

| Setting | Default |
|---|---:|
| Embedding model | `embeddinggemma` |
| Vector dimension | `768` |
| Qdrant collection | `groundproof_owasp_hybrid` |
| Dense vector name | `dense` |
| Sparse vector name | `sparse` |
| Top K | `6` |
| Dense relevance threshold | `0.35` |
| Minimum keyword overlap | `0.50` |

## 3. Retrieval stages

### 3.1 Framework filter

The retriever rejects any framework other than `owasp-cheatsheets` and enforces an OWASP filter on Qdrant searches. An omitted framework is converted to the OWASP-only framework; retrieval is never intentionally unfiltered.

### 3.2 Security identifier lookup

The question is scanned for recognized security identifiers. If identifiers are present, Qdrant payloads are searched for exact identifier matches under the OWASP filter. Exact matches are retained ahead of ordinary semantic candidates. If an identifier is absent from the index and no exact match is found, retrieval returns no chunks rather than drifting into unrelated evidence.

### 3.3 Dense retrieval

The question is embedded using `embeddinggemma`. The expected vector dimension is 768. The index builder probes the installed Ollama model before upload and requires a consistent named dense-vector schema.

### 3.4 Sparse retrieval

The application uses a deterministic sparse encoder with token hashing and BM25-style term-frequency saturation. The query is encoded separately and matched against Qdrant's sparse vector.

### 3.5 Hybrid fusion

Qdrant prefetches dense and sparse candidates. Reciprocal Rank Fusion (RRF) combines the ranked lists. The candidate pool is:

```python
candidate_limit = max(40, top_k * 10)
```

This gives deduplication and reranking a broader pool than the final returned result count.

## 4. Evidence gate

For non-exact-identifier candidates, the current retriever accepts a passage if either condition is met:

```text
dense_similarity >= configured_threshold
OR
(dense_similarity >= 0.20 AND keyword_overlap >= max(configured_minimum, 0.50))
```

The default configured dense threshold is 0.35 and the default minimum keyword overlap is 0.50.

The lexical fallback is deliberately constrained by a minimum dense similarity so shared generic words do not independently admit a weak candidate.

## 5. Reranking

The current reranker combines four signals:

```text
rerank_score =
    0.55 * dense_similarity
  + 0.15 * normalized_fusion_score
  + 0.10 * keyword_overlap
  + 0.20 * heading_overlap
```

Dense similarity is the strongest individual signal. Heading overlap rewards candidates whose document title or section heading directly matches the question.

These weights are implementation settings, not empirically proven optimal weights. They should be evaluated against a labelled relevance set before tuning.

## 6. Deduplication and final ordering

For ordinary candidates, the retriever fingerprints normalized text and retains the highest-ranked representative of identical content. Exact identifier matches are handled separately and preserve priority.

Candidates are sorted by rerank score, then dense score and fusion score. The final list is limited to `top_k`.

## 7. Evidence handoff

Each returned chunk retains source fields such as:

- `chunk_id`
- `title`
- `section_heading`
- `framework`
- `url` / `deep_link`
- `publisher`
- `license`
- `retrieved_at`
- retrieval scores

`app/rag.py` assigns presentation labels (`S1`, `S2`, etc.) to the actual selected chunks. Those labels are used in the evidence prompt and source response.

## 8. Failure modes

| Failure mode | Effect | How it is evaluated |
|---|---|---|
| Dense false negative | Relevant passage fails to enter candidate set | Recall@K, expected-source rank |
| Sparse lexical overmatch | Keyword-only similarity admits irrelevant text | Precision@K and manual relevance judgements |
| Poor RRF ordering | Relevant passage ranks too low | MRR |
| Over-aggressive evidence gate | System abstains on answerable questions | Answer rate and false-abstention review |
| Permissive evidence gate | Irrelevant passages reach generation | Groundedness and manual review |
| Duplicate passages | Candidate slots are wasted | Duplicate rate before/after dedupe |
| Stale Qdrant points | Old corpus passages contaminate results | Deterministic expected point-ID verification |
| Wrong embedding configuration | Query and document vector spaces become incompatible | Model dimension probe and collection schema validation |

## 9. Evaluation procedure

The curated evaluation dataset includes 12 supported OWASP questions and 5 out-of-domain controls. `scripts/evaluate.py` reports retrieval hit rate, Recall@K, Precision@K, MRR, answer rate, citation-label validity, correct abstention, guardrail metrics and end-to-end latency.

Run after Ollama and the Qdrant collection are healthy:

```powershell
python scripts/evaluate.py
```

The result files are written under `evaluation/`. For reliable reporting, retain query-level outputs and inspect failures manually. Do not infer retrieval quality from the unit-test pass count.


## 10. Current benchmark status

Live evaluation was run on 2026-12-08 with `TOP_K=6`. Results:
- Hit rate: 100.0%
- Recall@K: 100.0%
- Precision@K: 16.7%
- MRR: 0.8819

The correct source appeared at rank 1 for 10 of 12 supported questions. OWASP-002 appeared at rank 4, and OWASP-009 appeared at rank 3. See `evaluation/retrieval_results.json` for details.
