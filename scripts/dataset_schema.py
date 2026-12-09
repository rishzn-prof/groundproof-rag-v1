"""Canonical chunk schema adapters shared by validation and indexing.

The current corpus uses chunk_id/source_id/title/url. Older local pipeline
artifacts may use id/source_url/doc_title. This module normalizes aliases
without dropping the original fields or source provenance.
"""
from __future__ import annotations

from typing import Any


def canonicalize_chunk(row: dict[str, Any], *, line_number: int | None = None) -> dict[str, Any]:
    if not isinstance(row, dict):
        raise ValueError(f"Chunk record at line {line_number} is not a JSON object")

    chunk_id = row.get("chunk_id") or row.get("id")
    source_url = row.get("url") or row.get("source_url") or row.get("source_id")
    source_id = row.get("source_id") or row.get("source_url") or row.get("url")
    title = row.get("title") or row.get("doc_title")
    section = row.get("section_heading") or row.get("context") or "General"
    text = row.get("text")

    required = {
        "chunk_id": chunk_id,
        "source_id": source_id,
        "title": title,
        "url": source_url,
        "section_heading": section,
        "framework": row.get("framework"),
        "text": text,
    }
    missing = [key for key, value in required.items()
               if value is None or (isinstance(value, str) and not value.strip())]
    if missing:
        where = f" at line {line_number}" if line_number is not None else ""
        raise ValueError(f"Chunk record{where} is missing required fields: {', '.join(missing)}")

    if not isinstance(chunk_id, str):
        chunk_id = str(chunk_id)
    if not isinstance(text, str):
        raise ValueError(f"Chunk {chunk_id!r} has non-string text")
    if not isinstance(row.get("identifiers", []), list):
        raise ValueError(f"Chunk {chunk_id!r} has non-list identifiers")

    normalized = dict(row)
    normalized.update({
        "chunk_id": chunk_id.strip(),
        "source_id": str(source_id).strip(),
        "title": str(title).strip(),
        "url": str(source_url).strip(),
        "section_heading": str(section).strip(),
        "text": text,
        "identifiers": [str(x) for x in row.get("identifiers", []) if str(x).strip()],
    })
    if not normalized.get("doc_type"):
        fw = str(normalized["framework"]).lower()
        if fw == "cwe":
            normalized["doc_type"] = "cwe_weakness"
        elif fw.startswith("owasp"):
            normalized["doc_type"] = "owasp_cheatsheet"
    return normalized


def rejection_reason(row: dict[str, Any]) -> str | None:
    """Return a deterministic reason when a structurally valid chunk is not indexable."""
    import re

    text = str(row.get("text", "")).strip()
    if not text:
        return "empty_text"
    if re.fullmatch(r"[-*_|\\s]{3,}", text):
        return "separator_only"
    return None
