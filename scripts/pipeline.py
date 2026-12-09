"""Refresh the OWASP Cheat Sheets corpus and build the dedicated hybrid index.

Run from the project root:
    python scripts/pipeline.py
    python scripts/pipeline.py --skip-ingest
    python scripts/pipeline.py --prune-stale
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*args: str) -> None:
    print(f"\n$ python {' '.join(args)}")
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-ingest", action="store_true", help="reuse existing normalized OWASP documents.jsonl")
    parser.add_argument("--prune-stale", action="store_true", help="remove stale points from the dedicated OWASP collection")
    args = parser.parse_args()

    if not args.skip_ingest:
        run("scripts/ingest.py", "--only", "owasp")

    run("scripts/chunking.py")
    run("scripts/validate_chunks.py")
    run(
        "scripts/validate_dataset.py",
        "--input", "data/processed/chunks_owasp_only.jsonl",
        "--output", "data/processed/dataset_validation_owasp.json",
        "--expect-framework", "owasp-cheatsheets",
    )

    index_args = ["scripts/build_index.py"]
    if args.prune_stale:
        index_args.append("--prune-stale")
    run(*index_args)


if __name__ == "__main__":
    main()
