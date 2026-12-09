# GroundProof — project summary

A local, bounded cybersecurity RAG assistant that answers using the indexed OWASP Cheat Sheet Series only.

## Architecture

- FastAPI backend
- Next.js + TypeScript frontend
- Ollama `embeddinggemma` embeddings (768 dimensions)
- Ollama `qwen3.5:4b` generation
- Qdrant named dense + sparse vectors
- Hybrid retrieval with Reciprocal Rank Fusion
- Evidence relevance gate, reranking and deduplication
- Prompt-injection screening for user input and retrieved content
- Citation-label validation and out-of-domain abstention

## Active corpus

- 3,537 OWASP chunks in the included JSONL file
- 139 OWASP source documents
- 3,536 indexable chunks after quarantining one separator-only record
- No CWE documents are indexed by the active deployment

## Security and evaluation

- Input instruction-override and prompt-exfiltration detection
- Retrieved title/heading/body scanning
- Evidence-only generation
- Structural citation checks
- OWASP-supported questions and out-of-domain evaluation
- Adversarial prompt test set
- Known limitations and failure modes documented

## Start

Extract the ZIP and run `RUN_GROUNDPROOF.bat` on Windows 11 with Python 3.12, Node.js 20+, Docker Desktop and Ollama installed.
