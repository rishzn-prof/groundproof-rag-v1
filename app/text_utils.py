"""Text helpers: normalisation, security-identifier extraction, tokenisation."""
from __future__ import annotations

import re
import unicodedata

NIST_FAMILIES = "AC|AT|AU|CA|CM|CP|IA|IR|MA|MP|PE|PL|PM|PS|PT|RA|SA|SC|SI|SR"

# Exact-match identifiers that dense embeddings routinely blur together.
IDENTIFIER_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\bCVE-\d{4}-\d{4,7}\b", re.I),
    re.compile(r"\bCWE-\d{1,4}\b", re.I),
    re.compile(r"\b(?:T\d{4}(?:\.\d{3})?|TA\d{4})\b"),                  # ATT&CK T1059, T1059.001, TA0002
    re.compile(rf"\b(?:{NIST_FAMILIES})-\d{{1,2}}(?:\(\d{{1,2}}\))?(?!\w)"),  # NIST 800-53: AC-2, AC-2(1)
    re.compile(r"\bLLM(?:0[1-9]|10)(?::\d{4})?\b", re.I),        # OWASP LLM Top 10
    re.compile(r"\bA(?:0[1-9]|10):\d{4}\b", re.I),               # OWASP Top 10 A01:2021
    re.compile(r"\b(?:GV|ID|PR|DE|RS|RC)\.[A-Z]{2}(?:-\d{2})?\b"),  # NIST CSF 2.0 PR.AA-01
]

WORD_RE = re.compile(r"[a-z0-9]+")
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)


def normalize_text(text: str) -> str:
    """NFKC-normalise and strip invisible characters (defeats homoglyph/zero-width tricks)."""
    text = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH)
    return text.replace("\r\n", "\n").replace("\r", "\n")


def extract_identifiers(text: str) -> list[str]:
    """Return canonical (upper-case) identifiers found in text, de-duplicated, in order."""
    found: list[str] = []
    for pattern in IDENTIFIER_PATTERNS:
        for match in pattern.finditer(text):
            ident = match.group(0).upper()
            if ident not in found:
                found.append(ident)
            # A sub-technique also implies its parent technique.
            if re.fullmatch(r"T\d{4}\.\d{3}", ident):
                parent = ident.split(".")[0]
                if parent not in found:
                    found.append(parent)
    return found


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def tokenize(text: str) -> list[str]:
    """Lower-case word tokens (light stemming) plus whole-identifier tokens."""
    tokens = [_stem(w) for w in WORD_RE.findall(text.lower())]
    tokens.extend(f"id:{ident}" for ident in extract_identifiers(text))
    return tokens


def slugify(heading: str) -> str:
    """Approximate the MkDocs/OWASP anchor slug for a heading."""
    heading = re.sub(r"[`*_]", "", heading.lower())
    heading = re.sub(r"[^\w\s-]", "", heading)
    return re.sub(r"[\s]+", "-", heading.strip())
