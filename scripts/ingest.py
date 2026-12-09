"""Download and normalize the OWASP Cheat Sheet Series into documents.jsonl.

    python scripts/ingest.py
    python scripts/ingest.py --only owasp
    python scripts/ingest.py --list
A source that fails is reported and skipped; the run fails only if nothing was ingested.
Before redistributing generated data, check each source's licence (see README).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Callable, Iterator

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import DOCUMENTS_FILE, RAW_DIR  # noqa: E402
from scripts.sources import owasp  # noqa: E402


SOURCES: dict[str, Callable[[], Iterator[dict]]] = {
    "owasp": owasp.cheatsheets,
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="*", choices=SOURCES, default=["owasp"], help="OWASP Cheat Sheets only")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    if args.list:
        print("\n".join(SOURCES))
        return

    docs: list[dict] = []
    seen: set[str] = set()
    for name in args.only:
        print(f"\n== {name} ==")
        count = 0
        try:
            for doc in SOURCES[name]():
                if doc["source_id"] in seen:
                    continue
                seen.add(doc["source_id"])
                docs.append(doc)
                count += 1
        except Exception as exc:  # noqa: BLE001
            print(f"  ! {name} failed: {exc}")
        print(f"  {count} documents")

    if not docs:
        raise SystemExit("No documents ingested.")
    DOCUMENTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = DOCUMENTS_FILE.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for d in docs:
            fh.write(json.dumps(d, ensure_ascii=False) + "\n")
    tmp.replace(DOCUMENTS_FILE)
    print(f"\nWrote {len(docs)} documents → {DOCUMENTS_FILE}")


if __name__ == "__main__":
    main()
