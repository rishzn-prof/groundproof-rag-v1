from app import sparse


def test_identifier_overlap_creates_shared_index():
    doc = sparse.encode_document("CVE-2026-1234 allows remote code execution")
    query = sparse.encode_query("details of CVE-2026-1234")
    assert set(doc.indices) & set(query.indices)


def test_unrelated_text_has_no_identifier_overlap():
    doc = sparse.encode_document("CVE-2026-9999 buffer overflow")
    query = sparse.encode_query("CVE-2026-1234")
    shared = set(doc.indices) & set(query.indices)
    assert sparse._token_index("id:CVE-2026-1234") not in shared


def test_sparse_document_indices_are_sorted():
    doc = sparse.encode_document("zebra apple orange apple")
    assert doc.indices == sorted(doc.indices)
    assert len(doc.indices) == len(doc.values)
