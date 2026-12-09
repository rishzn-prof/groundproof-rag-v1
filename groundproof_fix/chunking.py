"""Markdown-aware chunking.

Guarantees:
  * code blocks and tables are atomic (split only when larger than max_chars,
    and then re-wrapped so each piece is still valid code / has the table header)
  * a heading is never emitted alone or as the last line of a chunk
  * small sections are merged with their next sibling/child, or the previous chunk
  * every chunk carries provenance and a heading-path context string
  * overlap is applied only between split pieces of prose
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from typing import Optional

from .config import Config

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
TABLE_RE = re.compile(r"^\s*\|.*\|\s*$")
SENT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[`])")
CWE_RE = re.compile(r"\bCWE-\d{1,5}\b", re.I)


@dataclass
class Block:
    kind: str            # heading | code | table | text
    text: str
    level: int = 0
    title: str = ""


@dataclass
class Chunk:
    id: str
    text: str
    context: str
    source_url: str
    framework: str
    doc_title: str
    section_heading: str
    heading_path: list
    position: int
    chunk_type: str = "prose"
    cwe_id: Optional[str] = None
    cwe_ids_mentioned: list = field(default_factory=list)
    tier: Optional[str] = None
    reason: Optional[str] = None
    extra: dict = field(default_factory=dict)

    def embed_text(self) -> str:
        return f"{self.context}\n\n{self.text}" if self.context else self.text

    def to_dict(self) -> dict:
        """Serialize canonical GroundProof fields plus legacy aliases.

        ``chunk_id``, ``source_id``, ``title`` and ``url`` are the canonical
        application schema. The legacy ``id``, ``source_url`` and ``doc_title``
        fields remain present so older scripts and saved artifacts keep working.
        """
        d = asdict(self)
        d.update({
            "chunk_id": self.id,
            "source_id": self.source_url,
            "title": self.doc_title,
            "url": self.source_url,
        })
        d["embed_text"] = self.embed_text()
        return d


# ---------------------------------------------------------------- parsing
def parse_blocks(text: str):
    lines, blocks, buf, i = text.split("\n"), [], [], 0

    def flush():
        nonlocal buf
        t = "\n".join(buf).strip()
        if t:
            blocks.append(Block("text", t))
        buf = []

    while i < len(lines):
        line = lines[i]
        m = FENCE_RE.match(line)
        if m:
            flush()
            marker = m.group(1)[0] * 3
            code, closed = [line], False
            i += 1
            while i < len(lines) and not closed:
                code.append(lines[i])
                closed = lines[i].strip().startswith(marker)
                i += 1
            blocks.append(Block("code", "\n".join(code)))
            continue
        h = HEADING_RE.match(line)
        if h:
            flush()
            blocks.append(Block("heading", line.strip(), len(h.group(1)), h.group(2).strip()))
            i += 1
            continue
        if TABLE_RE.match(line):
            flush()
            rows = []
            while i < len(lines) and TABLE_RE.match(lines[i]):
                rows.append(lines[i])
                i += 1
            blocks.append(Block("table", "\n".join(rows)))
            continue
        if not line.strip():
            flush()
        else:
            buf.append(line)
        i += 1
    flush()
    return blocks


@dataclass
class Section:
    path: list
    level: int
    heading_line: str
    parts: list          # [(kind, text)] excluding the section's own heading


def build_sections(blocks):
    sections, stack = [Section([], 0, "", [])], []
    for b in blocks:
        if b.kind == "heading":
            while stack and stack[-1][0] >= b.level:
                stack.pop()
            stack.append((b.level, b.title))
            sections.append(Section([t for _, t in stack], b.level, b.text, []))
        else:
            sections[-1].parts.append((b.kind, b.text))
    return sections


def _size(parts) -> int:
    return sum(len(t) for _, t in parts) + 2 * max(len(parts) - 1, 0)


@dataclass
class Piece:
    path: list
    parts: list


def merge_small(sections, cfg: Config):
    out, carry = [], []
    for i, s in enumerate(sections):
        head = [("heading", s.heading_line)] if s.heading_line else []
        nxt = sections[i + 1] if i + 1 < len(sections) else None
        mergeable = nxt is not None and (
            s.level == 0
            or nxt.level > s.level
            or (nxt.level == s.level and nxt.path[:-1] == s.path[:-1])
        )
        if _size(carry + head + s.parts) < cfg.min_chars and mergeable:
            carry = carry + head + s.parts
            continue
        full = carry + head + s.parts
        parts = full if carry else list(s.parts)
        carry = []
        if not parts:
            continue                       # trailing empty heading carries no information
        if (_size(parts) < cfg.min_chars and out
                and _size(out[-1].parts) + _size(full) + 2 <= cfg.max_chars):
            out[-1].parts += full          # merge backward; heading kept inside text
            continue
        out.append(Piece(s.path, parts))
    return out


# ---------------------------------------------------------------- splitting
def split_text(t: str, max_chars: int):
    if len(t) <= max_chars:
        return [t]
    units = []
    for ln in t.split("\n"):
        if len(ln) <= max_chars:
            units.append(ln)
        else:
            for s in SENT_RE.split(ln):
                while len(s) > max_chars:
                    cut = s.rfind(" ", 0, max_chars)
                    cut = cut if cut > 0 else max_chars
                    units.append(s[:cut].strip())
                    s = s[cut:].strip()
                if s:
                    units.append(s)
    out, cur = [], ""
    for u in units:
        if cur and len(cur) + 1 + len(u) > max_chars:
            out.append(cur)
            cur = u
        else:
            cur = f"{cur}\n{u}" if cur else u
    if cur:
        out.append(cur)
    return out


def split_code(t: str, max_chars: int):
    lines = t.split("\n")
    open_line, body = lines[0], lines[1:]
    close_line = body.pop() if body and FENCE_RE.match(body[-1]) else open_line.strip()[:3]
    budget = max(max_chars - len(open_line) - len(close_line) - 2, 200)
    groups, cur, n = [], [], 0
    for ln in body:
        while len(ln) > budget:
            if cur:
                groups.append(cur)
                cur, n = [], 0
            groups.append([ln[:budget]])
            ln = ln[budget:]
        if cur and n + len(ln) + 1 > budget:
            groups.append(cur)
            cur, n = [], 0
        cur.append(ln)
        n += len(ln) + 1
    if cur:
        groups.append(cur)
    return ["\n".join([open_line] + g + [close_line]) for g in groups] or [t]


def split_table(t: str, max_chars: int):
    lines = t.split("\n")
    sep = len(lines) > 1 and re.fullmatch(r"\s*\|[\s:\-|]+\|\s*", lines[1])
    header, rows = (lines[:2], lines[2:]) if sep else (lines[:1], lines[1:])
    hlen = sum(len(x) + 1 for x in header)
    groups, cur, n = [], [], hlen
    for r in rows:
        if cur and n + len(r) + 1 > max_chars:
            groups.append(cur)
            cur, n = [], hlen
        cur.append(r)
        n += len(r) + 1
    if cur:
        groups.append(cur)
    return ["\n".join(header + g) for g in groups] or [t]


def pack(parts, cfg: Config):
    exploded = []
    for kind, t in parts:
        if len(t) <= cfg.max_chars:
            exploded.append((kind, t))
        elif kind == "code":
            exploded += [("code", x) for x in split_code(t, cfg.max_chars)]
        elif kind == "table":
            exploded += [("table", x) for x in split_table(t, cfg.max_chars)]
        else:
            exploded += [("text", x) for x in split_text(t, cfg.max_chars)]
    chunks, cur = [], []
    for kind, t in exploded:
        if (cur and _size(cur) + 2 + len(t) > cfg.max_chars
                and any(k != "heading" for k, _ in cur)):
            tail = []
            while len(cur) > 1 and cur[-1][0] == "heading":
                tail.insert(0, cur.pop())       # headings move to the next chunk
            chunks.append(cur)
            cur = tail
        cur.append((kind, t))
    if cur:
        chunks.append(cur)
    return chunks


def _add_overlap(chunks, cfg: Config):
    if cfg.overlap_chars <= 0:
        return chunks
    for k in range(1, len(chunks)):
        prev_kind, prev_text = chunks[k - 1][-1]
        kind, text = chunks[k][0]
        if prev_kind == "text" and kind == "text" and len(prev_text) > cfg.overlap_chars:
            tail = prev_text[-cfg.overlap_chars:]
            tail = tail[tail.find(" ") + 1:] if " " in tail else tail
            chunks[k][0] = ("text", f"{tail.strip()} {text}")
    return chunks


# ---------------------------------------------------------------- public API
def chunk_markdown(text, *, doc_title, source_url, framework="unspecified",
                   cfg: Optional[Config] = None, cwe_id=None, extra=None,
                   type_prefix=""):
    cfg = cfg or Config()
    pieces = merge_small(build_sections(parse_blocks(text)), cfg)
    result, pos = [], 0
    for p in pieces:
        for parts in _add_overlap(pack(p.parts, cfg), cfg):
            body = "\n\n".join(t for _, t in parts).strip()
            if not body:
                continue
            kinds = {k for k, _ in parts}
            ctype = "code" if "code" in kinds else "table" if "table" in kinds else "prose"
            path = [x for x in p.path]
            ctx_parts = [doc_title] + [x for x in path if x != doc_title]
            ctx = " > ".join(x for x in ctx_parts if x)
            cid = hashlib.sha1(f"{source_url}|{ctx}|{pos}|{body}".encode()).hexdigest()[:16]
            result.append(Chunk(
                id=cid, text=body, context=ctx, source_url=source_url,
                framework=framework, doc_title=doc_title,
                section_heading=path[-1] if path else doc_title,
                heading_path=path, position=pos,
                chunk_type=f"{type_prefix}{ctype}" if type_prefix and ctype == "prose" else ctype,
                cwe_id=cwe_id,
                cwe_ids_mentioned=sorted({m.upper() for m in CWE_RE.findall(body)}),
                extra=dict(extra or {}),
            ))
            pos += 1
    return result
