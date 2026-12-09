"""Shared helpers for source adapters."""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from typing import Any

import requests

HEADERS = {"User-Agent": "GroundProof/2.0 (educational RAG project; contact: see README)"}
TIMEOUT = 120


def http_get(url: str, *, params: dict | None = None, headers: dict | None = None, retries: int = 3) -> requests.Response:
    last: Exception | None = None
    for attempt in range(retries):
        try:
            resp = requests.get(url, params=params, headers={**HEADERS, **(headers or {})}, timeout=TIMEOUT)
            if resp.status_code in (429, 503):
                time.sleep(6 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            last = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"GET {url} failed: {last}")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_doc(
    *, source_id: str, title: str, url: str, publisher: str, license: str,
    framework: str, doc_type: str, text: str, **extra: Any,
) -> dict[str, Any]:
    return {
        "source_id": source_id, "title": title, "url": url, "publisher": publisher,
        "license": license, "framework": framework, "doc_type": doc_type,
        "retrieved_at": now_iso(), "text": text.strip(), **extra,
    }


_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_CITATION = re.compile(r"\(Citation:[^)]*\)")


def clean_markup(text: str) -> str:
    """Strip markdown links and ATT&CK citation markers, keeping the readable text."""
    text = _CITATION.sub("", text)
    text = _MD_LINK.sub(r"\1", text)
    return re.sub(r"<[^>]+>", "", text).strip()
