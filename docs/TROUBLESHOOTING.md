# Troubleshooting

## `/retrieve` returns HTTP 422

Check the request body. The only supported framework is:

```json
"framework": "owasp-cheatsheets"
```

You may omit `framework`; the API defaults to OWASP Cheat Sheets. Do not use `"string"`, `"cwe"` or `null`.

## `/retrieve` returns HTTP 503

Inspect the API PowerShell window for the underlying exception. Then check:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health | ConvertTo-Json -Depth 10
Invoke-RestMethod http://127.0.0.1:6333/collections
Invoke-RestMethod http://127.0.0.1:11434/api/tags
```

Confirm that `.env` points to:
- `CHUNKS_FILE=data/processed/chunks_owasp_only.jsonl`
- `COLLECTION_NAME=groundproof_owasp_hybrid`
- `VECTOR_SIZE=768`
- `EMBEDDING_MODEL=embeddinggemma`
- `GENERATION_MODEL=qwen3.5:4b`

## Qdrant collection not found or schema mismatch

Run:

```powershell
docker compose up -d qdrant
python scripts/build_index.py --verify-only
```

If the dedicated OWASP collection is missing or out of sync:

```powershell
python scripts/build_index.py --prune-stale
python scripts/build_index.py --verify-only
```

Do not point the OWASP runtime at the historical `groundproof_hybrid` or `groundproof_chunks` collections.

## Embedding dimension mismatch

Run `ollama list` and confirm `embeddinggemma` is installed. The indexer probes the live dimension and expects 768. Do not change `VECTOR_SIZE` merely to silence an error; use a consistent model and rebuild the dedicated collection.

## Ollama connection refused

Check Ollama:

```powershell
Invoke-RestMethod http://127.0.0.1:11434/api/tags
```

If unavailable:

```powershell
ollama serve
```

Confirm both `embeddinggemma` and `qwen3.5:4b` are installed.

## Frontend cannot reach API

Ensure the API runs on port 8000 and the frontend uses:

```powershell
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8000"
```

CORS defaults include localhost and 127.0.0.1 on port 3000.

## Port 8000 or 3000 is already occupied

Close the old GroundProof API/frontend terminals or run:

```powershell
.\STOP_GROUNDPROOF.ps1
```

## Dataset validation fails

Use the OWASP-only corpus path:

```powershell
python scripts/validate_dataset.py --input data/processed/chunks_owasp_only.jsonl --output data/processed/dataset_validation_owasp.json --expect-framework owasp-cheatsheets
```

The indexer intentionally rejects mixed-framework input.
