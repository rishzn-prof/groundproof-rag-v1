# GroundProof Dataset Provenance

## 1. Scope and corpus boundary

The active GroundProof runtime corpus in this archive is restricted to the OWASP Cheat Sheet Series. Every record in the supplied processed document snapshot is tagged with:

- `framework`: `owasp-cheatsheets`
- `doc_type`: `owasp_cheatsheet`
- `publisher`: `OWASP`
- `license`: `CC BY-SA 4.0`

No CWE framework records are present in the active `data/processed/chunks_owasp_only.jsonl` dataset snapshot. The application configuration and index builder also enforce the OWASP framework boundary.

**Important scope distinction:** `input_docs/owasp/sources.json` is a six-document seed URL map. The processed release corpus is broader: the supplied `documents.jsonl` contains 139 OWASP Cheat Sheet documents. The active corpus is therefore OWASP-only, but it is not limited to those six seed documents.

## 2. Snapshot statistics

Validation artifacts supplied in `data/processed/` report:

| Measure | Result |
|---|---:|
| Processed source documents | 139 |
| Chunk records | 3,537 |
| Unique chunk IDs | 3,537 |
| Frameworks present | `owasp-cheatsheets` only |
| Missing/invalid schema records | 0 |
| Duplicate chunk IDs | 0 |
| Indexable chunks | 3,536 |
| Quarantined chunks | 1 |
| Quarantine reason | Separator-only content (`---`) |
| Dataset validation | Passed |

The separator-only chunk is retained in the source JSONL for auditability and excluded from indexing. The quality report also contains four short-chunk warnings. Those warnings are documented for review; they are not schema errors.

## 3. Source provenance fields

Each document record in `data/processed/documents.jsonl` includes:

- `source_id`
- `title`
- `url`
- `publisher`
- `license`
- `framework`
- `doc_type`
- `retrieved_at`
- `text`

Chunk records retain document URL, title, publisher, licence, retrieval timestamp, framework, chunk ID, section heading, and chunk text.

## 4. Source retrieval snapshot

All 139 processed documents in the supplied snapshot have a recorded retrieval date of **2026-12-05**. The metadata identifies OWASP as publisher and CC BY-SA 4.0 as licence for all 139 records.

The complete source-by-source inventory is included in:

[`owasp_source_manifest.csv`](owasp_source_manifest.csv)

That manifest is generated from the actual `documents.jsonl` records in this archive; it is not a hand-written illustrative list.

## 5. Original seed URL map

The input seed list contains these six foundational OWASP Cheat Sheets:

| Source | URL |
|---|---|
| SQL Injection Prevention | https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html |
| Query Parameterization | https://cheatsheetseries.owasp.org/cheatsheets/Query_Parameterization_Cheat_Sheet.html |
| Input Validation | https://cheatsheetseries.owasp.org/cheatsheets/Input_Validation_Cheat_Sheet.html |
| Cross-Site Scripting Prevention | https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html |
| Authentication | https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html |
| Authorization | https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html |

The full 139-document snapshot manifest takes precedence for identifying the documents actually present in the processed corpus.

## 6. Licence and attribution

The processed source metadata records `CC BY-SA 4.0` for OWASP source material. Retain OWASP attribution and the applicable share-alike terms for redistributed adapted source material. The repository's MIT licence applies to the GroundProof code; it does not replace the licence attached to the OWASP content.

The OWASP Cheat Sheet Series is maintained upstream. Re-ingest from official source URLs when refreshing the corpus, and update the manifest and retrieval date after each refresh. Do not imply that this snapshot is always current.

## 7. Re-validation

From the project root:

```powershell
python scripts/validate_dataset.py `
  --input data/processed/chunks_owasp_only.jsonl `
  --output data/processed/dataset_validation_owasp.json `
  --expect-framework owasp-cheatsheets
```

The indexer independently rejects mixed-framework records:

```powershell
python scripts/build_index.py --verify-only
```

If the dedicated index is missing or out of sync, follow [INGESTION.md](INGESTION.md). Do not point the runtime to historical mixed-corpus collections.

## 8. Reproducibility notes

- The corpus snapshot and embedding cache are included in this project archive.
- `data/processed/embedding_cache.jsonl` is reusable only when its cache keys match model, dimension and document-prompt settings.
- The indexer performs a live embedding-dimension probe before indexing.
- Rebuilding requires the local Ollama service and Qdrant.
