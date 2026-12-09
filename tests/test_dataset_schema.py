import json
import unittest
from pathlib import Path

from scripts.dataset_schema import canonicalize_chunk, rejection_reason


class CanonicalSchemaTests(unittest.TestCase):
    def test_current_schema_is_preserved(self):
        row = {
            "chunk_id": "abc123",
            "source_id": "https://example.test/doc",
            "title": "Example",
            "url": "https://example.test/doc",
            "section_heading": "Example > Intro",
            "framework": "owasp-cheatsheets",
            "doc_type": "owasp_cheatsheet",
            "identifiers": [],
            "text": "A useful weakness description.",
        }
        normalized = canonicalize_chunk(row)
        self.assertEqual(normalized["chunk_id"], "abc123")
        self.assertEqual(normalized["source_id"], row["source_id"])
        self.assertEqual(normalized["title"], "Example")
        self.assertEqual(normalized["identifiers"], [])

    def test_legacy_aliases_are_normalized(self):
        row = {
            "id": "legacy-1",
            "source_url": "https://example.test/legacy",
            "doc_title": "Legacy document",
            "context": "Legacy document > Intro",
            "framework": "owasp-cheatsheets",
            "text": "Legacy content with useful detail.",
        }
        normalized = canonicalize_chunk(row)
        self.assertEqual(normalized["chunk_id"], "legacy-1")
        self.assertEqual(normalized["source_id"], row["source_url"])
        self.assertEqual(normalized["title"], row["doc_title"])
        self.assertEqual(normalized["url"], row["source_url"])
        self.assertEqual(normalized["doc_type"], "owasp_cheatsheet")

    def test_missing_required_fields_fail(self):
        with self.assertRaisesRegex(ValueError, "chunk_id"):
            canonicalize_chunk({"text": "missing required metadata"})

    def test_separator_only_record_is_quarantined_not_misidentified(self):
        row = canonicalize_chunk({
            "chunk_id": "separator",
            "source_id": "https://example.test/doc",
            "title": "Example",
            "url": "https://example.test/doc",
            "section_heading": "Example > Section",
            "framework": "owasp-cheatsheets",
            "text": "---",
        })
        self.assertEqual(rejection_reason(row), "separator_only")

    def test_included_corpus_ids_and_counts(self):
        root = Path(__file__).resolve().parents[1]
        corpus = root / "data" / "processed" / "chunks_owasp_only.jsonl"
        if not corpus.exists():
            self.skipTest("processed corpus is not included in this checkout")
        seen = set()
        counts = {}
        with corpus.open(encoding="utf-8-sig") as fh:
            for line_no, line in enumerate(fh, 1):
                if not line.strip():
                    continue
                row = canonicalize_chunk(json.loads(line), line_number=line_no)
                self.assertNotIn(row["chunk_id"], seen)
                seen.add(row["chunk_id"])
                counts[row["framework"]] = counts.get(row["framework"], 0) + 1
        self.assertEqual(len(seen), 3537)
        self.assertEqual(counts, {"owasp-cheatsheets": 3537})


if __name__ == "__main__":
    unittest.main()
