"""CWE processing: keep identifiers, descriptions and mitigation information.

Each CWE section becomes its own chunk(s), and every chunk is anchored with the
CWE id in its metadata, context string and text, so even a short chunk such as a
one-line mitigation is never context-free.
"""
import json
import re

from .chunking import chunk_markdown
from .cleaning import clean_text
from .config import Config

SECTIONS = [
    ("Overview", ("description", "extendeddescription")),
    ("Mitigations", ("potentialmitigations", "mitigations")),
    ("Common Consequences", ("commonconsequences", "consequences")),
    ("Detection Methods", ("detectionmethods",)),
    ("Demonstrative Examples", ("demonstrativeexamples",)),
    ("Observed Examples", ("observedexamples",)),
    ("Related Weaknesses", ("relatedweaknesses",)),
    ("Applicable Platforms", ("applicableplatforms",)),
]


def _key(k):
    return re.sub(r"[^a-z]", "", str(k).lower())


def _get(rec, *names):
    for k, v in rec.items():
        if _key(k) in names:
            return v
    return None


def to_text(v, key=""):
    if v is None:
        return ""
    if isinstance(v, str):
        return f"```\n{v.strip()}\n```" if "code" in key and v.strip() else v.strip()
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "\n\n".join(x for x in (to_text(i, key) for i in v) if x)
    if isinstance(v, dict):
        lines = []
        for k, val in v.items():
            t = to_text(val, _key(k))
            if t:
                lines.append(f"{k}: {t}" if "\n" not in t else f"{k}:\n{t}")
        return "\n".join(lines)
    return str(v)


def normalize_id(raw):
    m = re.search(r"\d+", str(raw))
    return m.group(0) if m else None


def records_from_json(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        for k in ("Weaknesses", "weaknesses", "records", "items"):
            if isinstance(data.get(k), list):
                return data[k]
        return [data]
    return data


def chunk_cwe_record(rec, cfg: Config = None, boilerplate=frozenset()):
    cfg = cfg or Config()
    num = normalize_id(_get(rec, "id", "cweid"))
    name = to_text(_get(rec, "name", "title")) or "Untitled weakness"
    if not num:
        return []
    cwe_id = f"CWE-{num}"
    title = f"{cwe_id}: {name}"
    url = f"https://cwe.mitre.org/data/definitions/{num}.html"
    chunks = []
    for heading, names in SECTIONS:
        body = "\n\n".join(t for t in (to_text(_get(rec, n), n) for n in names) if t)
        if not body.strip():
            continue
        md = clean_text(f"# {title}\n\n## {heading}\n\n{title}\n\n{body}"
                        if heading == "Overview" else
                        f"# {title}\n\n## {heading}\n\n{body}", boilerplate)
        for c in chunk_markdown(md, doc_title=title, source_url=url, framework="CWE",
                                cfg=cfg, cwe_id=cwe_id,
                                extra={"cwe_name": name, "cwe_section": heading}):
            c.chunk_type = "cwe_" + re.sub(r"\W+", "_", heading.lower())
            chunks.append(c)
    for i, c in enumerate(chunks):
        c.position = i
    return chunks


def detect_cwe_id(title="", url=""):
    """Single-CWE pages only: look at the title and URL, not the body."""
    for s in (title, url):
        m = re.search(r"CWE-(\d{1,5})", s or "", re.I)
        if m:
            return f"CWE-{m.group(1)}"
    m = re.search(r"/definitions/(\d{1,5})\.html", url or "")
    return f"CWE-{m.group(1)}" if m else None
