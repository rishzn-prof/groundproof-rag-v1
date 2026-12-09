"""Sparse (keyword) vectors for Qdrant hybrid search.

No model download needed: tokens are hashed into a 31-bit index space and weighted
with BM25's saturating term-frequency component. Qdrant's ``Modifier.IDF`` on the
sparse vector supplies the inverse-document-frequency part at query time, so rare
tokens such as ``CVE-2026-1234`` or ``T1059.001`` dominate scoring.
"""
from __future__ import annotations

import hashlib
from collections import Counter

from qdrant_client import models

from app.text_utils import tokenize

K1 = 1.2


def _token_index(token: str) -> int:
    return int.from_bytes(hashlib.md5(token.encode("utf-8")).digest()[:4], "big") & 0x7FFFFFFF


def encode_document(text: str) -> models.SparseVector:
    counts = Counter(tokenize(text))
    merged: dict[int, float] = {}
    for token, tf in counts.items():
        merged[_token_index(token)] = merged.get(_token_index(token), 0.0) + tf * (K1 + 1) / (tf + K1)
    indices = sorted(merged)
    return models.SparseVector(indices=indices, values=[merged[index] for index in indices])


def encode_query(text: str) -> models.SparseVector:
    indices = sorted({_token_index(token) for token in tokenize(text)})
    return models.SparseVector(indices=indices, values=[1.0] * len(indices))
