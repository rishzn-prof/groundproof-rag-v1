"""Tiered validation: reject unusable content, warn on suspicious content,
and leave harmless short chunks alone when they are anchored."""
import re
from collections import Counter

from .chunking import HEADING_RE
from .cleaning import is_boilerplate_line
from .config import Config


def body_without_headings(text):
    return "\n".join(l for l in text.split("\n") if not HEADING_RE.match(l)).strip()


def classify(c, cfg: Config, extra_boilerplate=frozenset()):
    t = (c.text or "").strip()
    if not t:
        return "reject", "empty"
    if not c.source_url or not c.doc_title:
        return "reject", "missing_provenance"
    lines = [l for l in t.split("\n") if l.strip()]
    if all(is_boilerplate_line(l, extra_boilerplate) for l in lines):
        return "reject", "boilerplate"
    body = body_without_headings(t)
    if not body:
        return "reject", "heading_only"
    if sum(ch.isalnum() for ch in body) < cfg.reject_min_alnum:
        return "reject", "symbol_only"
    anchored = bool(c.cwe_id) or c.chunk_type in ("code", "table") or c.chunk_type.startswith("cwe_")
    if len(body) < cfg.warn_short_chars:
        return ("ok", "short_but_anchored") if anchored else ("warn", "short_no_anchor")
    if len(t) > cfg.max_chars * cfg.long_factor:
        return "warn", "oversize"
    return "ok", ""


def validate_all(chunks, cfg: Config = None, extra_boilerplate=frozenset()):
    cfg = cfg or Config()
    seen = {}
    for c in chunks:
        c.tier, c.reason = classify(c, cfg, extra_boilerplate)
        key = re.sub(r"\s+", " ", (c.context + " " + c.text).lower())
        if c.tier != "reject":
            if key in seen:
                same = seen[key] == c.source_url
                c.tier, c.reason = ("reject", "duplicate_in_source") if same else ("warn", "duplicate_cross_source")
            else:
                seen[key] = c.source_url
    return build_report(chunks, cfg)


def build_report(chunks, cfg: Config):
    tiers = Counter(c.tier for c in chunks)
    reasons = Counter(f"{c.tier}:{c.reason}" for c in chunks if c.reason)
    examples = {}
    for c in chunks:
        if c.reason and len(examples.setdefault(f"{c.tier}:{c.reason}", [])) < 5:
            examples[f"{c.tier}:{c.reason}"].append(
                {"id": c.id, "source": c.source_url, "text": c.text[:120]})
    short = [c for c in chunks if len(c.text.strip()) < cfg.warn_short_chars]
    templates = Counter(re.sub(r"\d+", "#", c.text.strip()) for c in short)
    total = len(chunks)
    return {
        "total": total,
        "ok": tiers.get("ok", 0), "warn": tiers.get("warn", 0), "reject": tiers.get("reject", 0),
        "reject_rate": round(tiers.get("reject", 0) / total, 4) if total else 0.0,
        "reasons": dict(reasons.most_common()),
        "examples": examples,
        "short_chunk_templates": [{"text": t, "count": n} for t, n in templates.most_common(15)],
        "short_chunk_sources": Counter(c.source_url for c in short).most_common(10),
    }


def format_report(r):
    out = [f"chunks: {r['total']}  ok: {r['ok']}  warn: {r['warn']}  reject: {r['reject']} "
           f"(rate {r['reject_rate']:.2%})", "", "reasons:"]
    out += [f"  {n:5d}  {k}" for k, n in r["reasons"].items()] or ["  none"]
    if r["short_chunk_templates"]:
        out += ["", "most common short-chunk texts (digits masked):"]
        out += [f"  {x['count']:5d}  {x['text']!r}" for x in r["short_chunk_templates"][:10]]
    return "\n".join(out)
