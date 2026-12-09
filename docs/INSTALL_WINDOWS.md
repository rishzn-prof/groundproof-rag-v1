# Windows 11 run guide

The easiest path is to extract the ZIP and double-click `RUN_GROUNDPROOF.bat`.

## Prerequisites

Install:
- Python 3.12 (with the Python launcher `py`)
- Node.js 20 or newer (Node.js 22 LTS recommended)
- Docker Desktop
- Ollama

Start Docker Desktop. The launcher starts Ollama if its local API is not already available and pulls `embeddinggemma` / `qwen3.5:4b` if missing.

## One-click run

1. Extract the archive to a writable folder.
2. Ensure Docker Desktop is running.
3. Double-click `RUN_GROUNDPROOF.bat`.
4. Wait while Python dependencies, Qdrant, Ollama models, the corpus validator, Qdrant index verification, tests and frontend dependencies are checked.
5. Open `http://127.0.0.1:3000`.

The launcher starts the API and frontend in separate PowerShell windows. Keep those windows open.

Stop the API/frontend using:

```powershell
.\STOP_GROUNDPROOF.ps1
```

This does not delete the Qdrant Docker volume. To stop Qdrant too, run:

```powershell
.\STOP_GROUNDPROOF.ps1 -StopQdrant
```

## Manual run

From the project root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
docker compose up -d qdrant
ollama pull embeddinggemma
ollama pull qwen3.5:4b
python scripts/validate_dataset.py --input data/processed/chunks_owasp_only.jsonl --output data/processed/dataset_validation_owasp.json --expect-framework owasp-cheatsheets
python scripts/build_index.py --verify-only
```

If verification says the collection is missing or out of sync:

```powershell
python scripts/build_index.py --prune-stale
python scripts/build_index.py --verify-only
```

Then start the API:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```powershell
cd frontend
npm install
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8000"
npm run dev -- --hostname 127.0.0.1
```

## Local URLs

- Frontend: http://127.0.0.1:3000
- API docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/health
- Collection statistics: http://127.0.0.1:8000/collection/stats

The default runtime is OWASP Cheat Sheets only. It uses `data/processed/chunks_owasp_only.jsonl` and the dedicated `groundproof_owasp_hybrid` Qdrant collection. Historical mixed-corpus collections are left untouched.
