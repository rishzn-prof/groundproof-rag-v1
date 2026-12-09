"""Validate the processed GroundProof chunk corpus without modifying it."""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.dataset_schema import canonicalize_chunk, rejection_reason  # noqa: E402


def validate(path: Path) -> dict:
    total = 0
    seen: set[str] = set()
    duplicates: list[str] = []
    frameworks: collections.Counter[str] = collections.Counter()
    doc_types: collections.Counter[str] = collections.Counter()
    source_ids: set[str] = set()
    errors: list[str] = []
    rejected: list[dict[str, str]] = []
    id_lengths: collections.Counter[int] = collections.Counter()

    with path.open("r", encoding="utf-8-sig") as fh:
        for line_no, raw in enumerate(fh, start=1):
            if not raw.strip():
                continue
            total += 1
            try:
                row = canonicalize_chunk(json.loads(raw), line_number=line_no)
            except (json.JSONDecodeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            cid = row["chunk_id"]
            if cid in seen:
                duplicates.append(cid)
            seen.add(cid)
            id_lengths[len(cid)] += 1
            frameworks[row["framework"]] += 1
            doc_types[row.get("doc_type", "unknown")] += 1
            source_ids.add(row["source_id"])
            reason = rejection_reason(row)
            if reason:
                rejected.append({"chunk_id": cid, "reason": reason})

    return {
        "file": str(path),
        "total_chunks": total,
        "valid_unique_chunk_ids": len(seen),
        "missing_or_invalid_records": len(errors),
        "duplicate_chunk_ids": len(duplicates),
        "unique_source_documents": len(source_ids),
        "indexable_chunks": len(seen) - len(rejected),
        "quarantined_chunks": len(rejected),
        "quarantine_examples": rejected[:50],
        "by_framework": dict(frameworks),
        "by_doc_type": dict(doc_types),
        "chunk_id_lengths": dict(id_lengths),
        "errors": errors[:50],
        "duplicate_examples": duplicates[:20],
        "passed": bool(total) and not errors and not duplicates and len(seen) == total,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/processed/chunks_owasp_only.jsonl")
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed/dataset_validation_owasp.json")
    parser.add_argument("--expect-total", type=int, default=None)
    parser.add_argument("--expect-framework", type=str, default="owasp-cheatsheets")
    args = parser.parse_args()

    report = validate(args.input)
    if args.expect_total is not None and report["total_chunks"] != args.expect_total:
        report["passed"] = False
        report["expected_total"] = args.expect_total
    if args.expect_framework is not None:
        unexpected = sorted(set(report["by_framework"]) - {args.expect_framework})
        missing = args.expect_framework not in report["by_framework"]
        report["unexpected_frameworks"] = unexpected
        report["expected_framework"] = args.expect_framework
        if unexpected or missing:
            report["passed"] = False

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
