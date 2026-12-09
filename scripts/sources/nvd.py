"""NVD CVE API 2.0: CISA Known-Exploited CVEs (hasKev) + recently published CVEs."""
from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone
from typing import Iterator

from .common import http_get, make_doc

API = "https://services.nvd.nist.gov/rest/json/cves/2.0"
LICENSE = "Public domain (U.S. Government work, NIST NVD)"


def _en(items: list[dict]) -> str:
    return next((i["value"] for i in items if i.get("lang") == "en"), "")


def parse_cve(item: dict) -> dict | None:
    cve = item["cve"]
    cid = cve["id"]
    description = _en(cve.get("descriptions", []))
    if not description or cve.get("vulnStatus") == "Rejected":
        return None
    lines = [f"# {cid}", f"Published: {cve.get('published', '')[:10]}. Status: {cve.get('vulnStatus', 'n/a')}."]
    metrics = cve.get("metrics", {})
    for key in ("cvssMetricV40", "cvssMetricV31", "cvssMetricV30"):
        if metrics.get(key):
            data = metrics[key][0]["cvssData"]
            lines.append(f"CVSS {data.get('version')}: base score {data.get('baseScore')} ({data.get('baseSeverity')}), vector {data.get('vectorString')}.")
            break
    cwes = sorted({d["value"] for w in cve.get("weaknesses", []) for d in w.get("description", []) if d["value"].startswith("CWE-")})
    if cwes:
        lines.append("Weaknesses: " + ", ".join(cwes) + ".")
    if cve.get("cisaExploitAdd"):
        lines.append(
            f"CISA Known Exploited Vulnerability (added {cve['cisaExploitAdd']}): {cve.get('cisaVulnerabilityName', '')}. "
            f"Required action: {cve.get('cisaRequiredAction', 'n/a')}"
        )
    lines.append("## Description\n\n" + description)
    refs = [r["url"] for r in cve.get("references", [])[:5]]
    if refs:
        lines.append("## References\n\n" + "\n".join(f"- {r}" for r in refs))
    url = f"https://nvd.nist.gov/vuln/detail/{cid}"
    return make_doc(
        source_id=url, title=f"NVD {cid}", url=url, publisher="NIST NVD", license=LICENSE,
        framework="nvd", doc_type="cve", text="\n\n".join(lines),
    )


def _paged(params: dict, max_items: int) -> Iterator[dict]:
    key = os.getenv("NVD_API_KEY")
    headers = {"apiKey": key} if key else {}
    delay = 0.7 if key else 6.5
    start = 0
    while start < max_items:
        page = http_get(API, params={**params, "startIndex": start, "resultsPerPage": 500}, headers=headers).json()
        for item in page.get("vulnerabilities", []):
            yield item
        start += page.get("resultsPerPage", 500)
        if start >= page.get("totalResults", 0):
            break
        time.sleep(delay)


def documents(max_kev: int = 400, recent_days: int = 30, max_recent: int = 200) -> Iterator[dict]:
    seen: set[str] = set()
    for item in _paged({"hasKev": ""}, max_kev):
        if (doc := parse_cve(item)) and doc["source_id"] not in seen:
            seen.add(doc["source_id"])
            yield doc
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=min(recent_days, 119))
    fmt = "%Y-%m-%dT%H:%M:%S.000"
    for item in _paged({"pubStartDate": start.strftime(fmt), "pubEndDate": end.strftime(fmt)}, max_recent):
        if (doc := parse_cve(item)) and doc["source_id"] not in seen:
            seen.add(doc["source_id"])
            yield doc
