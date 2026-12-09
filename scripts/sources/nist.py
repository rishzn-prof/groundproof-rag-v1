"""NIST SP 800-53 Rev. 5 (official OSCAL JSON catalog) → one document per control/enhancement."""
from __future__ import annotations

import re
from typing import Iterator

from .common import http_get, make_doc

OSCAL_URL = "https://raw.githubusercontent.com/usnistgov/oscal-content/main/nist.gov/SP800-53/rev5/json/NIST_SP-800-53_rev5_catalog.json"
PUB_URL = "https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final"
LICENSE = "Public domain (U.S. Government work, NIST)"
_PARAM = re.compile(r"\{\{\s*insert:\s*param,\s*([\w.\-]+)\s*\}\}")


def _param_map(control: dict) -> dict[str, str]:
    out = {}
    for p in control.get("params", []):
        label = p.get("label") or ""
        if not label and p.get("select"):
            label = "Selection: " + " | ".join(p["select"].get("choice", []))
        out[p["id"]] = f"[{label or 'Assignment'}]"
    return out


def _render(parts: list[dict], names: set[str], params: dict[str, str], depth: int = 0) -> list[str]:
    lines = []
    for part in parts:
        if part.get("name") in names and part.get("prose"):
            prose = _PARAM.sub(lambda m: params.get(m.group(1), "[Assignment]"), part["prose"])
            label = next((p["value"] for p in part.get("props", []) if p["name"] == "label"), "")
            lines.append(f"{'  ' * depth}{label} {prose}".strip())
        lines.extend(_render(part.get("parts", []), names, params, depth + 1))
    return lines


def _walk(controls: list[dict], family: str) -> Iterator[dict]:
    for ctl in controls:
        params = _param_map(ctl)
        cid = ctl["id"].upper()
        statement = "\n".join(_render(ctl.get("parts", []), {"statement", "item"}, params))
        guidance = "\n".join(_render(ctl.get("parts", []), {"guidance"}, params))
        label = next((p["value"] for p in ctl.get("props", []) if p["name"] == "label"), cid).upper()
        text = f"# {label} {ctl['title']}\n\nFamily: {family}.\n\n## Control Statement\n\n{statement}\n\n## Discussion\n\n{guidance}"
        yield make_doc(
            source_id=f"{PUB_URL}#{label}", title=f"NIST SP 800-53 Rev. 5 {label} {ctl['title']}", url=PUB_URL,
            publisher="NIST", license=LICENSE, framework="nist-800-53", doc_type="nist_control", text=text,
        )
        yield from _walk(ctl.get("controls", []), family)


def parse(catalog: dict) -> Iterator[dict]:
    for group in catalog["catalog"]["groups"]:
        yield from _walk(group.get("controls", []), group["title"])


def documents() -> Iterator[dict]:
    yield from parse(http_get(OSCAL_URL).json())
