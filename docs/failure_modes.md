# Known failure modes and limits

| Failure mode | Risk | Detection / mitigation |
|---|---|---|
| Unsupported framework requested | Invalid filter or misleading service error | Pydantic Literal restricts requests to `owasp-cheatsheets`; invalid values return 422 |
| Mixed corpus selected | CWE or unrelated content enters a bounded assistant | Default path is `chunks_owasp_only.jsonl`; indexer rejects other frameworks |
| Stale Qdrant points | Old evidence can contaminate retrieval | Dedicated collection plus deterministic point-ID verification; optional stale pruning |
| Embedding model dimension changes | Query/index vector incompatibility | Live dimension probe before indexing; vector-size check in API health |
| Dense retrieval miss | Relevant source omitted | Hybrid sparse retrieval and RRF; measure Recall@K |
| Lexical overmatch | Generic token overlap admits weak evidence | Lexical fallback also requires minimum dense similarity and high token coverage |
| Incorrect reranking | Relevant evidence pushed down | Track expected-source rank, MRR and manual examples |
| Indirect prompt injection | Retrieved instructions influence generation | Scan title, heading and body; quarantine suspicious chunks |
| Prompt-injection false negatives | Novel attacks pass heuristic checks | Expand adversarial test set; consider a dedicated classifier |
| Prompt-injection false positives | Legitimate security questions are blocked | Maintain benign security test cases and measure false positives |
| Unsupported answer | Model answers without adequate evidence | Relevance gate and abstention |
| Invalid citation label | Model invents a source label | Structural citation validation |
| Citation not entailed | Valid label attached to unsupported claim | Human review or faithfulness evaluation; structural checks alone are insufficient |
| Model latency | Slow local response | Record median/P95 latency; tune context and generation settings only after evaluation |

## Security boundary

GroundProof is a research assistant, not a production authorization or security approval system. The prompt-injection guardrail is heuristic and cannot guarantee resistance to every direct or indirect attack.
