"""Generic HTML/PDF adapters for sources without a machine-readable feed
(NIST CSF 2.0, CIS Controls, OWASP GenAI/LLM Top 10)."""
from __future__ import annotations

import io
import re
from typing import Iterator
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .common import http_get, make_doc


def html_to_markdown(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select("nav, aside, script, style, footer, header, form, noscript, .cookie, [role=navigation]"):
        tag.decompose()
    root = soup.select_one("article") or soup.select_one("main") or soup.body or soup
    title = (soup.find("h1") or soup.title or root).get_text(" ", strip=True)
    parts: list[str] = []
    for el in root.find_all(["h1", "h2", "h3", "h4", "p", "li", "pre"]):
        text = el.get_text(" ", strip=True)
        if not text:
            continue
        if el.name == "pre":
            parts.append(f"```text\n{el.get_text()}\n```")
        elif el.name == "li":
            parts.append(f"- {text}")
        elif el.name.startswith("h"):
            parts.append(f"{'#' * int(el.name[1])} {text}")
        else:
            parts.append(text)
    return title, "\n\n".join(parts)


def html_page(url: str, *, publisher: str, license: str, framework: str, title: str | None = None) -> dict | None:
    page_title, md = html_to_markdown(http_get(url).text)
    if len(md) < 300:
        return None
    title = title or page_title
    if not md.lstrip().startswith("# "):
        md = f"# {title}\n\n{md}"
    return make_doc(source_id=url, title=title, url=url, publisher=publisher, license=license,
                    framework=framework, doc_type="web_page", text=md)


def crawl(index_url: str, link_pattern: str, **meta) -> Iterator[dict]:
    """Fetch an index page and every linked page whose href matches ``link_pattern``."""
    soup = BeautifulSoup(http_get(index_url).text, "html.parser")
    links = sorted({urljoin(index_url, a["href"]).split("#")[0] for a in soup.find_all("a", href=True)
                    if re.search(link_pattern, urljoin(index_url, a["href"]))})
    for link in links:
        try:
            if doc := html_page(link, **meta):
                yield doc
        except RuntimeError as exc:
            print(f"  ! skipped {link}: {exc}")


def pdf(url: str, *, title: str, publisher: str, license: str, framework: str, local_path: str | None = None) -> dict | None:
    """Extract a PDF page by page so citations can point to 'Page N'."""
    from pypdf import PdfReader  # lazy import

    if local_path:
        reader = PdfReader(local_path)
    else:
        reader = PdfReader(io.BytesIO(http_get(url).content))
    sections = [f"# {title}"]
    for number, page in enumerate(reader.pages, start=1):
        text = re.sub(r"[ \t]+", " ", page.extract_text() or "").strip()
        if len(text) > 80:
            sections.append(f"## Page {number}\n\n{text}")
    if len(sections) < 2:
        return None
    return make_doc(source_id=url, title=title, url=url, publisher=publisher, license=license,
                    framework=framework, doc_type="pdf", text="\n\n".join(sections))
