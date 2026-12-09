"""Interactive OWASP-only retrieval inspector using the production hybrid pipeline."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import COLLECTION_NAME, INDEXED_FRAMEWORK, RELEVANCE_THRESHOLD, TOP_K
from app.retrieval import retrieve


def inspect(question: str, top_k: int, threshold: float) -> None:
    result = retrieve(
        question,
        top_k=top_k,
        threshold=threshold,
        framework=INDEXED_FRAMEWORK,
    )
    print("\n" + "=" * 88)
    print("GROUNDPROOF OWASP HYBRID RETRIEVAL")
    print("=" * 88)
    print(f"Collection: {COLLECTION_NAME}")
    print(f"Framework:  {INDEXED_FRAMEWORK}")
    print(f"Question:   {question}")
    print(f"Results:    {len(result['chunks'])}")
    if result.get("missing_identifiers"):
        print("Missing exact identifiers:", ", ".join(result["missing_identifiers"]))

    for rank, chunk in enumerate(result["chunks"], start=1):
        print("\n" + "-" * 88)
        print(f"Rank: {rank}")
        print(f"Title: {chunk.get('title')}")
        print(f"Section: {chunk.get('section_heading')}")
        print(f"Dense: {chunk.get('dense_score')}")
        print(f"Fusion: {chunk.get('fusion_score')}")
        print(f"Keyword overlap: {chunk.get('keyword_overlap')}")
        print(f"Heading overlap: {chunk.get('heading_overlap')}")
        print(f"Rerank: {chunk.get('rerank_score')}")
        print(f"URL: {chunk.get('deep_link') or chunk.get('url')}")
        print("Evidence:")
        print((chunk.get("text") or "")[:1800])

    if not result["chunks"]:
        print("\nNo sufficiently relevant OWASP evidence was retrieved.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", help="Run one retrieval query and exit.")
    parser.add_argument("--top-k", type=int, default=TOP_K)
    parser.add_argument("--threshold", type=float, default=RELEVANCE_THRESHOLD)
    args = parser.parse_args()

    if not 1 <= args.top_k <= 15:
        parser.error("--top-k must be between 1 and 15.")
    if not -1 <= args.threshold <= 1:
        parser.error("--threshold must be between -1 and 1.")

    if args.query:
        inspect(args.query, args.top_k, args.threshold)
        return 0

    print("GroundProof OWASP Hybrid Search")
    print("Type 'exit' or 'quit' to stop.")
    while True:
        try:
            question = input("\nGroundProof Question > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if question.lower() in {"exit", "quit"}:
            break
        if not question:
            continue
        try:
            inspect(question, args.top_k, args.threshold)
        except Exception as exc:  # noqa: BLE001
            print(f"Retrieval failed: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
