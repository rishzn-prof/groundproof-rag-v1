import json

from scripts import chunking
from scripts.sources import cwe, mitre_attack, nist, nvd

STIX = {"objects": [
    {"type": "attack-pattern", "id": "attack-pattern--1", "name": "PowerShell",
     "description": "Adversaries may abuse PowerShell. (Citation: X) See [Foo](https://x).",
     "external_references": [{"source_name": "mitre-attack", "external_id": "T1059.001", "url": "https://attack.mitre.org/techniques/T1059/001"}],
     "kill_chain_phases": [{"phase_name": "execution"}], "x_mitre_platforms": ["Windows"], "x_mitre_detection": "Monitor PowerShell."},
    {"type": "attack-pattern", "id": "attack-pattern--2", "name": "Old", "revoked": True,
     "external_references": [{"source_name": "mitre-attack", "external_id": "T9999", "url": "u"}]},
    {"type": "course-of-action", "id": "coa--1", "name": "Execution Prevention",
     "external_references": [{"source_name": "mitre-attack", "external_id": "M1038", "url": "u"}]},
    {"type": "relationship", "id": "relationship--1", "relationship_type": "mitigates", "source_ref": "coa--1", "target_ref": "attack-pattern--1", "description": "Block scripts."},
]}


def test_attack_parser():
    docs = list(mitre_attack.parse(STIX))
    assert len(docs) == 1
    d = docs[0]
    assert d["title"] == "MITRE ATT&CK T1059.001 PowerShell"
    assert "Citation" not in d["text"] and "M1038" in d["text"] and "Execution" in d["text"]


NVD_ITEM = {"cve": {
    "id": "CVE-2026-1234", "published": "2026-11-01T00:00:00.000", "vulnStatus": "Analyzed",
    "descriptions": [{"lang": "en", "value": "Heap overflow in Foo allows RCE."}],
    "metrics": {"cvssMetricV31": [{"cvssData": {"version": "3.1", "baseScore": 9.8, "baseSeverity": "CRITICAL", "vectorString": "AV:N/..."}}]},
    "weaknesses": [{"description": [{"value": "CWE-122"}]}],
    "cisaExploitAdd": "2026-11-05", "cisaVulnerabilityName": "Foo RCE", "cisaRequiredAction": "Apply updates.",
    "references": [{"url": "https://vendor.example/advisory"}]}}


def test_nvd_parser():
    d = nvd.parse_cve(NVD_ITEM)
    assert d["url"].endswith("CVE-2026-1234") and "9.8" in d["text"] and "CWE-122" in d["text"] and "Known Exploited" in d["text"]
    assert nvd.parse_cve({"cve": {**NVD_ITEM["cve"], "vulnStatus": "Rejected"}}) is None


CWE_XML = b"""<Weakness_Catalog xmlns="http://cwe.mitre.org/cwe-7"><Weaknesses>
<Weakness ID="79" Name="Improper Neutralization of Input During Web Page Generation" Abstraction="Base" Status="Stable">
<Description>The product does not neutralize user input.</Description>
<Potential_Mitigations><Mitigation><Description>Encode output.</Description></Mitigation></Potential_Mitigations>
</Weakness></Weaknesses></Weakness_Catalog>"""


def test_cwe_parser():
    d = list(cwe.parse(CWE_XML))[0]
    assert d["title"].startswith("CWE-79") and "Encode output" in d["text"]


OSCAL = {"catalog": {"groups": [{"title": "Access Control", "controls": [{
    "id": "ac-2", "title": "Account Management", "props": [{"name": "label", "value": "AC-2"}],
    "params": [{"id": "ac-2_prm_1", "label": "organization-defined time period"}],
    "parts": [{"name": "statement", "prose": "Review accounts every {{ insert: param, ac-2_prm_1 }}."},
              {"name": "guidance", "prose": "Account types include individual and shared."}],
    "controls": [{"id": "ac-2.1", "title": "Automated System Account Management",
                  "props": [{"name": "label", "value": "AC-2(1)"}], "parts": [{"name": "statement", "prose": "Support automation."}]}]}]}]}}


def test_nist_parser():
    docs = list(nist.parse(OSCAL))
    assert [d["title"].split()[5] for d in docs] == ["AC-2", "AC-2(1)"]
    assert "[organization-defined time period]" in docs[0]["text"]


def test_chunker_keeps_headings_and_identifiers():
    doc = {"title": "CWE-79 XSS", "url": "https://x/79", "source_id": "https://x/79", "framework": "cwe",
           "text": "# CWE-79 XSS\n\n## Description\n\nCross-site scripting.\n\n## Mitigations\n\nEncode output for T1059."}
    chunks = chunking.process_documents([doc])
    assert any(c["section_heading"].endswith("Mitigations") for c in chunks)
    assert all(c["framework"] == "cwe" and "CWE-79" in c["identifiers"] for c in chunks)
    assert any("T1059" in c["identifiers"] for c in chunks)
