"""OWASP Cheat Sheet Series (all sheets, from the project's GitHub archive) + OWASP Top 10 2021."""
from __future__ import annotations

import io
import re
import zipfile
from typing import Iterator

from .common import http_get, make_doc

ARCHIVE = "https://github.com/OWASP/CheatSheetSeries/archive/refs/heads/master.zip"
SITE = "https://cheatsheetseries.owasp.org/cheatsheets/{name}.html"
TOP10_INDEX = "https://raw.githubusercontent.com/OWASP/Top10/master/2021/docs/index.md"
TOP10_RAW = "https://raw.githubusercontent.com/OWASP/Top10/master/2021/docs/{slug}.md"
TOP10_SLUGS = [
    "A01_2021-Broken_Access_Control", "A02_2021-Cryptographic_Failures", "A03_2021-Injection",
    "A04_2021-Insecure_Design", "A05_2021-Security_Misconfiguration",
    "A06_2021-Vulnerable_and_Outdated_Components",
    "A07_2021-Identification_and_Authentication_Failures",
    "A08_2021-Software_and_Data_Integrity_Failures",
    "A09_2021-Security_Logging_and_Monitoring_Failures", "A10_2021-Server-Side_Request_Forgery_%28SSRF%29",
]


def _strip_front_matter(md: str) -> str:
    md = re.sub(r"^---\n.*?\n---\n", "", md, flags=re.S)
    return re.sub(r"<!--.*?-->", "", md, flags=re.S)


def cheatsheets(limit: int | None = None) -> Iterator[dict]:
    data = http_get(ARCHIVE).content
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = sorted(n for n in zf.namelist() if "/cheatsheets/" in n and n.endswith(".md"))
        for n in names[:limit]:
            name = n.rsplit("/", 1)[-1][:-3]
            text = _strip_front_matter(zf.read(n).decode("utf-8", "ignore"))
            if len(text) < 300:
                continue
            title = name.replace("_", " ")
            if not re.match(r"^#\s", text.lstrip()):
                text = f"# {title}\n\n{text}"
            yield make_doc(
                source_id=SITE.format(name=name), title=f"OWASP {title}", url=SITE.format(name=name),
                publisher="OWASP", license="CC BY-SA 4.0", framework="owasp-cheatsheets",
                doc_type="owasp_cheatsheet", text=text,
            )


def top10() -> Iterator[dict]:
    for slug in TOP10_SLUGS:
        url = TOP10_RAW.format(slug=slug)
        try:
            text = _strip_front_matter(http_get(url).content.decode("utf-8", "ignore"))
        except RuntimeError as exc:
            print(f"  ! skipped {slug}: {exc}")
            continue
        code = slug.split("_")[0]
        title = slug.split("-", 1)[1].replace("_", " ").replace("%28", "(").replace("%29", ")")
        page = f"https://owasp.org/Top10/{slug}/"
        yield make_doc(
            source_id=page, title=f"OWASP Top 10:2021 {code} {title}", url=page, publisher="OWASP",
            license="CC BY-SA 4.0", framework="owasp-top10", doc_type="owasp_top10",
            text=f"# {code}:2021 {title}\n\n{text}",
        )
