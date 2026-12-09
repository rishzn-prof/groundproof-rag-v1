"""MITRE ATT&CK Enterprise (STIX 2.1 JSON from mitre/cti) → one document per technique."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from .common import clean_markup, http_get, make_doc

STIX_URL = "https://raw.githubusercontent.com/mitre/cti/master/enterprise-attack/enterprise-attack.json"
LICENSE = "MITRE ATT&CK Terms of Use (© The MITRE Corporation, royalty-free)"


def _external(obj: dict) -> tuple[str, str]:
    for ref in obj.get("external_references", []):
        if ref.get("source_name") == "mitre-attack":
            return ref.get("external_id", ""), ref.get("url", "")
    return "", ""


def parse(bundle: dict) -> Iterator[dict]:
    objects = [o for o in bundle["objects"] if not o.get("revoked") and not o.get("x_mitre_deprecated")]
    by_id = {o["id"]: o for o in objects if "id" in o}
    mitigations: dict[str, list[str]] = defaultdict(list)
    for rel in objects:
        if rel.get("type") == "relationship" and rel.get("relationship_type") == "mitigates":
            src, dst = by_id.get(rel["source_ref"]), by_id.get(rel["target_ref"])
            if src and dst and src.get("type") == "course-of-action":
                mid, _ = _external(src)
                mitigations[dst["id"]].append(f"- {mid} {src['name']}: {clean_markup(rel.get('description', ''))[:300]}")

    for obj in objects:
        if obj.get("type") != "attack-pattern":
            continue
        tid, url = _external(obj)
        if not tid:
            continue
        tactics = ", ".join(p["phase_name"].replace("-", " ").title() for p in obj.get("kill_chain_phases", []))
        sections = [
            f"# {tid} {obj['name']}",
            f"Tactics: {tactics or 'n/a'}. Platforms: {', '.join(obj.get('x_mitre_platforms', [])) or 'n/a'}.",
            "## Description\n\n" + clean_markup(obj.get("description", "")),
        ]
        if obj.get("x_mitre_detection"):
            sections.append("## Detection\n\n" + clean_markup(obj["x_mitre_detection"]))
        if mitigations.get(obj["id"]):
            sections.append("## Mitigations\n\n" + "\n".join(mitigations[obj["id"]][:12]))
        yield make_doc(
            source_id=url, title=f"MITRE ATT&CK {tid} {obj['name']}", url=url, publisher="MITRE",
            license=LICENSE, framework="mitre-attack", doc_type="attack_technique", text="\n\n".join(sections),
        )


def documents() -> Iterator[dict]:
    yield from parse(http_get(STIX_URL).json())
