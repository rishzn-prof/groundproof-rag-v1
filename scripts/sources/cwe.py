"""MITRE CWE catalogue (official XML) → one document per weakness."""
from __future__ import annotations

import io
import xml.etree.ElementTree as ET
import zipfile
from typing import Iterator

from .common import http_get, make_doc

URL = "https://cwe.mitre.org/data/xml/cwec_latest.xml.zip"
LICENSE = "CWE Terms of Use (© The MITRE Corporation, royalty-free)"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(el: ET.Element | None) -> str:
    if el is None:
        return ""
    return " ".join(" ".join(el.itertext()).split())


def parse(xml_bytes: bytes) -> Iterator[dict]:
    root = ET.fromstring(xml_bytes)
    for el in root.iter():
        if _local(el.tag) != "Weakness" or el.get("Status") in {"Deprecated"}:
            continue
        kids = {_local(c.tag): c for c in el}
        cid = f"CWE-{el.get('ID')}"
        name = el.get("Name", "")
        parts = [f"# {cid} {name}", f"Abstraction: {el.get('Abstraction', 'n/a')}. Status: {el.get('Status', 'n/a')}."]
        if kids.get("Description") is not None:
            parts.append("## Description\n\n" + _text(kids["Description"]))
        if kids.get("Extended_Description") is not None:
            parts.append("## Extended Description\n\n" + _text(kids["Extended_Description"])[:2500])
        if kids.get("Common_Consequences") is not None:
            parts.append("## Common Consequences\n\n" + _text(kids["Common_Consequences"])[:1200])
        if kids.get("Potential_Mitigations") is not None:
            parts.append("## Potential Mitigations\n\n" + _text(kids["Potential_Mitigations"])[:2500])
        url = f"https://cwe.mitre.org/data/definitions/{el.get('ID')}.html"
        yield make_doc(
            source_id=url, title=f"{cid} {name}", url=url, publisher="MITRE", license=LICENSE,
            framework="cwe", doc_type="cwe_weakness", text="\n\n".join(parts),
        )


def documents() -> Iterator[dict]:
    with zipfile.ZipFile(io.BytesIO(http_get(URL).content)) as zf:
        xml_name = next(n for n in zf.namelist() if n.endswith(".xml"))
        yield from parse(zf.read(xml_name))
