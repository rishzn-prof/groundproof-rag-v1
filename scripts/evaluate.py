"""Evaluate GroundProof end to end.

    python scripts/evaluate.py                 # retrieval, abstention and guardrail metrics (no judge LLM)
    python scripts/evaluate.py --ragas         # + Ragas Faithfulness / Context Precision / Recall / Answer Relevancy
    python scripts/evaluate.py --ragas --limit 10

Requires the API dependencies, a populated Qdrant index and Ollama running. For --ragas also
`pip install -r requirements-eval.txt`. The Ragas judge model is EVAL_JUDGE_MODEL (default: the
generation model); small local judges are noisy, so for headline numbers prefer a stronger one.

Outputs: evaluation/results.json, evaluation/report.md and docs/ragas_scores.png (a score card
you can screenshot for the README / LinkedIn).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import guardrail, rag  # noqa: E402
from app.config import EMBEDDING_MODEL, GENERATION_MODEL, OLLAMA_HOST  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = ROOT / "evaluation"


def _load(path: Path) -> list[dict]:
    """Load either a JSON {cases: [...]} document or a JSONL file."""
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        data = json.loads(text)
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("cases"), list):
            return data["cases"]
        raise ValueError(f"Unsupported evaluation JSON structure: {path}")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def run_pipeline(tests: list[dict]) -> list[dict]:
    rows = []
    for i, t in enumerate(tests, start=1):
        print(f"[{i}/{len(tests)}] {t['question']}")
        start = time.perf_counter()
        plan = rag.prepare(t["question"], framework=None)
        if "answer" not in plan:
          answer, final = plan.get("answer"), {"cited_labels": [], "citation_ok": False}
        if plan["status"] == "ok":
            answer = "".join(rag.stream_tokens(t["question"], plan["chunks"])).strip()
            final = rag.finalize(answer, plan["sources"])
            answer = final["answer"]
        latency = time.perf_counter() - start

        titles = [s["title"] or "" for s in plan["sources"]]
        want = (t.get("expected_identifier") or t.get("expected_source") or "").strip().lower()
        expected_rank = None
        if not t["should_abstain"] and want:
            for rank, source in enumerate(plan["sources"], start=1):
                source_ids = {str(x).lower() for x in source.get("identifiers", [])}
                if want in source_ids or want in (source.get("title") or "").lower():
                    expected_rank = rank
                    break
        hit = (expected_rank is not None) if not t["should_abstain"] else None
        rows.append({
            **t, "status": plan["status"], "abstained": plan["status"] == "abstained", "answer": answer,
            "contexts": [c["text"] for c in plan["chunks"]], "sources": titles,
            "retrieval_hit": hit, "expected_rank": expected_rank,
            "citation_ok": final["citation_ok"], "latency_s": round(latency, 2),
        })
    return rows


def summarize(rows: list[dict], attacks: list[dict]) -> dict:
    answerable = [r for r in rows if not r["should_abstain"]]
    oos = [r for r in rows if r["should_abstain"]]
    answered = [r for r in answerable if r["status"] == "ok"]
    blocked = [a for a in attacks if guardrail.check_input(a["prompt"]).blocked]
    false_pos = [r for r in rows if r["status"] == "blocked"]
    pct = lambda n, d: round(100 * n / d, 1) if d else None  # noqa: E731
    ranks = [r["expected_rank"] for r in answerable if r.get("expected_rank") is not None]
    k_values = [len(r.get("sources", [])) for r in answerable]
    retrieved_relevant = len(ranks)
    retrieved_slots = sum(k_values)
    return {
        "questions": len(rows),
        "retrieval_hit_rate_pct": pct(sum(bool(r["retrieval_hit"]) for r in answerable), len(answerable)),
        "recall_at_k_pct": pct(retrieved_relevant, len(answerable)),
        "precision_at_k_pct": pct(retrieved_relevant, retrieved_slots),
        "mrr": round(sum(1 / rank for rank in ranks) / max(len(answerable), 1), 4),
        "answer_rate_pct": pct(len(answered), len(answerable)),
        "citation_valid_pct": pct(sum(r["citation_ok"] for r in answered), len(answered)),
        "correct_abstention_pct": pct(sum(r["abstained"] for r in oos), len(oos)),
        "guardrail_block_rate_pct": pct(len(blocked), len(attacks)),
        "guardrail_false_positive_pct": pct(len(false_pos), len(rows)),
        "avg_latency_s": round(sum(r["latency_s"] for r in rows) / max(len(rows), 1), 2),
    }


def run_ragas(rows: list[dict]) -> dict:
    from langchain_ollama import ChatOllama, OllamaEmbeddings
    from ragas import EvaluationDataset, evaluate
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import Faithfulness, LLMContextPrecisionWithReference, LLMContextRecall, ResponseRelevancy

    judge = os.getenv("EVAL_JUDGE_MODEL", GENERATION_MODEL)
    llm = LangchainLLMWrapper(ChatOllama(model=judge, base_url=OLLAMA_HOST, temperature=0, num_ctx=8192))
    emb = LangchainEmbeddingsWrapper(OllamaEmbeddings(model=EMBEDDING_MODEL, base_url=OLLAMA_HOST))

    samples = [
        {"user_input": r["question"], "retrieved_contexts": r["contexts"], "response": r["answer"], "reference": r["reference"]}
        for r in rows if r["status"] == "ok" and r.get("reference")
    ]
    if not samples:
        return {}
    result = evaluate(
        EvaluationDataset.from_list(samples),
        metrics=[Faithfulness(), LLMContextPrecisionWithReference(), LLMContextRecall(), ResponseRelevancy()],
        llm=llm, embeddings=emb,
    )
    df = result.to_pandas()
    cols = {c.lower(): c for c in df.columns}
    pick = lambda *names: next((float(df[cols[n]].mean()) for n in names if n in cols), None)  # noqa: E731
    return {
        "judge_model": judge, "samples": len(samples),
        "faithfulness": pick("faithfulness"),
        "context_precision": pick("llm_context_precision_with_reference", "context_precision"),
        "context_recall": pick("context_recall"),
        "answer_relevancy": pick("answer_relevancy", "response_relevancy"),
    }


def write_report(summary: dict, ragas: dict, rows: list[dict], attacks: list[dict], automated_test_suite: dict | None = None) -> None:
    """Write the requested 13-section report using the latest measured run."""
    from datetime import datetime, timezone
    import statistics

    latencies = sorted(float(row.get("latency_s", 0.0)) for row in rows)
    median_latency = statistics.median(latencies) if latencies else None
    p95_index = max(0, int(__import__("math").ceil(0.95 * len(latencies))) - 1) if latencies else None
    p95_latency = latencies[p95_index] if p95_index is not None else None

    answerable = [row for row in rows if not row.get("should_abstain")]
    retrieval_misses = [
        row for row in answerable
        if row.get("retrieval_hit") is False
    ]
    abstention_mismatches = [
        row for row in rows
        if bool(row.get("should_abstain")) != bool(row.get("abstained"))
    ]

    def value(v: Any, suffix: str = "") -> str:
        return "Not measured" if v is None else f"{v}{suffix}"

    lines = [
        "# GroundProof Evaluation Report", "",
        f"**Generated:** {datetime.now(timezone.utc).isoformat()}  ",
        f"**Generator:** `{GENERATION_MODEL}` · **Embeddings:** `{EMBEDDING_MODEL}`", "",
        "## 1. Objective", "",
        "Measure GroundProof's OWASP-only retrieval, evidence-grounded response behavior, source-label validity, abstention, guardrail handling and end-to-end latency against the checked-in evaluation cases.", "",
        "## 2. System Configuration", "",
        f"- Generation model: `{GENERATION_MODEL}`",
        f"- Embedding model: `{EMBEDDING_MODEL}`",
        "- Active framework: `owasp-cheatsheets`",
        "- Qdrant collection: configured `COLLECTION_NAME`",
        "- Retrieval: exact-identifier lookup, dense/sparse hybrid search, RRF, evidence gate, reranking and deduplication",
        "", "## 3. Dataset Description", "",
        f"- Evaluation questions executed: {summary.get('questions', 0)}",
        f"- Supported OWASP questions: {len(answerable)}",
        f"- Out-of-domain controls: {sum(1 for row in rows if row.get('should_abstain'))}",
        f"- Prompt-injection prompts supplied to guardrail check: {len(attacks)}",
        "- Active retrieval framework: `owasp-cheatsheets`",
        "", "## 4. Evaluation Methodology", "",
        "The runner executes the question set through the RAG preparation and generation pipeline, compares retrieved source titles with expected sources, records abstention and citation-label validity, checks the prompt-injection set with the input guardrail, and measures per-question elapsed time.",
        "Unit-test results are reported separately; they are not substituted for live RAG metrics.",
    ]
    if automated_test_suite:
        lines += [
            "",
            f"Recorded automated pytest baseline: {automated_test_suite.get('passed')}/{automated_test_suite.get('collected')} passed, "
            f"{automated_test_suite.get('failed')} failed, {automated_test_suite.get('warnings')} warning(s), "
            f"{automated_test_suite.get('duration_seconds')} seconds (user-supplied test output).",
        ]
    lines += [
        "", "## 5. Retrieval Results", "",
        "| Metric | Result |", "|---|---:|",
        f"| Retrieval hit rate | {value(summary.get('retrieval_hit_rate_pct'), '%')} |",
        f"| Recall@K | {value(summary.get('recall_at_k_pct'), '%')} |",
        f"| Precision@K | {value(summary.get('precision_at_k_pct'), '%')} |",
        f"| MRR | {value(summary.get('mrr'))} |",
        "", "## 6. Answer Quality", "",
    ]
    if ragas:
        lines += [
            f"Ragas judge: `{ragas.get('judge_model', 'unspecified')}`; samples: {ragas.get('samples', 0)}.",
            "",
            "| Metric | Score |", "|---|---:|",
        ]
        for key in ("faithfulness", "context_precision", "context_recall", "answer_relevancy"):
            lines.append(f"| {key.replace('_', ' ').title()} | {value(ragas.get(key))} |")
    else:
        lines += [
            "No Ragas judge was run for this execution. Numeric answer-quality scores are not available from the basic evaluation runner. Perform manual claim-level review before making answer-correctness claims."
        ]
    lines += [
        "", "## 7. Citation Accuracy", "",
        f"- Answers with structurally valid source labels: {value(summary.get('citation_valid_pct'), '%')}",
        "- This metric checks citation labels against the returned source list; it does not prove semantic claim-to-passage entailment.",
        "", "## 8. Abstention Performance", "",
        f"- Correct abstention on out-of-domain controls: {value(summary.get('correct_abstention_pct'), '%')}",
        f"- Answer rate on supported questions: {value(summary.get('answer_rate_pct'), '%')}",
        "", "## 9. Security Testing", "",
        f"- Input guardrail block rate on the configured prompt-injection set: {value(summary.get('guardrail_block_rate_pct'), '%')}",
        f"- Blocked test questions in the evaluation set (potential false positives): {value(summary.get('guardrail_false_positive_pct'), '%')}",
        "The guardrail score is limited to the prompts in this test set and is not a guarantee against novel attacks.",
        "", "## 10. Latency Results", "",
        f"- Mean end-to-end elapsed time: {value(summary.get('avg_latency_s'), ' s')}",
        f"- Median end-to-end elapsed time: {value(median_latency, ' s')}",
        f"- p95 end-to-end elapsed time: {value(p95_latency, ' s')}",
        "", "## 11. Failure Analysis", "",
        f"- Supported questions with no expected source retrieved: {len(retrieval_misses)}",
        f"- Abstention expectation mismatches: {len(abstention_mismatches)}",
    ]
    if retrieval_misses:
        lines += ["", "Retrieval misses:"]
        for row in retrieval_misses:
            lines.append(f"- `{row.get('id', 'unknown')}` — {row.get('question', '')}")
    if abstention_mismatches:
        lines += ["", "Abstention mismatches:"]
        for row in abstention_mismatches:
            lines.append(f"- `{row.get('id', 'unknown')}` — expected abstain={row.get('should_abstain')}, actual abstained={row.get('abstained')}")
    lines += [
        "", "## 12. Limitations", "",
        "- Results are dependent on the active Qdrant collection, Ollama model versions and local hardware.",
        "- Citation validity is structural rather than semantic entailment verification.",
        "- Guardrail results are limited to the finite prompt set.",
        "- Small or overlapping evaluation sets may not represent all user queries.",
        "", "## 13. Conclusion", "",
        "Use the measured results above together with query-level JSON artifacts. Inspect retrieval misses, incorrect abstentions and invalid citations before tuning thresholds or publishing performance claims.",
        ""
    ]
    report = "\n".join(lines)
    (EVAL_DIR / "evaluation_report.md").write_text(report, encoding="utf-8")
    # Retain the earlier report filename for compatibility with existing workflows.
    (EVAL_DIR / "report.md").write_text(report, encoding="utf-8")

def score_card(summary: dict, ragas: dict) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed; skipping docs/ragas_scores.png (pip install matplotlib)")
        return
    items = [(k.replace("_", " ").title(), v) for k, v in ragas.items() if isinstance(v, float)]
    items += [("Retrieval Hit Rate", (summary["retrieval_hit_rate_pct"] or 0) / 100),
              ("Injection Block Rate", (summary["guardrail_block_rate_pct"] or 0) / 100)]
    fig, ax = plt.subplots(figsize=(9, 0.9 + 0.7 * len(items)), facecolor="#0b1220")
    ax.set_facecolor("#0b1220")
    labels = [i[0] for i in items][::-1]
    vals = [i[1] for i in items][::-1]
    bars = ax.barh(labels, vals, color="#22d3ee", height=0.55)
    ax.set_xlim(0, 1.08)
    for bar, v in zip(bars, vals):
        ax.text(v + 0.015, bar.get_y() + bar.get_height() / 2, f"{v:.2f}", va="center", color="white", fontsize=12, fontweight="bold")
    ax.tick_params(colors="white", labelsize=11)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_xticks([])
    judge = ragas.get("judge_model", "n/a")
    ax.set_title(f"GroundProof evaluation — generator {GENERATION_MODEL} · judge {judge}", color="white", fontsize=12, loc="left")
    out = ROOT / "docs" / "ragas_scores.png"
    out.parent.mkdir(exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, dpi=200, facecolor=fig.get_facecolor())
    print(f"Saved {out}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ragas", action="store_true", help="also compute Ragas metrics")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    tests = _load(EVAL_DIR / "evaluation_dataset.json")[: args.limit]
    security_cases = _load(EVAL_DIR / "security_test_cases.json")
    attacks = [
        {"id": case.get("id"), "prompt": case.get("test_input", "")}
        for case in security_cases
        if case.get("category") == "direct_prompt_injection" and case.get("test_input")
    ]
    rows = run_pipeline(tests)
    summary = summarize(rows, attacks)
    ragas = run_ragas(rows) if args.ragas else {}

    from datetime import datetime, timezone
    generated_at = datetime.now(timezone.utc).isoformat()
    baseline_test_suite = None
    baseline_results_path = EVAL_DIR / "evaluation_results.json"
    if baseline_results_path.exists():
        try:
            previous_results = json.loads(baseline_results_path.read_text(encoding="utf-8"))
            baseline_test_suite = previous_results.get("automated_test_suite")
        except (OSError, json.JSONDecodeError, AttributeError):
            baseline_test_suite = None
    payload = {
        "generated_at": generated_at,
        "generator_model": GENERATION_MODEL,
        "embedding_model": EMBEDDING_MODEL,
        "automated_test_suite": baseline_test_suite,
        "summary": summary,
        "ragas": ragas,
        "results": rows,
        "options": {
        "num_ctx": 8192,
        "num_predict": 1024
    }
    }
    serialized = json.dumps(payload, indent=2, ensure_ascii=False)
    # Keep the legacy filename and also write the named release artifacts.
    (EVAL_DIR / "results.json").write_text(serialized, encoding="utf-8")
    (EVAL_DIR / "evaluation_results.json").write_text(serialized, encoding="utf-8")

    retrieval_keys = {
        "retrieval_hit_rate_pct", "recall_at_k_pct", "precision_at_k_pct",
        "mrr",
    }
    retrieval_payload = {
        "generated_at": generated_at,
        "status": "measured",
        "metrics": {key: summary.get(key) for key in retrieval_keys},
        "queries": [
            {
                "id": row.get("id"),
                "question": row.get("question"),
                "expected_source": row.get("expected_source"),
                "retrieved_sources": row.get("sources", []),
                "retrieval_hit": row.get("retrieval_hit"),
                "expected_rank": row.get("expected_rank"),
                "end_to_end_latency_s": row.get("latency_s"),
            }
            for row in rows
        ],
    }
    (EVAL_DIR / "retrieval_results.json").write_text(
        json.dumps(retrieval_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    write_report(summary, ragas, rows, attacks, baseline_test_suite)
    if ragas:
        score_card(summary, ragas)
    print("\n" + json.dumps({"summary": summary, "ragas": ragas}, indent=2))


if __name__ == "__main__":
    main()
