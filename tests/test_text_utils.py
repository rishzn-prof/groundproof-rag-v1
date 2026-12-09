from app.text_utils import extract_identifiers, slugify, tokenize


def test_extracts_security_identifiers():
    q = "Compare CVE-2026-1234 with cwe-79, T1059.001 and AC-2(1) plus LLM01 and PR.AA-01 and A03:2021"
    ids = extract_identifiers(q)
    for expected in ["CVE-2026-1234", "CWE-79", "T1059.001", "T1059", "AC-2(1)", "LLM01", "PR.AA-01", "A03:2021"]:
        assert expected in ids


def test_no_false_positives_on_common_tokens():
    assert extract_identifiers("Use SHA-256, AES-128, UTF-8 and TLS 1.3 over HTTP/2") == []


def test_tokenize_keeps_identifier_tokens():
    assert "id:CVE-2026-1234" in tokenize("Patch CVE-2026-1234 now")


def test_slugify():
    assert slugify("Defense Option 1: Prepared Statements") == "defense-option-1-prepared-statements"
