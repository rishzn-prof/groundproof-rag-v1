
"""Heading-aware, code-preserving chunker (adapted from the original GroundProof baseline).

Adds framework / doc_type metadata and exact security identifiers (CVE, CWE, ATT&CK,
NIST control ids) to every chunk so retrieval can do exact-match lookups.
"""
import json
import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.text_utils import extract_identifiers  # noqa: E402


# =========================================
# 1. PROJECT PATHS
# =========================================

ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = ROOT / "data" / "processed" / "documents.jsonl"
OUTPUT_FILE = ROOT / "data" / "processed" / "chunks_owasp_only.jsonl"


# =========================================
# 2. CHUNKING CONFIGURATION
# =========================================

MAX_CHARS = 1800
OVERLAP = 250


# =========================================
# 3. GENERATE STABLE IDENTIFIERS
# =========================================

def generate_id(value: str) -> str:
    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()[:20]


# =========================================
# 4. PRESERVE TEXT AND CODE FORMATTING
# =========================================

def normalize_text(text: str) -> str:
    """Normalize whitespace without destroying line breaks."""

    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")
    text = text.replace("\xa0", " ")

    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


# =========================================
# 5. SPLIT LONG TEXT SAFELY
# =========================================

def split_long_text(
    text: str,
    max_chars: int = MAX_CHARS,
    overlap: int = OVERLAP
):
    """
    Split long text while preserving line breaks.

    Prefer paragraph and line boundaries.
    Fall back to character boundaries when necessary.
    """

    if max_chars <= 0:
        raise ValueError("max_chars must be positive")

    if overlap < 0 or overlap >= max_chars:
        raise ValueError("Invalid overlap configuration")

    text = text.strip()

    if len(text) <= max_chars:
        return [text] if text else []

    pieces = []
    start = 0

    while start < len(text):

        end = min(start + max_chars, len(text))

        if end < len(text):

            # Prefer a paragraph boundary.
            boundary = text.rfind("\n\n", start, end)

            # Otherwise prefer a line boundary.
            if boundary <= start:
                boundary = text.rfind("\n", start, end)

            # Otherwise prefer a word boundary.
            if boundary <= start:
                boundary = text.rfind(" ", start, end)

            if boundary > start:
                end = boundary

        piece = text[start:end].strip()

        if piece:
            pieces.append(piece)

        if end >= len(text):
            break

        next_start = max(0, end - overlap)

        # Avoid infinite loops.
        if next_start <= start:
            next_start = end

        start = next_start

        # Remove leading whitespace without changing internal formatting.
        while start < len(text) and text[start].isspace():
            start += 1

    return pieces


# =========================================
# 6. EXTRACT HEADING-AWARE TEXT BLOCKS
# =========================================


def extract_blocks(text: str):
    """
    Extract sections while preserving paragraph
    boundaries and code block formatting.
    """

    lines = text.splitlines()

    heading_stack = []
    blocks = []
    paragraph_lines = []

    in_code_block = False
    code_lines = []
    code_fence = None

    def current_section():
        return " > ".join(heading_stack) or "General"

    def flush_paragraph():
        nonlocal paragraph_lines

        content = "\n".join(paragraph_lines).strip()

        if content:
            blocks.append({
                "section_heading": current_section(),
                "text": content
            })

        paragraph_lines = []

    def flush_code():
        nonlocal code_lines

        content = "\n".join(code_lines)

        if content.strip():
            blocks.append({
                "section_heading": current_section(),
                "text": content
            })

        code_lines = []

    for line in lines:

        stripped = line.strip()

        # Detect fenced code blocks.
        fence_match = re.match(r"^\s*(```+|~~~+)", line)

        if fence_match:

            flush_paragraph()

            fence = fence_match.group(1)

            if not in_code_block:
                in_code_block = True
                code_fence = fence[0]
                code_lines = [line]

            elif fence[0] == code_fence:
                code_lines.append(line)
                flush_code()
                in_code_block = False
                code_fence = None

            else:
                code_lines.append(line)

            continue

        # Preserve every line inside a code block.
        if in_code_block:
            code_lines.append(line)
            continue

        if not stripped:
            flush_paragraph()
            continue

        # Ignore standalone code labels.
        if stripped.upper() == "CODE:":
           flush_paragraph()
           continue

        # Detect Markdown headings.
        heading_match = re.match(
            r"^(#{1,6})\s+(.+?)\s*#*$",
            stripped
        )

        if heading_match:

            flush_paragraph()

            level = len(heading_match.group(1))
            heading_text = heading_match.group(2).strip()

            heading_stack[:] = heading_stack[:level - 1]
            heading_stack.append(heading_text)

            continue

        # Collect ordinary paragraph lines.
        paragraph_lines.append(line.rstrip())

    flush_paragraph()

    # Handle unfinished code fences safely.
    if in_code_block:
        flush_code()

    return blocks



# =========================================
# 7. CREATE SECTION-AWARE CHUNKS
# =========================================

def make_chunks(
    text: str,
    max_chars: int = MAX_CHARS,
    overlap: int = OVERLAP
):

    if max_chars <= 0:
        raise ValueError("max_chars must be positive")

    if overlap < 0 or overlap >= max_chars:
        raise ValueError("Overlap must be smaller than max_chars")

    text = normalize_text(text)

    blocks = extract_blocks(text)

    chunks = []

    current_text = ""
    current_section = None

    def save_current():
        nonlocal current_text

        if current_text.strip():
            chunks.append({
                "section_heading": current_section or "General",
                "text": current_text.strip()
            })

        current_text = ""

    for block in blocks:

        section = block["section_heading"]
        block_text = block["text"].strip()

        if not block_text:
            continue

        # Do not carry overlap across sections.
        if current_section is not None and section != current_section:
            save_current()

        current_section = section

        # Split oversized blocks independently.
        if len(block_text) > max_chars:

            save_current()

            pieces = split_long_text(
                block_text,
                max_chars,
                overlap
            )

            for piece in pieces:
                if len(piece) > max_chars:
                    raise ValueError("Chunk exceeded maximum length")

                chunks.append({
                    "section_heading": section,
                    "text": piece
                })

            continue

        separator = "\n\n" if current_text else ""

        candidate = current_text + separator + block_text

        if len(candidate) <= max_chars:

            current_text = candidate

        else:

            previous_tail = (
                current_text[-overlap:]
                if overlap and current_text
                else ""
            )

            save_current()

            # Never allow overlap to exceed MAX_CHARS.
            available = max_chars - len(block_text)

            if available > 0 and previous_tail:

                safe_overlap = previous_tail[-min(
                    overlap,
                    available - 2
                ):] if available > 2 else ""

                candidate = (
                    safe_overlap + "\n\n" + block_text
                    if safe_overlap
                    else block_text
                )

                current_text = candidate

            else:
                current_text = block_text

    save_current()

    # Final safety validation.
    for chunk in chunks:
        if len(chunk["text"]) > max_chars:
            raise ValueError(
                f"Chunk exceeds {max_chars} characters"
            )

    return chunks


# =========================================
# 8. LOAD ORIGINAL DOCUMENTS
# =========================================

def load_documents():

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Document file not found: {INPUT_FILE}"
        )

    documents = []

    with INPUT_FILE.open("r", encoding="utf-8") as file:

        for line_number, line in enumerate(file, start=1):

            if not line.strip():
                continue

            try:
                document = json.loads(line)

                if not isinstance(document, dict):
                    raise ValueError("Document must be a JSON object")

                documents.append(document)

            except json.JSONDecodeError as error:

                raise ValueError(
                    f"Invalid JSON on line {line_number}"
                ) from error

    return documents


# =========================================
# 9. PROCESS DOCUMENTS
# =========================================

def process_documents(documents):
    """Convert normalized source documents into canonical, provenance-rich chunks."""
    all_chunks = []

    for document in documents:
        print("\nProcessing:", document.get("title", "Unknown"))

        required = ("title", "url", "text")
        missing = [key for key in required if not document.get(key)]
        if missing:
            raise ValueError(f"Missing document fields: {missing}")

        source_url = document["url"]
        source_id = document.get("source_id") or generate_id(source_url)
        framework = document.get("framework", "unknown")
        text_chunks = make_chunks(document["text"])
        print("Generated chunks:", len(text_chunks))

        for index, chunk in enumerate(text_chunks):
            raw_chunk_text = chunk["text"].strip()

            # CWE source records often carry the weakness name outside the body.
            # Include it in the searchable text while preserving the source metadata.
            if framework == "cwe":
                chunk_text = f"{document['title']}\n\n{raw_chunk_text}"
            else:
                chunk_text = raw_chunk_text

            if not chunk_text or re.fullmatch(r"[-*_|\\s]{3,}", chunk_text.strip()):
                continue

            chunk_id = generate_id(f"{source_id}|{index}|{chunk_text}")
            chunk_record = {
                "chunk_id": chunk_id,
                "source_id": source_id,
                "title": document["title"],
                "url": source_url,
                "publisher": document.get("publisher", "Unknown"),
                "license": document.get("license", "Unknown"),
                "retrieved_at": document.get("retrieved_at", "Unknown"),
                "chunk_index": index,
                "section_heading": chunk["section_heading"],
                "framework": framework,
                "doc_type": document.get("doc_type", "unknown"),
                "identifiers": extract_identifiers(
                    f"{document['title']} {chunk['section_heading']} {chunk_text}"
                ),
                "text": chunk_text,
            }
            all_chunks.append(chunk_record)

    return all_chunks


# =========================================
# 10. SAVE CHUNKS
# =========================================

def save_chunks(chunks):

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with OUTPUT_FILE.open("w", encoding="utf-8") as file:

        for chunk in chunks:

            file.write(
                json.dumps(
                    chunk,
                    ensure_ascii=False
                ) + "\n"
            )

    print("\n================================")
    print("GROUNDPROOF CHUNKING COMPLETED")
    print("================================")

    print("Total chunks:", len(chunks))
    print("Maximum chunk size:", MAX_CHARS)
    print("Overlap:", OVERLAP)
    print("Output file:", OUTPUT_FILE)


# =========================================
# 11. MAIN EXECUTION
# =========================================

def main():

    documents = load_documents()

    print("Documents loaded:", len(documents))

    if not documents:
        raise SystemExit("No documents available.")

    frameworks = {str(document.get("framework", "")).strip() for document in documents}
    if frameworks != {"owasp-cheatsheets"}:
        raise SystemExit(
            "This production chunking command accepts OWASP Cheat Sheets only. "
            f"Found frameworks: {sorted(frameworks)}. Re-run OWASP-only ingestion first."
        )

    chunks = process_documents(documents)

    if not chunks:
        raise SystemExit("No chunks generated.")

    save_chunks(chunks)


if __name__ == "__main__":
    main()
