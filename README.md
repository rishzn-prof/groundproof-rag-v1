# GroundProof

**A local-first cybersecurity assistant that retrieves OWASP guidance,
checks whether the evidence is relevant, and answers with source
references.**

GroundProof is a Retrieval-Augmented Generation (RAG) project built to
explore a practical question: *How can a small, locally hosted language
model answer application-security questions while showing the evidence
it used---and decline questions the knowledge base cannot support?*

The project combines a FastAPI service, a Next.js chat interface, Ollama
for local model inference, and Qdrant for vector search. Its active
knowledge base in this release is deliberately limited to the **OWASP
Cheat Sheet Series**.

> **Release scope:** This repository snapshot is the OWASP-only release.
> The included dataset contains **3,537 chunk records from 139 OWASP
> source documents**; **3,536 chunks are eligible for indexing**, while
> one separator-only record is retained for auditability and excluded
> from the index. This release does not use a 7,398-chunk OWASP+CWE
> runtime corpus.

## What GroundProof does

A user asks an application-security question. GroundProof checks the
input, searches the local OWASP collection, filters and ranks the
retrieved passages, scans retrieved context for suspicious instructions,
and then asks the local language model to write an answer from the
remaining evidence.

If the evidence is too weak---or the input is blocked---the system
returns an abstention or a guardrail response instead of treating the
model as a general-purpose chatbot.

### Main capabilities

-   **Bounded knowledge scope:** the active runtime corpus is OWASP
    Cheat Sheets only.
-   **Hybrid retrieval:** dense embeddings and sparse keyword retrieval
    are combined using Reciprocal Rank Fusion (RRF).
-   **Evidence filtering:** relevance gating, reranking, and
    duplicate-chunk removal help reduce weak or repetitive context.
-   **Prompt-injection screening:** input checks and screening of
    retrieved titles, headings, and text provide defence-in-depth.
-   **Grounded generation:** the local generation model is instructed to
    answer from retrieved evidence and use source labels.
-   **Citation-label validation:** generated labels are checked against
    the sources returned for that answer.
-   **Abstention:** the assistant can decline when it cannot find
    sufficiently relevant evidence.
-   **Inspectable API:** FastAPI exposes endpoints for health checks,
    retrieval inspection, answers, and streaming.
-   **Evaluation assets:** the repository includes test cases, recorded
    evaluation results, a defect register, and known limitations.

A valid citation label is not proof that every sentence is semantically
supported by the cited passage. That distinction is documented below and
in the evaluation files.

## Screenshots

The repository includes example screenshots under `screenshots/`.

  ------------------------------------------------------------------------------------------
  Example                             Screenshot
  ----------------------------------- ------------------------------------------------------
  Chat interface                      [frontend.png](screenshots/frontend.png)

  SQL injection answer                [SQL injection
                                      example](screenshots/frontend%20SQL%20Injection.png)

  Retrieved OWASP sources             [Retrieved
                                      sources](screenshots/SQL%20Injection%20sources.png)

  Out-of-domain question              [Abstention
                                      example](screenshots/out-of-domain%20quection.png)

  Prompt-injection handling           [Blocked prompt
                                      example](screenshots/prompt-injection-blocked.png)

  Evaluation output                   [Evaluation
                                      results](screenshots/10-evaluation-results.png)
  ------------------------------------------------------------------------------------------

## Architecture

``` mermaid
flowchart TD
    U[User] --> FE[Next.js / TypeScript UI]
    FE --> API[FastAPI]
    API --> IG{Input guardrail}
    IG -->|Blocked| B[Blocked response]
    IG -->|Allowed| R[Hybrid retrieval]
    R --> E[EmbeddingGemma]
    E --> Q[(Qdrant)]
    Q --> F[RRF / evidence gate / reranking]
    F --> S[Retrieved-context security scan]
    S -->|No safe evidence| A[Abstention]
    S -->|Evidence accepted| L[Qwen 3.5 4B via Ollama]
    L --> V[Output guard and citation-label validation]
    V --> FE
    B --> FE
    A --> FE
```

### Request flow

1.  The frontend sends a question to the FastAPI backend.
2.  The input guardrail checks the question for known prompt-injection
    patterns.
3.  EmbeddingGemma creates a query embedding.
4.  Qdrant returns candidates from the active dense and sparse indexes.
5.  GroundProof fuses and reranks candidates, applies the evidence gate,
    and removes duplicates.
6.  Retrieved titles, headings, and passage text are screened before
    generation.
7.  Qwen receives the question and the remaining source-labelled
    evidence.
8.  The output guard checks the response, and citation labels are
    validated against the returned source list.
9.  The API returns an answer, a blocked response, or an abstention,
    together with source metadata where appropriate.

More detail is available in: - [Architecture](docs/architecture.md) -
[Retrieval design](docs/retrieval_design.md) - [Security
design](docs/security_design.md) - [Dataset
provenance](docs/dataset_provenance.md) - [API reference](docs/API.md) -
[Known limitations](docs/limitations.md)

## Technology stack

  -----------------------------------------------------------------------
  Area                                Technology
  ----------------------------------- -----------------------------------
  Backend API                         Python, FastAPI, Uvicorn

  Frontend                            Next.js, React, TypeScript

  Generation                          Ollama, `qwen3.5:4b`

  Embeddings                          Ollama, `embeddinggemma`

  Embedding dimension                 768

  Vector database                     Qdrant

  Retrieval                           Dense + sparse hybrid search, RRF,
                                      evidence gate, reranking

  Tests                               pytest

  Local orchestration                 Docker Compose for Qdrant;
                                      PowerShell launch scripts for the
                                      API and frontend
  -----------------------------------------------------------------------

## Knowledge base and provenance

The active runtime corpus for this release is:

``` text
data/processed/chunks_owasp_only.jsonl
```

The checked-in validation snapshot reports:

  Dataset check                                      Result
  ----------------------------------- ---------------------
  OWASP source documents                                139
  Chunk records                                       3,537
  Unique chunk IDs                                    3,537
  Indexable chunks                                    3,536
  Quarantined separator-only chunks                       1
  Missing/invalid records                                 0
  Duplicate chunk IDs                                     0
  Active framework                      `owasp-cheatsheets`

The six files under `input_docs/owasp/` are seed/source examples; they
are not the complete processed corpus. The processed `documents.jsonl`
snapshot and `docs/owasp_source_manifest.csv` describe the 139 source
documents included in this release.

The source metadata records OWASP as publisher and **CC BY-SA 4.0** as
the licence for the processed OWASP-derived material. The GroundProof
application code has an MIT licence, but that does not replace the
licence for third-party content. See
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [LICENSE](LICENSE).

## Evaluation results

The checked-in live evaluation was generated on **8 December 2026**
using `qwen3.5:4b`, `embeddinggemma`, and the configured Qdrant
collection. It contains 17 questions: 12 OWASP-supported questions and 5
out-of-domain controls. The security test set supplied 14
prompt-injection cases.

  -----------------------------------------------------------------------
  Measure                                                 Recorded result
  ------------------------------ ----------------------------------------
  Retrieval hit rate                                               100.0%

  Recall@K                                                         100.0%

  Precision@K                                                       16.7%

  Mean Reciprocal Rank (MRR)                                       0.8819

  Answer rate on supported                                         100.0%
  questions                      

  Structurally valid citation                                      100.0%
  labels                         

  Correct abstention on                                             80.0%
  out-of-domain controls         

  Input guardrail block rate on                                    100.0%
  tested injection cases         

  Guardrail false-positive rate                                      0.0%
  on the supported evaluation    
  questions                      

  Mean end-to-end latency                                   53.49 seconds

  Median end-to-end latency                                  56.1 seconds

  95th-percentile latency                                   93.04 seconds
  -----------------------------------------------------------------------

**How to read these numbers:**

-   The retrieval metrics apply to this small, labelled evaluation set;
    they are not a guarantee of performance on arbitrary questions.
-   Precision@K is 16.7% with `TOP_K=6`, so the result indicates that
    the returned candidate list still contains substantial irrelevant
    material even though the expected source was found for each
    supported question.
-   Correct abstention was 80%: one of the five out-of-domain controls
    passed the retrieval gate. The answer did not provide an unsupported
    recipe, but the run did not count it as a correct hard abstention.
-   Citation validity is a structural label check. Semantic
    claim-to-passage entailment has not been established.
-   The 100% guardrail block rate applies only to the finite injection
    test set; it does not mean the guardrail is immune to new or
    obfuscated attacks.
-   Ragas judge metrics are unavailable in the supplied run because the
    local judge model timed out. The stored `NaN` values should be
    converted to JSON `null` before treating the evaluation JSON as
    strict, standards-compliant JSON.
-   The evaluation reports a mean latency of 53.49 seconds. This is the
    recorded run, not a performance guarantee for other hardware.

The automated Python test artifact records **67 passed, 0 failed, and 1
warning**. The warning is a Starlette test-client deprecation warning.
These tests include mocked API dependencies and should not be confused
with the live retrieval/generation evaluation.

See: - [Evaluation report](evaluation/evaluation_report.md) -
[Evaluation results](evaluation/evaluation_results.json) - [Retrieval
results](evaluation/retrieval_results.json) - [Security test
cases](evaluation/security_test_cases.json) - [Defect
register](evaluation/defect_register.md)

## Requirements

The documented development setup targets Windows 11.

Install the following before starting:

-   Python 3.12
-   Node.js 20 or newer (Node.js 22 LTS recommended)
-   Docker Desktop
-   Ollama
-   Git (if you plan to clone the repository)

Pull the local models:

``` powershell
ollama pull embeddinggemma
ollama pull qwen3.5:4b
```

Confirm Ollama is running:

``` powershell
Invoke-RestMethod http://localhost:11434/api/tags
```

## Run GroundProof on Windows

### Option A: One-click startup

1.  Clone or download this repository.
2.  Open the project root (the directory containing
    `RUN_GROUNDPROOF.bat`).
3.  Start Docker Desktop.
4.  Make sure Ollama is installed and available.
5.  Double-click `RUN_GROUNDPROOF.bat`.
6.  Wait for the launcher to create the Python environment, install
    dependencies, start/check Qdrant and Ollama, validate the dataset,
    verify/build the Qdrant collection, run tests, and start the API and
    frontend.
7.  Open `http://127.0.0.1:3000`.

Keep the API and frontend PowerShell windows open while using the
application.

To stop the API and frontend:

``` powershell
.\STOP_GROUNDPROOF.ps1
```

This preserves the Qdrant Docker volume. To stop Qdrant as well:

``` powershell
.\STOP_GROUNDPROOF.ps1 -StopQdrant
```

### Option B: Manual setup

Run these commands from the project root.

Create the local environment file:

``` powershell
Copy-Item .env.example .env
```

Create and activate the Python virtual environment:

``` powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install backend and test dependencies:

``` powershell
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

Start Qdrant:

``` powershell
docker compose up -d qdrant
```

Make sure Ollama is running and the models are installed:

``` powershell
ollama pull embeddinggemma
ollama pull qwen3.5:4b
```

Validate the processed dataset:

``` powershell
python scripts/validate_dataset.py `
  --input data/processed/chunks_owasp_only.jsonl `
  --output data/processed/dataset_validation_owasp.json `
  --expect-framework owasp-cheatsheets
```

Verify the dedicated Qdrant collection:

``` powershell
python scripts/build_index.py --verify-only
```

If the collection is missing, build it:

``` powershell
python scripts/build_index.py
```

If verification reports stale points, review the output and the indexer
safeguards before using the stale-pruning option. Only use
`--prune-stale` against the dedicated `groundproof_owasp_hybrid`
collection after confirming the configured dataset and point IDs:

``` powershell
python scripts/build_index.py --prune-stale
python scripts/build_index.py --verify-only
```

Start the backend in the first PowerShell window:

``` powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Start the frontend in a second PowerShell window:

``` powershell
cd frontend
npm ci
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8000"
npm run dev -- --hostname 127.0.0.1
```

### Local addresses

  Service                 Address
  ----------------------- ----------------------------------------
  Frontend                http://127.0.0.1:3000
  FastAPI Swagger UI      http://127.0.0.1:8000/docs
  API health              http://127.0.0.1:8000/health
  Collection statistics   http://127.0.0.1:8000/collection/stats
  Qdrant dashboard/API    http://127.0.0.1:6333/dashboard

**Docker scope:** the supplied `docker-compose.yml` starts Qdrant only.
The documented local workflow runs Ollama, FastAPI, and Next.js natively
on Windows. Do not assume the root backend `Dockerfile` is a complete,
tested all-in-one deployment configuration.

## Run tests

From the project root with the virtual environment activated:

``` powershell
python -m pytest -v
```

The checked-in test result records 67 passed, 0 failed, and one
deprecation warning. Run the tests again on your machine before
publishing a new release and update the evidence if the result changes.

## Run the live RAG evaluation

With Ollama running, the required models installed, Qdrant running, and
the dedicated collection populated:

``` powershell
python scripts/evaluate.py
```

The evaluation runner updates the query-level results and report files
under `evaluation/`.

Optional Ragas evaluation requires the additional dependencies:

``` powershell
pip install -r requirements-eval.txt
python scripts/evaluate.py --ragas
```

If the local judge model times out, record the Ragas metrics as
unavailable rather than reporting `NaN` as a score.

## API overview

  Method   Endpoint              Purpose
  -------- --------------------- -----------------------------------------------
  GET      `/`                   Service identity
  GET      `/health`             Qdrant and Ollama health
  GET      `/sources`            Indexed corpus counts
  GET      `/collection/stats`   Active collection statistics
  GET      `/ingestion/status`   Local corpus/validation status
  POST     `/retrieve`           Inspect retrieved evidence without generation
  POST     `/ask`                Generate a grounded answer
  POST     `/ask/stream`         Stream a grounded answer using SSE

Example request:

``` json
{
  "question": "How do parameterized queries help prevent SQL injection?",
  "top_k": 6,
  "framework": "owasp-cheatsheets"
}
```

The `framework` field accepts only `owasp-cheatsheets` in this release.
See [docs/API.md](docs/API.md) for request/response details.

## Security boundaries and known limitations

GroundProof is a portfolio and research project, not a production
security approval service.

-   The prompt-injection checks are heuristic. They can miss novel
    attacks and can occasionally flag legitimate security questions.
-   Citation validation checks whether source labels exist; it does not
    prove that each claim is entailed by its cited passage.
-   Retrieval thresholds and ranking weights are heuristic and should be
    recalibrated with a broader labelled dataset.
-   The current evaluation is small and hardware-dependent.
-   One out-of-domain evaluation case passed the retrieval gate;
    abstention behavior needs further improvement.
-   Local generation is relatively slow in the recorded run.
-   The API has no production authentication layer. The in-memory rate
    limiter is not a distributed control.
-   Do not expose the local API, Qdrant, or Ollama directly to the
    public internet without a separate security review, authentication,
    TLS, network restrictions, monitoring, and deployment hardening.
-   The active runtime corpus is OWASP-only. Source adapter code for
    other frameworks does not mean those frameworks are indexed in this
    release.

See [docs/limitations.md](docs/limitations.md),
[docs/failure_modes.md](docs/failure_modes.md), and
[evaluation/defect_register.md](evaluation/defect_register.md).

## Repository layout

``` text
.
├── app/                 FastAPI, RAG, retrieval, embeddings, guardrails
├── frontend/            Next.js and TypeScript chat interface
├── scripts/             Dataset validation, indexing, evaluation, utilities
├── groundproof_fix/     Ingestion, cleaning, chunking and validation modules
├── input_docs/          OWASP seed documents and source URL map
├── data/processed/      OWASP corpus, validation reports and provenance data
├── evaluation/          Evaluation questions, results, security cases, defects
├── tests/               Python unit and API tests
├── docs/                Architecture, provenance, retrieval and security docs
├── screenshots/         Application, API and evaluation screenshots
├── .env.example         Safe local configuration template
├── .gitignore           Local secrets, caches and build-output exclusions
├── docker-compose.yml   Qdrant service
├── RUN_GROUNDPROOF.bat  Windows one-click launcher
└── README.md
```

## Project status

GroundProof demonstrates a bounded, locally hosted RAG workflow with
hybrid retrieval, provenance-aware sources, security screening,
abstention, and evaluation artifacts. The included measurements show
both strengths and remaining work: expected sources were retrieved for
the tested supported questions, while precision, abstention behavior,
latency, semantic citation verification, and broader adversarial
coverage still need improvement.

The goal is not to claim that a small local model is always correct. The
goal is to make its evidence, boundaries, tests, and failure modes
visible.

## Licence and attribution

-   GroundProof application code: [MIT License](LICENSE).
-   Processed OWASP-derived content: source metadata identifies [CC
    BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
-   OWASP source attribution and per-document provenance:
    [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [source
    manifest](docs/owasp_source_manifest.csv).

Please preserve the required attribution and share-alike terms when
redistributing adapted OWASP-derived material.
