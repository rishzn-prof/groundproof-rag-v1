"""Central configuration (env-driven)."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
DOCUMENTS_FILE = PROCESSED_DIR / "documents.jsonl"
_chunks_path = Path(os.getenv("CHUNKS_FILE", str(PROCESSED_DIR / "chunks_owasp_only.jsonl")))
CHUNKS_FILE = _chunks_path if _chunks_path.is_absolute() else ROOT / _chunks_path

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
GENERATION_MODEL = os.getenv("GENERATION_MODEL", "qwen3.5:4b")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "embeddinggemma")
VECTOR_SIZE = int(os.getenv("VECTOR_SIZE", "768"))

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
COLLECTION_NAME = os.getenv("COLLECTION_NAME", "groundproof_owasp_hybrid")
INDEXED_FRAMEWORK = "owasp-cheatsheets"
DENSE_VECTOR = "dense"
SPARSE_VECTOR = "sparse"

TOP_K = int(os.getenv("TOP_K", "6"))
NUM_CTX = int(os.getenv("NUM_CTX", "8192"))
MAX_CONTEXT_CHARS = int(os.getenv("MAX_CONTEXT_CHARS", "9000"))

# Minimum dense cosine similarity for a chunk to count as evidence when it has
# no exact-identifier match. Calibrate with scripts/evaluate.py.
RELEVANCE_THRESHOLD = float(os.getenv("RELEVANCE_THRESHOLD", "0.35"))
MIN_KEYWORD_OVERLAP = float(os.getenv("MIN_KEYWORD_OVERLAP", "0.50"))

CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
MAX_QUESTION_CHARS = 2000
