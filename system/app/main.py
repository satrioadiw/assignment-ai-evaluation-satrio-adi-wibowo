"""
Entry point FastAPI — IT Helpdesk Assistant (Optimized).
Perbaikan: lifespan modern (ganti @app.on_event deprecated), validasi Pydantic,
rate limiter per IP, Request-ID logging, proper HTTP status codes (422/429/503/504),
dan header observability (X-Latency-Ms, X-Total-Tokens).
"""

import asyncio
import logging
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from app.config import INCLUDE_METRICS_IN_RESPONSE, MAX_QUERY_LENGTH, RATE_LIMIT_PER_MIN
from app.rag import build_index
from app.router import handle_query

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

# Rate limiter sederhana in-memory (sliding window 60 detik per IP)
_rate_buckets: Dict[str, deque] = defaultdict(deque)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Membangun / memuat FAISS index sekali saat startup aplikasi."""
    try:
        build_index()
    except Exception as exc:
        logger.exception("Gagal membangun FAISS index saat startup: %s", exc)
    yield


app = FastAPI(title="IT Helpdesk Assistant API (Optimized)", version="2.0.0", lifespan=lifespan)


class AskRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=MAX_QUERY_LENGTH)

    @field_validator("query")
    @classmethod
    def strip_and_check_empty(cls, v: str) -> str:
        # Hapus karakter null/control berbahaya selain spasi/newline/tab
        cleaned = "".join(ch for ch in v if ch.isprintable() or ch in "\n\t").strip()
        if not cleaned:
            raise ValueError("Pertanyaan tidak boleh kosong atau hanya berisi spasi.")
        return cleaned


class AskResponse(BaseModel):
    status: str
    intent: str
    data: str
    metrics: Optional[Dict[str, Any]] = None


@app.middleware("http")
async def add_request_id_and_rate_limit(request: Request, call_next):
    req_id = str(uuid.uuid4())[:8]
    request.state.request_id = req_id

    if request.url.path == "/ask":
        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        bucket = _rate_buckets[client_ip]
        while bucket and now - bucket[0] > 60:
            bucket.popleft()
        if len(bucket) >= RATE_LIMIT_PER_MIN:
            return JSONResponse(
                status_code=429,
                content={
                    "status": "error",
                    "intent": "rate_limited",
                    "data": "Terlalu banyak permintaan dalam 1 menit. Silakan tunggu sebentar lalu coba lagi.",
                    "request_id": req_id,
                },
                headers={"X-Request-ID": req_id},
            )
        bucket.append(now)

    response = await call_next(request)
    response.headers["X-Request-ID"] = req_id
    return response


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
async def ask(request: AskRequest, raw_request: Request, response: Response):
    req_id = getattr(raw_request.state, "request_id", "-")
    try:
        result = await handle_query(request.query)
        metrics = result.get("metrics", {})
        response.headers["X-Latency-Ms"] = str(metrics.get("total_ms", 0))
        response.headers["X-Total-Tokens"] = str(metrics.get("total_tokens", 0))
        if not INCLUDE_METRICS_IN_RESPONSE:
            result = {k: v for k, v in result.items() if k != "metrics"}
        logger.info(
            "req_id=%s intent=%s status=%s total_ms=%s tokens=%s",
            req_id,
            result.get("intent"),
            result.get("status"),
            metrics.get("total_ms"),
            metrics.get("total_tokens"),
        )
        return AskResponse(**result)

    except asyncio.TimeoutError:
        logger.warning("req_id=%s timeout saat memanggil Gemini API", req_id)
        raise HTTPException(
            status_code=504,
            detail="Waktu pemrosesan ke layanan AI habis. Silakan coba kembali beberapa saat lagi.",
        )
    except Exception:
        # Tidak pernah membocorkan nama exception / stack trace mentah ke pengguna!
        logger.exception("req_id=%s unexpected error pada /ask", req_id)
        raise HTTPException(
            status_code=503,
            detail="Layanan sedang mengalami gangguan sementara. Silakan coba lagi atau hubungi tim IT Support.",
        )
