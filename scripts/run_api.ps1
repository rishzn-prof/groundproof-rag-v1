$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root
$env:CHUNKS_FILE = "data/processed/chunks_owasp_only.jsonl"
$env:COLLECTION_NAME = "groundproof_owasp_hybrid"
$env:PYTHONUTF8 = "1"
& .\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
