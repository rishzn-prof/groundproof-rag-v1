"""Validate chunk structure and report short-content warnings without discarding records."""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import CHUNKS_FILE, PROCESSED_DIR  # noqa: E402
from scripts.dataset_schema import canonicalize_chunk  # noqa: E402


def main() -> None:
    seen: set[str] = set()
    frameworks: collections.Counter[str] = collections.Counter()
    warnings: list[str] = []
    errors: list[str] = []
    rejected: list[str] = []
    total = 0

    with CHUNKS_FILE.open("r", encoding="utf-8-sig") as fh:
        for line_no, line in enumerate(fh, start=1):
            if not line.strip():
                continue
            total += 1
            try:
                row = canonicalize_chunk(json.loads(line), line_number=line_no)
            except (json.JSONDecodeError, ValueError) as exc:
                errors.append(str(exc))
                continue

            cid = row["chunk_id"]
            if cid in seen:
                errors.append(f"line {line_no}: duplicate chunk_id {cid}")
            seen.add(cid)
            frameworks[row["framework"]] += 1

            text = row["text"].strip()
            if not text:
                errors.append(f"{cid}: empty text")
            elif re.fullmatch(r"[-*_|\s]{3,}", text):
                rejected.append(f"{cid}: separator-only content")
            elif len(text) < 40:
                # Concise security examples are retained but surfaced for review.
                warnings.append(f"{cid}: short chunk ({len(text)} chars): {text[:100]!r}")

    report = {
        "total_chunks": total,
        "unique_chunk_ids": len(seen),
        "framework_counts": dict(frameworks),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "rejected_count": len(rejected),
        "rejected_chunks": rejected[:100],
        "errors": errors[:100],
        "short_chunk_warnings": warnings[:100],
        "passed": bool(total) and not errors and len(seen) == total,
    }
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    (PROCESSED_DIR / "chunk_quality_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8"
    )
    print(f"{total} chunks; unique IDs: {len(seen)}; by framework: {dict(frameworks)}")
    print(f"Structural errors: {len(errors)}; quarantined non-content chunks: {len(rejected)}; short-content warnings: {len(warnings)}")
    if errors:
        print("\\n".join(errors[:30]))
        raise SystemExit(f"Chunk validation failed with {len(errors)} structural error(s).")
    if rejected:
        print("Non-content chunks are quarantined for indexing; originals remain in the OWASP source JSONL.")
    print("Chunk structural validation passed. Short chunks were retained and reported.")


if __name__ == "__main__":
    main()
