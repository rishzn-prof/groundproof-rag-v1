import json
import os
import tempfile
import unittest

from groundproof_fix.chunking import chunk_markdown, HEADING_RE
from groundproof_fix.cleaning import clean_text, learn_boilerplate
from groundproof_fix.config import Config
from groundproof_fix.cwe import chunk_cwe_record, detect_cwe_id
from groundproof_fix.embed import HashingEmbedder, ValidationError, embed_validated
from groundproof_fix.ingest import html_to_markdown
from groundproof_fix.pipeline import run_pipeline
from groundproof_fix.validate import validate_all

KW = dict(doc_title="Doc", source_url="https://x/y", framework="T")


class T(unittest.TestCase):
    def test_cleaning_removes_artifacts_keeps_code(self):
        src = "Home > Docs > X\n-----\nPage 3 of 10\nReal text here that matters.\n```\n-----\nPage 3\n```\n"
        out = clean_text(src)
        self.assertIn("Real text", out)
        self.assertNotIn("Home >", out)
        self.assertEqual(out.count("-----"), 1)       # only the one inside the code fence
        self.assertIn("Page 3\n```", out)

    def test_no_heading_only_chunks(self):
        md = "# A\n\n## B\n\n### C\n\nBody text for C that is long enough to matter. " * 1
        for c in chunk_markdown(md, **KW):
            body = [l for l in c.text.split("\n") if l.strip() and not HEADING_RE.match(l)]
            self.assertTrue(body, c.text)

    def test_orphan_heading_merged_into_next(self):
        md = "# T\n\n## Mitigation\n\n## Details\n\n" + "Use parameterized queries. " * 20
        cs = chunk_markdown(md, **KW)
        self.assertEqual(len(cs), 1)
        self.assertIn("Mitigation", cs[0].text)

    def test_code_and_table_preserved(self):
        code = "```python\n" + "\n".join(f"x{i} = {i}" for i in range(30)) + "\n```"
        table = "| a | b |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |"
        md = f"# T\n\n## S\n\nIntro sentence that explains this example well enough.\n\n{code}\n\n{table}\n"
        cs = chunk_markdown(md, **KW, cfg=Config(max_chars=2000))
        self.assertTrue(any(code in c.text for c in cs))
        self.assertTrue(any(table in c.text for c in cs))

    def test_oversize_code_stays_fenced(self):
        code = "```js\n" + "\n".join(f"var a{i} = {i};" for i in range(200)) + "\n```"
        cs = chunk_markdown("# T\n\n## S\n\n" + code, **KW, cfg=Config(max_chars=400, min_chars=50))
        self.assertGreater(len(cs), 1)
        for c in cs:
            self.assertEqual(c.text.count("```") % 2, 0, c.text[:50])

    def test_oversize_table_repeats_header(self):
        rows = "\n".join(f"| r{i} | v{i} |" for i in range(80))
        cs = chunk_markdown(f"# T\n\n## S\n\n| k | v |\n|---|---|\n{rows}", **KW,
                            cfg=Config(max_chars=300, min_chars=50))
        self.assertGreater(len(cs), 1)
        self.assertTrue(all("| k | v |\n|---|---|" in c.text for c in cs))

    def test_provenance_and_context(self):
        cs = chunk_markdown("# Doc\n\n## Sec\n\n" + "Some real content here. " * 15, **KW)
        c = cs[0]
        self.assertEqual((c.source_url, c.framework, c.doc_title, c.section_heading),
                         ("https://x/y", "T", "Doc", "Sec"))
        self.assertEqual(c.context, "Doc > Sec")

    def test_prose_overlap_and_size(self):
        text = " ".join(f"Sentence number {i} says something useful." for i in range(120))
        cs = chunk_markdown("# T\n\n## S\n\n" + text, **KW, cfg=Config(max_chars=500, min_chars=50, overlap_chars=80))
        self.assertGreater(len(cs), 2)
        self.assertTrue(all(len(c.text) <= 500 + 100 for c in cs))

    def test_cwe_record(self):
        rec = {"ID": "79", "Name": "Cross-site Scripting", "Description": "Improper neutralization of input.",
               "PotentialMitigations": [{"Phase": "Implementation", "Description": "Encode all output."}],
               "DemonstrativeExamples": [{"ExampleCode": "echo $_GET['x'];"}]}
        cs = chunk_cwe_record(rec)
        self.assertTrue(all(c.cwe_id == "CWE-79" and "CWE-79" in c.context for c in cs))
        mit = [c for c in cs if c.chunk_type == "cwe_mitigations"][0]
        self.assertIn("Encode all output", mit.text)
        self.assertTrue(any("```" in c.text for c in cs if c.chunk_type == "cwe_demonstrative_examples"))
        self.assertEqual(detect_cwe_id("CWE-89: SQLi", ""), "CWE-89")
        self.assertEqual(detect_cwe_id("", "https://cwe.mitre.org/data/definitions/22.html"), "CWE-22")

    def test_validation_tiers(self):
        good = chunk_markdown("# Doc\n\n## S\n\n" + "Valid explanatory content. " * 10, **KW)
        short = chunk_markdown("# Doc\n\nTiny.", **KW, cfg=Config(min_chars=1))
        anchored = chunk_markdown("# T\n\n## M\n\nUse a strict CSP header.", **KW, cwe_id="CWE-79", cfg=Config(min_chars=1))
        junk = chunk_markdown("-----", **KW)
        for c in anchored: c.chunk_type = "cwe_mitigations"
        allc = good + short + anchored + junk
        validate_all(allc)
        self.assertTrue(all(c.tier == "ok" for c in good))
        self.assertEqual({c.tier for c in short}, {"reject"})        # too few alphanumerics
        self.assertEqual({c.tier for c in anchored}, {"ok"})
        self.assertTrue(all(c.tier == "reject" for c in junk))

    def test_embedding_gate(self):
        cs = chunk_markdown("# Doc\n\n## S\n\n" + "Valid explanatory content. " * 10, **KW)
        with self.assertRaises(ValidationError):
            embed_validated(cs, HashingEmbedder())                    # not validated yet
        validate_all(cs)
        self.assertEqual(len(embed_validated(cs, HashingEmbedder())), len(cs))

    def test_html(self):
        md, title = html_to_markdown("<html><head><title>T</title></head><body><nav>Home Menu</nav>"
                                     "<h1>Head</h1><p>Hello <code>x</code></p><pre>a\n  b</pre>"
                                     "<table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table>"
                                     "<footer>(c) Foo</footer></body></html>")
        self.assertEqual(title, "T")
        self.assertIn("# Head", md)
        self.assertIn("```\na\n  b\n```", md)
        self.assertIn("| A | B |", md)
        self.assertNotIn("Home Menu", md)
        self.assertNotIn("Foo", md)

    def test_learn_boilerplate(self):
        docs = [f"Shared footer line\nunique {i} content here" for i in range(10)]
        self.assertEqual(learn_boilerplate(docs)[0][2], "Shared footer line")

    def test_pipeline_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            inp, out = os.path.join(d, "in"), os.path.join(d, "out")
            os.makedirs(inp)
            for i in range(6):
                with open(os.path.join(inp, f"d{i}.md"), "w") as f:
                    f.write(f"---\ntitle: Doc {i}\n---\n# Doc {i}\n\n-----\n\nPage {i} of 6\n\n"
                            "## Intro\n\n" + f"Content for document {i}. " * 20 +
                            "\n\n## Empty\n\n## Code\n\n```c\nstrcpy(a,b);\n```\n")
            report, good, bad = run_pipeline(inp, out, framework="OWASP", base_url="https://o.org", embed="hashing")
            self.assertEqual(report["reject"], 0)
            self.assertTrue(report["embedded"])
            for n in ("chunks.jsonl", "rejects.jsonl", "validation_report.json", "embeddings.jsonl"):
                self.assertTrue(os.path.exists(os.path.join(out, n)), n)
            rows = [json.loads(l) for l in open(os.path.join(out, "chunks.jsonl"))]
            self.assertTrue(all(r["source_url"].startswith("https://o.org/") for r in rows))
            self.assertTrue(any("strcpy(a,b);" in r["text"] for r in rows))
            self.assertFalse(any("Page 1 of 6" in r["text"] for r in rows))


if __name__ == "__main__":
    unittest.main()
