"""End to end: ingest -> learn/clean -> chunk -> validate -> (gated) embed."""
import argparse
import json
import os
import sys

from .chunking import chunk_markdown
from .cleaning import clean_text, learn_boilerplate, load_boilerplate_file
from .config import Config
from .cwe import chunk_cwe_record, detect_cwe_id, records_from_json
from .embed import embed_validated, get_embedder
from .ingest import load_documents
from .validate import format_report, validate_all


def run_pipeline(input_dir, output_dir, *, framework="unspecified", base_url="",
                 sources_json=None, cwe_json=None, boilerplate_file=None,
                 embed=None, cfg=None):
    cfg = cfg or Config()
    os.makedirs(output_dir, exist_ok=True)
    extra = load_boilerplate_file(boilerplate_file) if boilerplate_file else frozenset()

    docs = load_documents(input_dir, base_url, framework, sources_json) if input_dir else []

    # 1. Report boilerplate candidates for human review (nothing removed automatically).
    cands = learn_boilerplate([d["text"] for d in docs])
    with open(os.path.join(output_dir, "boilerplate_candidates.tsv"), "w", encoding="utf-8") as f:
        for k, n, ex in cands:
            f.write(f"{n}\t{ex}\n")

    # 2. Clean + chunk.
    chunks = []
    for d in docs:
        cleaned = clean_text(d["text"], extra)
        chunks += chunk_markdown(
            cleaned, doc_title=d["title"], source_url=d["url"], framework=d["framework"],
            cfg=cfg, cwe_id=detect_cwe_id(d["title"], d["url"]),
            extra={"path": d["path"]})
    if cwe_json:
        for rec in records_from_json(cwe_json):
            chunks += chunk_cwe_record(rec, cfg, extra)

    # 3. Validate and quarantine.
    report = validate_all(chunks, cfg, extra)
    good = [c for c in chunks if c.tier != "reject"]
    bad = [c for c in chunks if c.tier == "reject"]
    _dump(os.path.join(output_dir, "chunks.jsonl"), good)
    _dump(os.path.join(output_dir, "rejects.jsonl"), bad)
    with open(os.path.join(output_dir, "validation_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    with open(os.path.join(output_dir, "validation_report.txt"), "w", encoding="utf-8") as f:
        f.write(format_report(report) + "\n")

    # 4. Embed only if validation passes the gate.
    report["embedded"] = False
    if embed:
        if report["reject_rate"] > cfg.max_reject_rate:
            report["embed_blocked"] = (f"reject rate {report['reject_rate']:.2%} exceeds "
                                       f"{cfg.max_reject_rate:.2%}; fix extraction first")
        else:
            vecs = embed_validated(good, get_embedder(embed))
            with open(os.path.join(output_dir, "embeddings.jsonl"), "w", encoding="utf-8") as f:
                for c, v in zip(good, vecs):
                    f.write(json.dumps({"id": c.id, "vector": v}) + "\n")
            report["embedded"] = True
    return report, good, bad


def _dump(path, chunks):
    with open(path, "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description="GroundProof ingestion pipeline (fixed)")
    ap.add_argument("--input", help="folder of .md/.txt/.html documents")
    ap.add_argument("--output", required=True)
    ap.add_argument("--framework", default="unspecified")
    ap.add_argument("--base-url", default="")
    ap.add_argument("--sources-json", help='optional {"relative/file.md": "https://..."} map')
    ap.add_argument("--cwe-json", help="CWE records as JSON")
    ap.add_argument("--boilerplate", help="reviewed boilerplate lines, one per line")
    ap.add_argument("--embed", help="'hashing' or 'st:<sentence-transformers model>'")
    ap.add_argument("--max-chars", type=int, default=Config.max_chars)
    ap.add_argument("--min-chars", type=int, default=Config.min_chars)
    ap.add_argument("--overlap", type=int, default=Config.overlap_chars)
    a = ap.parse_args(argv)
    if not (a.input or a.cwe_json):
        ap.error("give --input and/or --cwe-json")
    cfg = Config(max_chars=a.max_chars, min_chars=a.min_chars, overlap_chars=a.overlap)
    report, _, _ = run_pipeline(a.input, a.output, framework=a.framework, base_url=a.base_url,
                                sources_json=a.sources_json, cwe_json=a.cwe_json,
                                boilerplate_file=a.boilerplate, embed=a.embed, cfg=cfg)
    print(format_report(report))
    if report.get("embed_blocked"):
        print("\nEMBEDDING BLOCKED:", report["embed_blocked"])
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
