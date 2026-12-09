# GroundProof

**An OWASP-only, evidence-grounded cybersecurity Retrieval-Augmented Generation (RAG) assistant with documented failure modes.**

GroundProof answers application-security questions using passages retrieved from a curated OWASP Cheat Sheet corpus. It combines dense and sparse retrieval, Reciprocal Rank Fusion (RRF), an evidence gate, reranking, prompt-injection screening, evidence-grounded generation, citation-label validation and evidence-based abstention.

The application includes a FastAPI backend and a Next.js / TypeScript chat frontend. Local inference is provided by Ollama and vectors are stored in Qdrant.

## Project status and evidence

The supplied project archive includes the following verified artifacts:

| Item | Evidence |
|---|---|
| Automated Python test suite | **67 passed, 0 failed, 1 warning in 2.17 seconds** (user-supplied `pytest -v` output) |
| OWASP dataset | 3,537 chunk records, 3,537 unique IDs, 139 OWASP source documents |
| Indexable dataset chunks | 3,536 |
| Quarantined chunk | 1 separator-only record |
| Dataset schema errors / duplicate IDs | 0 / 0 |
| Live Qdrant retrieval benchmark | Not yet recorded in this archive |
| Live Qwen answer-quality benchmark | Not yet recorded in this archive |
| Semantic citation entailment | Not yet measured |
| End-to-end model latency | Not yet measured |

The full report is in [`evaluation/evaluation_report.md`](evaluation/evaluation_report.md). Do not interpret the 2.17-second pytest runtime as model latency.

## Key features

- OWASP Cheat Sheets only in the active runtime corpus.
- Curated processed corpus and source provenance metadata.
- EmbeddingGemma query/document embeddings (768 dimensions).
- Qdrant dense and sparse named vectors.
- Dense + sparse hybrid retrieval with RRF.
- Evidence gate, reranking and duplicate-chunk removal.
- Exact security identifier lookup.
- Input prompt-injection checks.
- Indirect prompt-injection screening of retrieved titles, headings and text.
- Evidence-grounded Qwen generation.
- Source labels and structural citation validation.
- Abstention when evidence is insufficient.
- FastAPI endpoints and Server-Sent Events streaming.
- Next.js / TypeScript chat interface.
- Automated tests and a live evaluation runner.
- Architecture, provenance, retrieval, security and limitations documentation.

## Architecture

```mermaid
flowchart TD
    U[User] --> FE[Next.js + TypeScript]
    FE --> API[FastAPI]
    API --> IG{Input guardrail}
    IG -->|Blocked| BL[Blocked response]
    IG -->|Allowed| RET[Hybrid retrieval]
    RET --> EMB[EmbeddingGemma]
    EMB --> Q[(Qdrant dense + sparse)]
    Q --> RRF[Reciprocal Rank Fusion]
    RRF --> EG[Evidence gate / reranking / deduplication]
    EG --> CG[Retrieved-context scan]
    CG -->|No safe evidence| AB[Abstention]
    CG -->|Safe evidence| LLM[Qwen 3.5 4B via Ollama]
    LLM --> OUT[Output guard + citation-label check]
    OUT --> FE
    BL --> FE
    AB --> FE
```

Detailed design:
- [Architecture](docs/architecture.md)
- [Dataset provenance](docs/dataset_provenance.md)
- [Retrieval design](docs/retrieval_design.md)
- [Security design](docs/security_design.md)
- [Limitations and known failure modes](docs/limitations.md)
- [API documentation](docs/API.md)
- [Windows installation guide](docs/INSTALL_WINDOWS.md)

## Technology stack

| Layer | Technology |
|---|---|
| Backend | Python, FastAPI, Uvicorn |
| Frontend | Next.js, React, TypeScript |
| Generation runtime | Ollama |
| Generation model | `qwen3.5:4b` |
| Embedding model | `embeddinggemma` |
| Embedding dimension | 768 |
| Vector store | Qdrant |
| Retrieval | Dense + sparse, RRF, evidence gate and reranking |
| Test framework | pytest |

## Active knowledge base

The active corpus file is:

```text
data/processed/chunks_owasp_only.jsonl
```

The supplied validation snapshot reports:
- 139 processed OWASP Cheat Sheet source documents.
- 3,537 unique chunk records.
- 3,536 chunks eligible for indexing.
- 1 separator-only chunk quarantined.
- No duplicate chunk IDs or invalid schema records.

All 139 processed source records identify OWASP as publisher and CC BY-SA 4.0 as the content licence, with retrieval timestamps dated 2026-12-05.

**Scope note:** `input_docs/owasp/sources.json` contains six seed URLs, while the processed snapshot is broader and contains 139 source documents. See the full [`OWASP source manifest`](docs/owasp_source_manifest.csv) for exact titles, URLs, licences and retrieval timestamps.

The active application framework is `owasp-cheatsheets`. Parser and guardrail tests may mention CWE, ATT&CK, NIST and other identifiers as generic test data; that does not add those sources to the active runtime corpus.

## Prerequisites

For the Windows development setup:

- Windows 11
- Python 3.12
- Node.js 20 or newer (22 LTS recommended)
- Docker Desktop
- Ollama
- Git (optional, for source control)

Install the two local models:

```powershell
ollama pull embeddinggemma
ollama pull qwen3.5:4b
```

Ensure Ollama responds:

```powershell
Invoke-RestMethod http://localhost:11434/api/tags
```

## Quick start — Windows

1. Extract the ZIP into a normal writable folder.
2. Start Docker Desktop and ensure Ollama is installed.
3. Double-click:

```text
RUN_GROUNDPROOF.bat
```

The launcher checks Python, Qdrant, Ollama and model availability; validates the OWASP dataset; verifies or builds the dedicated index; runs pytest; checks frontend dependencies; and launches FastAPI and Next.js.

Open:
- Frontend: http://127.0.0.1:3000
- API docs: http://127.0.0.1:8000/docs
- API health: http://127.0.0.1:8000/health
- Collection statistics: http://127.0.0.1:8000/collection/stats

Keep the API and frontend PowerShell windows open. To stop the API and frontend:

```powershell
.\STOP_GROUNDPROOF.ps1
```

The stop script preserves the Qdrant Docker volume unless explicitly asked to stop Qdrant.

## Manual setup — Windows PowerShell

From the project root:

```powershell
Copy-Item .env.example .env
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt

docker compose up -d qdrant

ollama pull embeddinggemma
ollama pull qwen3.5:4b

python scripts/validate_dataset.py `
  --input data/processed/chunks_owasp_only.jsonl `
  --output data/processed/dataset_validation_owasp.json `
  --expect-framework owasp-cheatsheets

python scripts/build_index.py --verify-only
```

If the dedicated index is missing or out of sync, build/synchronize it:

```powershell
python scripts/build_index.py --prune-stale
python scripts/build_index.py --verify-only
```

`--prune-stale` is intended only for the dedicated `groundproof_owasp_hybrid` collection after the expected OWASP point IDs have been verified. The index builder does not remove the historical `groundproof_hybrid` or `groundproof_chunks` collections.

Start the API:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second PowerShell window:

```powershell
cd frontend
npm ci
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8000"
npm run dev -- --hostname 127.0.0.1
```

## Automated tests

Activate the Python environment at the repository root and run:

```powershell
pytest -v
```

The provided test run reported 67 passed and one Starlette deprecation warning. See `evaluation/evaluation_results.json` for the recorded result and warning.

## Live RAG evaluation

The evaluation assets are:

```text
evaluation/
  evaluation_dataset.json
  evaluation_results.json
  retrieval_results.json
  security_test_cases.json
  evaluation_report.md
  defect_register.md
  test_set.jsonl
  injection_set.jsonl
```

The curated evaluation dataset contains 12 OWASP-supported questions and 5 out-of-domain controls. The security case register contains injection, benign false-positive, indirect-context, API and output-guardrail tests.

With Qdrant and Ollama running and the dedicated collection populated, run:

```powershell
python scripts/evaluate.py
```

Optional Ragas metrics:

```powershell
pip install -r requirements-eval.txt
python scripts/evaluate.py --ragas
```

The live evaluation runner writes query-level results and summary metrics under `evaluation/`. Live benchmark fields in the included baseline are `null` until this command is run; null means **not measured**, not zero.

## Evaluation methodology

The evaluation distinguishes:
- Dataset validation.
- Automated code/API tests.
- Live retrieval metrics (hit rate, Recall@K, Precision@K, MRR).
- Answer quality and citation review.
- Correct abstention and false-abstention behavior.
- Prompt-injection guardrail results.
- End-to-end latency.

A valid source label is not proof of semantic support. Review the evidence passage for each factual claim before reporting citation accuracy.

## Security and limitations

- Prompt-injection screening is heuristic; it is not a guarantee against all attacks.
- Retrieved content is treated as untrusted data and scanned before generation.
- Citation validation is structural, not a semantic entailment proof.
- The in-memory rate limiter is not a distributed production rate limiter.
- Add authentication, TLS, network restrictions and production monitoring before exposing the API to untrusted networks.
- Review source freshness and OWASP licensing before redistributing modified datasets.
- GroundProof is a research assistant, not a replacement for security engineering review.

See [docs/limitations.md](docs/limitations.md) and [evaluation/defect_register.md](evaluation/defect_register.md).

## Repository structure

```text
groundproof_fix/
├── app/                    FastAPI, RAG, retrieval, embeddings, guardrails
├── frontend/               Next.js + TypeScript application
├── scripts/                Dataset validation, Qdrant index, evaluation
├── groundproof_fix/        Ingestion, cleaning, chunking and validation package
├── input_docs/             OWASP seed documents and source URL map
├── data/processed/         OWASP corpus, metadata, validation and embedding cache
├── evaluation/             Test dataset, security cases and evaluation results
├── tests/                  Unit and API tests
├── docs/                   Architecture, provenance, retrieval, security, limits
├── .env.example            Safe local configuration template
├── .gitignore              Secret/cache/build exclusions
└── RUN_GROUNDPROOF.bat     Windows launcher
```

## Attribution and licence

- GroundProof application code: MIT License (see [`LICENSE`](LICENSE)).
- Processed OWASP-derived material: source metadata identifies CC BY-SA 4.0; preserve OWASP attribution and applicable share-alike terms.
- Source list and per-document metadata: [`docs/owasp_source_manifest.csv`](docs/owasp_source_manifest.csv).

See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for attribution information.
