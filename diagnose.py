"""Run on an EXISTING chunks.jsonl to find out why chunks are short.

  python diagnose.py chunks.jsonl --text-field text --source-field source_url
"""
import argparse
import json
import re
from collections import Counter

ap = argparse.ArgumentParser()
ap.add_argument("path")
ap.add_argument("--text-field", default="text")
ap.add_argument("--source-field", default="source_url")
ap.add_argument("--max-len", type=int, default=50)
a = ap.parse_args()

rows = [json.loads(l) for l in open(a.path, encoding="utf-8") if l.strip()]
short = [r for r in rows if len(str(r.get(a.text_field, "")).strip()) < a.max_len]
print(f"{len(short)} short chunks of {len(rows)}\n")
print("Most common exact texts:")
for t, n in Counter(str(r[a.text_field]).strip() for r in short).most_common(15):
    print(f"{n:5d}  {t!r}")
print("\nMost common templates (digits masked):")
for t, n in Counter(re.sub(r"\d+", "#", str(r[a.text_field]).strip()) for r in short).most_common(15):
    print(f"{n:5d}  {t!r}")
print("\nTop sources:")
for s, n in Counter(r.get(a.source_field, "unknown") for r in short).most_common(10):
    print(f"{n:5d}  {s}")
