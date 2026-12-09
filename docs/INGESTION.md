# OWASP ingestion, validation, embedding and indexing

## Active corpus

The default source file is:

```text
data/processed/chunks_owasp_only.jsonl
```

Validated snapshot:
- 3,537 records
- 3,537 unique chunk IDs
- 139 source documents
- framework: `owasp-cheatsheets` only
- 3,536 indexable chunks
- 1 separator-only chunk quarantined

The historical mixed OWASP/CWE chunk snapshot is excluded from this OWASP-only release. `scripts/build_index.py` explicitly rejects records whose framework is not `owasp-cheatsheets`.

## Validate the OWASP corpus

```powershell
python scripts/validate_dataset.py --input data/processed/chunks_owasp_only.jsonl --output data/processed/dataset_validation_owasp.json --expect-framework owasp-cheatsheets
```

The report verifies required fields, unique chunk IDs, source counts, framework distribution and quarantine records.

## Verify an existing index

```powershell
python scripts/build_index.py --verify-only
```

This command does not embed or upload. It compares the deterministic expected Qdrant point IDs against the active collection and checks its named dense/sparse schema.

## Build or synchronize the index

```powershell
python scripts/build_index.py
```

The indexer:
1. Reads and canonicalizes the configured OWASP-only JSONL.
2. Rejects mixed-framework or malformed records.
3. Reuses cached EmbeddingGemma vectors keyed by model, dimension and prompt.
4. Probes the live Ollama model to verify the 768-dimensional output.
5. Creates `groundproof_owasp_hybrid` if missing.
6. Requires named `dense` and `sparse` vectors on an existing collection.
7. Uploads dense and sorted sparse vectors with deterministic point IDs.
8. Verifies the expected Qdrant point-ID set after upload.

To synchronize and remove extra points from this dedicated OWASP-only collection after all expected IDs are present:

```powershell
python scripts/build_index.py --prune-stale
```

The launcher uses this option only for the dedicated `groundproof_owasp_hybrid` collection. It does not delete `groundproof_hybrid` or `groundproof_chunks`.

Do not use `--recreate` unless you intentionally want to delete and recreate the dedicated collection after making a backup:

```powershell
python scripts/build_index.py --recreate --confirm-recreate
```

## Embedding cache

The cache is:

```text
data/processed/embedding_cache.jsonl
```

Entries are reused only when the model, dimension and document prompt match. The included cache contains valid 768-dimensional vectors for all 3,536 indexable OWASP chunks. The indexer still probes the live Ollama model before upload.

## Resource settings

The default configuration is conservative for a Windows workstation:

```env
EMBED_BATCH_SIZE=12
EMBED_WORKERS=1
QDRANT_UPLOAD_BATCH_SIZE=64
VECTOR_SIZE=768
```

If Ollama runs out of memory, reduce the batch size to 4 or 6 and retry. Do not change the vector dimension unless a live embedding probe confirms a different model output and the collection is rebuilt consistently.


## Refresh from OWASP upstream sources

The included preprocessed corpus is used by the normal launcher; downloading again is not required.

To refresh the upstream OWASP Cheat Sheet Series and rebuild the OWASP-only index:

```powershell
python scripts/pipeline.py
```

The pipeline downloads only OWASP Cheat Sheets, chunks them into `chunks_owasp_only.jsonl`, validates the framework boundary, and synchronizes the dedicated collection. If reusing `documents.jsonl` without downloading:

```powershell
python scripts/pipeline.py --skip-ingest
```

The skip-ingest path still rejects documents containing non-OWASP frameworks.
