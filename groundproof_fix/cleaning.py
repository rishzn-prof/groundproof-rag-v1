"""Extraction cleanup: remove navigation, page artifacts and separators.

Code fences are never touched, so security examples survive intact.
Headings are never treated as boilerplate.
"""
import re
import unicodedata
from collections import Counter

_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)
FENCE = re.compile(r"^\s*(```|~~~)")

BUILTIN = [re.compile(p, re.I) for p in [
    r"[\-=_*~·•–—\s]{3,}",                                   # separator-only lines
    r"page\s+\d+(\s+of\s+\d+)?",                              # "Page 3 of 10"
    r"\d+\s*/\s*\d+",                                         # "3 / 10"
    r"-\s*\d+\s*-",                                           # "- 3 -"
    r"(skip to (main )?content|table of contents|back to top|on this page|in this article)",
    r"(home|menu|search|log ?in|sign ?in|sign ?up|share|print|next|previous|prev|close|toggle navigation)",
    r"\[?\s*(edit|top)\s*\]?",
    r"(©|copyright\b).{0,120}",
    r"(we use cookies|this (site|website) uses cookies).{0,200}",
    r"(\[[^\]]*\]\([^)]*\)\s*[|·•>/»\-]+\s*)+\[[^\]]*\]\([^)]*\)",   # link bars
    r"(home|docs?|documentation)(\s*[>/»›]\s*[\w .\-]+){1,}",         # breadcrumbs
]]


def norm_line(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\d+", "#", s.strip().lower()))


def is_boilerplate_line(line: str, extra=frozenset()) -> bool:
    s = line.strip()
    if not s or s.startswith("#"):
        return False
    if norm_line(s) in extra:
        return True
    return any(p.fullmatch(s) for p in BUILTIN)


def clean_text(text: str, extra=frozenset()) -> str:
    text = unicodedata.normalize("NFC", text).translate(_INVISIBLE)
    text = text.replace("\u00a0", " ").replace("\r\n", "\n").replace("\r", "\n")
    out, in_fence, marker, blank = [], False, None, 0
    for line in text.split("\n"):
        m = FENCE.match(line)
        if m:
            tok = m.group(1)
            if not in_fence:
                in_fence, marker = True, tok
            elif tok == marker:
                in_fence = False
            out.append(line.rstrip())
            blank = 0
            continue
        if in_fence:
            out.append(line)           # code kept exactly as written
            continue
        line = line.rstrip()
        if is_boilerplate_line(line, extra):
            continue
        if not line:
            blank += 1
            if blank > 1:
                continue
        else:
            blank = 0
        out.append(line)
    return "\n".join(out).strip()


def learn_boilerplate(docs, min_docs=5, min_frac=0.2, max_len=120):
    """Find short lines repeated across many documents (candidates for review).

    Returns [(normalized_line, doc_count, example)], most frequent first.
    Nothing is removed automatically: review, then pass approved lines via
    --boilerplate FILE.
    """
    counts, example = Counter(), {}
    for text in docs:
        seen, in_fence = set(), False
        for line in text.split("\n"):
            if FENCE.match(line):
                in_fence = not in_fence
                continue
            s = line.strip()
            if in_fence or not s or s.startswith("#") or len(s) > max_len:
                continue
            k = norm_line(s)
            if k not in seen:
                seen.add(k)
                counts[k] += 1
                example.setdefault(k, s)
    need = max(min_docs, int(min_frac * max(len(docs), 1)))
    return [(k, n, example[k]) for k, n in counts.most_common() if n >= need]


def load_boilerplate_file(path) -> frozenset:
    items = set()
    with open(path, encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if ln and not ln.startswith("#"):
                items.add(norm_line(ln))
    return frozenset(items)
