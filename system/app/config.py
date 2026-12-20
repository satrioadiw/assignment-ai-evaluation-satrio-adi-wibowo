"""
Konfigurasi terpusat aplikasi IT Helpdesk Assistant (Optimized).
Memuat system/.env secara eksplisit saat dijalankan lokal tanpa menimpa env Docker.
"""

import os
from functools import lru_cache
from dotenv import load_dotenv
from google import genai

_ENV_PATH = os.path.join(os.path.dirname(__file__), "..", ".env")
load_dotenv(dotenv_path=_ENV_PATH, override=False)

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "gemini-embedding-001").strip()

SIMILARITY_THRESHOLD = float(os.environ.get("SIMILARITY_THRESHOLD", "0.58"))
DEFAULT_TOP_K = int(os.environ.get("DEFAULT_TOP_K", "3"))
MAX_MULTI_TOPIC_CHUNKS = int(os.environ.get("MAX_MULTI_TOPIC_CHUNKS", "12"))
MAX_QUERY_LENGTH = int(os.environ.get("MAX_QUERY_LENGTH", "500"))
MAX_OUTPUT_TOKENS = int(os.environ.get("MAX_OUTPUT_TOKENS", "768"))
LLM_TIMEOUT_SECONDS = float(os.environ.get("LLM_TIMEOUT_SECONDS", "15"))
RATE_LIMIT_PER_MIN = int(os.environ.get("RATE_LIMIT_PER_MIN", "30"))
INCLUDE_METRICS_IN_RESPONSE = os.environ.get("INCLUDE_METRICS_IN_RESPONSE", "true").lower() == "true"

# Tarif Paid Tier resmi Google AI Studio per 1 juta token (USD) — diverifikasi Desember 2026
MODEL_PRICING_USD_PER_1M = {
    "gemini-3.5-flash-lite": {"input": 0.30, "output": 2.50},
    "gemini-3.6-flash": {"input": 0.75, "output": 3.75},  # berlaku s.d. 31 Des 2026 ($1.50/$7.50 mulai 1 Jan 2027)
    "gemini-embedding-001": {"input": 0.15, "output": 0.0},
    "gemini-embedding-2": {"input": 0.20, "output": 0.0},
}


@lru_cache(maxsize=1)
def get_client() -> genai.Client:
    """Lazy singleton Gemini client; membersihkan spasi & tanda kutip yang tidak sengaja terbawa."""
    raw_key = os.environ.get("GEMINI_API_KEY", "").strip().strip('"').strip("'")
    if not raw_key or raw_key.startswith("GANTI_DENGAN"):
        raise RuntimeError("GEMINI_API_KEY belum dikonfigurasi pada environment / system/.env.")
    return genai.Client(api_key=raw_key)
