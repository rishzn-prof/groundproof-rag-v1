"""Load .md / .txt / .html documents and convert HTML to clean markdown."""
import json
import os
import re
from html.parser import HTMLParser

SKIP = {"script", "style", "nav", "footer", "aside", "form", "noscript", "svg", "button", "iframe"}


class _H2M(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.pre = [], 0, False
        self.table = self.row = self.cell = None
        self.title, self.in_title = "", False

    def _block(self):
        self.out.append("\n\n")

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
            return
        if self.skip:
            return
        if tag == "title":
            self.in_title = True
        elif re.fullmatch(r"h[1-6]", tag):
            self._block()
            self.out.append("#" * int(tag[1]) + " ")
        elif tag == "pre":
            self._block()
            self.out.append("```\n")
            self.pre = True
        elif tag in ("p", "div", "section", "article", "ul", "ol", "blockquote"):
            self._block()
        elif tag == "li":
            self.out.append("\n- ")
        elif tag == "br":
            self.out.append("\n")
        elif tag == "table":
            self._block()
            self.table = []
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.cell = []
        elif tag == "code" and not self.pre and self.cell is None:
            self.out.append("`")

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(self.skip - 1, 0)
            return
        if self.skip:
            return
        if tag == "title":
            self.in_title = False
        elif re.fullmatch(r"h[1-6]", tag):
            self._block()
        elif tag == "pre":
            self.out.append("\n```\n\n")
            self.pre = False
        elif tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append(" ".join(self.cell).strip().replace("|", "\\|"))
            self.cell = None
        elif tag == "tr" and self.row is not None and self.table is not None:
            self.table.append(self.row)
            self.row = None
        elif tag == "table" and self.table is not None:
            rows = [r for r in self.table if r]
            if rows:
                w = max(len(r) for r in rows)
                rows = [r + [""] * (w - len(r)) for r in rows]
                lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * w]
                lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
                self.out.append("\n".join(lines))
            self.table = None
            self._block()
        elif tag == "code" and not self.pre and self.cell is None:
            self.out.append("`")
        elif tag in ("p", "div", "section", "article", "ul", "ol", "blockquote"):
            self._block()

    def handle_data(self, data):
        if self.skip:
            return
        if self.in_title:
            self.title += data
        elif self.cell is not None:
            self.cell.append(re.sub(r"\s+", " ", data).strip())
        elif self.pre:
            self.out.append(data)
        else:
            self.out.append(re.sub(r"\s+", " ", data))


def html_to_markdown(html):
    p = _H2M()
    p.feed(html)
    md = "".join(p.out)
    lines, in_fence = [], False
    for l in md.split("\n"):
        if l.startswith("```"):
            in_fence = not in_fence
            lines.append(l.strip())
        else:
            lines.append(l.rstrip("\n") if in_fence else l.strip())
    return "\n".join(lines), p.title.strip()


def parse_front_matter(text):
    m = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}, text
    meta = {}
    for ln in m.group(1).split("\n"):
        if ":" in ln:
            k, v = ln.split(":", 1)
            meta[k.strip().lower()] = v.strip().strip("'\"")
    return meta, text[m.end():]


def load_documents(root, base_url="", framework="unspecified", sources_json=None):
    sources = {}

    if sources_json and os.path.exists(sources_json):
        with open(sources_json, encoding="utf-8") as f:
            sources = json.load(f)

    docs = []

    placeholder_markers = (
        "PUT_FILES_HERE",
        "save them here manually",
        "run tools/fetch_owasp.py from the project root"
    )

    for dp, _, files in os.walk(root):
        for fn in sorted(files):

            # Exclude known instructional placeholder files.
            if fn.lower() in {
                "put_files_here.txt",
                "readme_placeholder.txt"
            }:
                continue

            ext = os.path.splitext(fn)[1].lower()

            if ext not in (".md", ".markdown", ".txt", ".html", ".htm"):
                continue

            path = os.path.join(dp, fn)
            rel = os.path.relpath(path, root).replace(os.sep, "/")

            with open(path, encoding="utf-8", errors="replace") as f:
                raw = f.read()

            # Skip known instructional placeholder content.
            if any(marker.lower() in raw.lower()
                   for marker in placeholder_markers):
                continue

            html_title = ""

            if ext in (".html", ".htm"):
                text, html_title = html_to_markdown(raw)
                meta = {}
            else:
                meta, text = parse_front_matter(raw)

            h1 = re.search(r"^#\s+(.+)$", text, re.M)

            title = (
                meta.get("title")
                or (h1.group(1).strip() if h1 else "")
                or html_title
                or os.path.splitext(fn)[0]
            )

            url = (
                meta.get("source_url")
                or sources.get(rel)
                or sources.get(fn)
                or (
                    base_url.rstrip("/") + "/" + rel
                    if base_url
                    else "file://" + rel
                )
            )

            docs.append({
                "path": rel,
                "title": title,
                "url": url,
                "framework": meta.get("framework", framework),
                "text": text
            })

    return docs

