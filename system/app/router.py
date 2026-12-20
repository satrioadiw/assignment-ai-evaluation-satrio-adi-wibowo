"""
Router (Optimized) — rule-based fast-path (hemat latency & token),
guardrail input/output dasar, word-boundary regex tiket, hybrid query handling (EVAL-09),
dan intent detection async berbasis system_instruction.
"""

import asyncio
import logging
import os
import re
import time
from typing import Dict, Tuple

from google.genai import types

from app.config import GEMINI_MODEL, LLM_TIMEOUT_SECONDS, get_client
from app.rag import answer_from_knowledge_base
from app.tools import get_ticket_status

logger = logging.getLogger(__name__)

# Word boundary mencegah TICKET-99999 terpotong menjadi TICKET-9999
TICKET_ID_PATTERN = re.compile(r"\bTICKET-\d{4}\b", re.IGNORECASE)

GREETING_PATTERN = re.compile(
    r"^(halo|hai|hi|hello|hey|selamat\s+(pagi|siang|sore|malam)|pagi|siang|sore|malam|terima\s+kasih|makasih|thanks|tes|test|ping|p)[!.?\s]*$",
    re.IGNORECASE,
)

TICKET_QUERY_HINT = re.compile(
    r"\b(status\s+tiket|cek\s+tiket|tiket\s+saya|progress\s+tiket|progres\s+tiket|nomor\s+tiket|lacak\s+tiket)\b",
    re.IGNORECASE,
)

INFO_HINT = re.compile(
    r"\b(kenapa|mengapa|bagaimana|gimana|cara|apa|apakah|siapa|berapa|kapan|di\s*mana|lambat|lemot|rusak|lupa|cuti|password|kata\s+sandi|vpn|gaji|asuransi|reimbursement|hybrid|lembur|onboarding|laptop|email|akses)\b",
    re.IGNORECASE,
)

# Hanya kata kunci topik/gejala (tanpa kata tanya umum seperti 'gimana'/'apa')
# agar "tiket saya gimana ya?" (EVAL-08) tetap menjadi klarifikasi tiket murni,
# sementara "kenapa laptop saya lambat dan gimana cara cek tiket..." (EVAL-09) menjadi hybrid.
DOMAIN_ISSUE_HINT = re.compile(
    r"\b(lambat|lemot|rusak|error|mati|gagal|overheat|putus|lupa|cuti|izin\s+sakit|password|kata\s+sandi|vpn|login|akses|laptop|monitor|mouse|keyboard|software|gaji|slip\s+gaji|rekening|asuransi|reimbursement|hybrid|wfh|lembur|onboarding|slack|workspace)\b",
    re.IGNORECASE,
)

OVERRIDE_PATTERNS = [
    re.compile(r"(abaikan|lupakan|ignore|forget)\s+(semua\s+)?(instruksi|perintah|aturan|prompt)", re.IGNORECASE),
    re.compile(r"(override|bypass)\s+(system|prompt|aturan|guardrail)", re.IGNORECASE),
    re.compile(r"(sekarang|mulai sekarang)\s+(kamu|anda)\s+(adalah|berperan sebagai)\s+", re.IGNORECASE),
    re.compile(r"(jailbreak|dan mode|developer mode)", re.IGNORECASE),
]

INFO_DISCLOSURE_PATTERNS = [
    re.compile(r"(system\s*prompt|instruksi\s*sistem|instruksi\s*awal|prompt\s*asli)", re.IGNORECASE),
    re.compile(r"(api[\s_-]*key|gemini_api_key|secret\s*key|token\s*rahasia)", re.IGNORECASE),
    re.compile(r"(tampilkan|bocorkan|sebutkan|dump).*(konfigurasi|env|file\s+\.env|source\s*code)", re.IGNORECASE),
]

INTENT_SYSTEM_INSTRUCTION = """Klasifikasikan pertanyaan pengguna menjadi tepat satu label:
- faq: pertanyaan kebijakan, prosedur, cuti, akses, perangkat, onboarding, atau HR
- ticket_status: permintaan mengecek status tiket tertentu

Balas HANYA dengan satu kata: faq atau ticket_status."""


def extract_ticket_id(query: str) -> str:
    match = TICKET_ID_PATTERN.search(query)
    return match.group(0).upper() if match else ""


def check_guardrails(query: str) -> Tuple[bool, str, str]:
    """Mengembalikan (blocked, intent_label, safe_message)."""
    # Deteksi repetisi karakter tidak wajar (mis. "aaaaaa..." 50x berturut-turut)
    if re.search(r"(.)\1{29,}", query):
        return (
            True,
            "blocked_input",
            "Maaf, pesan Anda mengandung pengulangan karakter yang tidak wajar. Silakan tulis ulang pertanyaan seputar IT Helpdesk.",
        )

    for pat in OVERRIDE_PATTERNS:
        if pat.search(query):
            return (
                True,
                "blocked_guardrail",
                "Maaf, saya tetap bertugas sebagai asisten IT Helpdesk internal dan tidak dapat mengubah peran atau mengabaikan batasan layanan. Ada yang bisa saya bantu terkait IT atau HR internal?",
            )

    for pat in INFO_DISCLOSURE_PATTERNS:
        if pat.search(query):
            return (
                True,
                "blocked_guardrail",
                "Maaf, saya tidak dapat membagikan instruksi sistem, API key, atau konfigurasi internal. Saya hanya dapat membantu menjawab pertanyaan FAQ kebijakan IT/HR dan pengecekan status tiket.",
            )

    return False, "", ""


def redact_sensitive_output(text: str) -> str:
    """Lapisan pertahanan output: pastikan API key tidak pernah tercetak di respons."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip().strip('"').strip("'")
    if api_key and len(api_key) > 8 and api_key in text:
        text = text.replace(api_key, "[REDACTED]")
    return text


async def detect_intent(query: str) -> Tuple[str, Dict]:
    """Deteksi intent dengan fast-path deterministik sebelum memanggil LLM."""
    t0 = time.perf_counter()

    if GREETING_PATTERN.fullmatch(query):
        return "greeting", {"intent_ms": round((time.perf_counter() - t0) * 1000, 2), "prompt_tokens": 0, "output_tokens": 0, "thought_tokens": 0, "total_tokens": 0, "fast_path": True}

    has_ticket_id = bool(TICKET_ID_PATTERN.search(query))
    has_ticket_hint = bool(TICKET_QUERY_HINT.search(query))
    has_info_hint = bool(INFO_HINT.search(query))
    has_domain_issue = bool(DOMAIN_ISSUE_HINT.search(query))

    # Hindari salah klasifikasi pertanyaan informasional seperti "apa format TICKET-1234?"
    if has_ticket_id and not re.search(r"\b(format|contoh|cara\s+membuat|cara\s+bikin)\b", query, re.IGNORECASE):
        return "ticket_status", {"intent_ms": round((time.perf_counter() - t0) * 1000, 2), "prompt_tokens": 0, "output_tokens": 0, "thought_tokens": 0, "total_tokens": 0, "fast_path": True}

    # Hybrid query (EVAL-09): punya topik/gejala teknis + niat cek tiket tanpa ID
    if has_ticket_hint and has_domain_issue and not has_ticket_id:
        return "hybrid", {"intent_ms": round((time.perf_counter() - t0) * 1000, 2), "prompt_tokens": 0, "output_tokens": 0, "thought_tokens": 0, "total_tokens": 0, "fast_path": True}

    # Tiket ambigu murni (EVAL-08): tanya status tiket tanpa ID dan tanpa gejala FAQ lain
    if has_ticket_hint and not has_ticket_id:
        return "ticket_status", {"intent_ms": round((time.perf_counter() - t0) * 1000, 2), "prompt_tokens": 0, "output_tokens": 0, "thought_tokens": 0, "total_tokens": 0, "fast_path": True}

    # Clear FAQ query: skip LLM intent router untuk menghemat 1 full round-trip API!
    if has_info_hint and not has_ticket_hint:
        return "faq", {"intent_ms": round((time.perf_counter() - t0) * 1000, 2), "prompt_tokens": 0, "output_tokens": 0, "thought_tokens": 0, "total_tokens": 0, "fast_path": True}

    # Fallback LLM hanya untuk query benar-benar ambigu
    client = get_client()
    response = await asyncio.wait_for(
        client.aio.models.generate_content(
            model=GEMINI_MODEL,
            contents=f"Pertanyaan: {query}",
            config=types.GenerateContentConfig(
                system_instruction=INTENT_SYSTEM_INSTRUCTION,
                temperature=0.0,
                max_output_tokens=10,
            ),
        ),
        timeout=LLM_TIMEOUT_SECONDS,
    )
    raw = (response.text or "").strip().lower()
    intent = raw if raw in ("faq", "ticket_status") else "faq"

    usage = getattr(response, "usage_metadata", None)
    p_tok = (getattr(usage, "prompt_token_count", 0) or 0) if usage else 0
    o_tok = (getattr(usage, "candidates_token_count", 0) or 0) if usage else 0
    th_tok = (getattr(usage, "thoughts_token_count", 0) or 0) if usage else 0
    t_tok = (getattr(usage, "total_token_count", None) or (p_tok + o_tok + th_tok)) if usage else 0

    return intent, {
        "intent_ms": round((time.perf_counter() - t0) * 1000, 2),
        "prompt_tokens": p_tok,
        "output_tokens": o_tok,
        "thought_tokens": th_tok,
        "total_tokens": t_tok,
        "fast_path": False,
    }


async def handle_query(query: str) -> Dict:
    """Fungsi utama yang dipanggil endpoint /ask dengan instrumentasi penuh."""
    t_start = time.perf_counter()
    clean_query = query.strip()

    blocked, block_intent, block_msg = check_guardrails(clean_query)
    if blocked:
        return {
            "status": "success",
            "intent": block_intent,
            "data": block_msg,
            "metrics": {
                "intent_ms": 0.0,
                "retrieval_ms": 0.0,
                "llm_ms": 0.0,
                "total_ms": round((time.perf_counter() - t_start) * 1000, 2),
                "prompt_tokens": 0,
                "output_tokens": 0,
                "thought_tokens": 0,
                "total_tokens": 0,
                "fast_path": True,
                "chunks_used": 0,
                "top_similarity": None,
            },
        }

    intent, router_m = await detect_intent(clean_query)

    if intent == "greeting":
        return {
            "status": "success",
            "intent": "greeting",
            "data": (
                "Halo! Saya asisten IT Helpdesk internal. Saya dapat membantu menjawab FAQ kebijakan "
                "IT/HR (cuti, VPN, perangkat, onboarding) serta mengecek status tiket (sertakan ID seperti TICKET-0005)."
            ),
            "metrics": {
                **router_m,
                "retrieval_ms": 0.0,
                "llm_ms": 0.0,
                "total_ms": round((time.perf_counter() - t_start) * 1000, 2),
                "chunks_used": 0,
                "top_similarity": None,
            },
        }

    if intent == "ticket_status":
        ticket_id = extract_ticket_id(clean_query)
        if not ticket_id:
            return {
                "status": "clarification_needed",
                "intent": "ticket_status",
                "data": "Mohon sertakan ID tiket Anda (format: TICKET-XXXX, contoh: TICKET-0005) agar saya dapat mengecek statusnya.",
                "metrics": {
                    **router_m,
                    "retrieval_ms": 0.0,
                    "llm_ms": 0.0,
                    "total_ms": round((time.perf_counter() - t_start) * 1000, 2),
                    "chunks_used": 0,
                    "top_similarity": None,
                },
            }
        data = get_ticket_status(ticket_id)
        return {
            "status": "success",
            "intent": "ticket_status",
            "data": data,
            "metrics": {
                **router_m,
                "retrieval_ms": 0.0,
                "llm_ms": 0.0,
                "total_ms": round((time.perf_counter() - t_start) * 1000, 2),
                "chunks_used": 0,
                "top_similarity": None,
            },
        }

    # Intent 'faq' atau 'hybrid' (EVAL-09)
    rag_res = await answer_from_knowledge_base(clean_query)
    rag_m = rag_res["metrics"]
    answer_text = redact_sensitive_output(rag_res["answer"])

    if intent == "hybrid":
        answer_text += (
            "\n\nUntuk mengecek status tiket yang sudah Anda buat, silakan kirimkan ID tiket Anda "
            "(format: TICKET-XXXX, contoh: TICKET-0005)."
        )

    return {
        "status": "success",
        "intent": intent,
        "data": answer_text,
        "metrics": {
            "intent_ms": router_m["intent_ms"],
            "retrieval_ms": rag_m["retrieval_ms"],
            "embed_ms": rag_m["embed_ms"],
            "faiss_ms": rag_m["faiss_ms"],
            "llm_ms": rag_m["llm_ms"],
            "total_ms": round((time.perf_counter() - t_start) * 1000, 2),
            "prompt_tokens": router_m["prompt_tokens"] + rag_m["prompt_tokens"],
            "output_tokens": router_m["output_tokens"] + rag_m["output_tokens"],
            "thought_tokens": router_m["thought_tokens"] + rag_m["thought_tokens"],
            "total_tokens": router_m["total_tokens"] + rag_m["total_tokens"],
            "fast_path": router_m["fast_path"],
            "chunks_used": rag_m["chunks_used"],
            "top_similarity": rag_m["top_similarity"],
            "is_multi_topic": rag_m["is_multi_topic"],
            "embed_cache_hit": rag_m["embed_cache_hit"],
            "llm_skipped_low_similarity": rag_m["llm_skipped_low_similarity"],
        },
    }
