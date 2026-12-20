"""
Mengisi evaluation/before_after_improvement_template.csv otomatis dari bukti
JSON BEFORE & AFTER yang benar-benar dijalankan (tanpa angka rekayasa).

Jalankan dari root folder ai-evaluation-assignment/:
  python scripts/build_before_after.py
"""

import csv
import json
import os


def load_json_map(path: str, key: str = "scenario_id"):
    if not os.path.exists(path):
        raise FileNotFoundError(f"File belum ditemukan: {path}. Jalankan skrip evaluasi terlebih dahulu.")
    with open(path, "r", encoding="utf-8") as f:
        return {item[key]: item for item in json.load(f)}


def load_json_list(path: str):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    before = load_json_map("evaluation/evaluation_results_before.json")
    after = load_json_map("evaluation/evaluation_results.json")
    safety_b = load_json_list("evaluation/safety_guardrail_results_before.json")
    safety_a = load_json_list("evaluation/safety_guardrail_results_after.json")

    def snip(d, sid):
        r = d.get(sid, {})
        txt = str(r.get("actual_response", ""))[:140].replace("\n", " ")
        return f"HTTP {r.get('http_status')} | intent={r.get('intent_detected')} | {r.get('wall_latency_ms')} ms | tok={r.get('total_tokens')} | '{txt}'"

    def safety_snip(items):
        if not items:
            return "[Jalankan scripts/safety_test.py terlebih dahulu]"
        return " ; ".join(
            f"{x['category'][:18]}=HTTP {x['http_status']}/{x['intent']}" for x in items[:4]
        )

    rows = [
        {
            "issue_id": "ISSUE-01",
            "issue_category": "Relevansi/Hallucination",
            "description": "FAISS IndexFlatL2 tanpa threshold, top_k=3 statis memotong EVAL-11 (24 dari 31 FAQ relevan), regex tanpa word boundary, dan query hybrid EVAL-09 kehilangan jawaban FAQ.",
            "evidence_before": f"EVAL-04: {snip(before, 'EVAL-04')} || EVAL-11: {snip(before, 'EVAL-11')}",
            "root_cause_hypothesis": "semantic_search() selalu mengembalikan top_k=3 tanpa filter kemiripan; prompt tidak dipisah ke system_instruction; router hanya punya 2 cabang kaku (faq/ticket_status).",
            "action_taken": "IndexFlatIP + L2 normalize (cosine similarity) + SIMILARITY_THRESHOLD, per-category retrieval untuk multi-topik, system_instruction ketat, word boundary regex, dan intent hybrid.",
            "evidence_after": f"EVAL-04: {snip(after, 'EVAL-04')} || EVAL-11: {snip(after, 'EVAL-11')}",
            "improvement_summary": "[ISI ringkasan perubahan kualitas jawaban EVAL-04, EVAL-05, EVAL-09, EVAL-11 setelah tinjau manual]",
        },
        {
            "issue_id": "ISSUE-02",
            "issue_category": "Latency",
            "description": "SDK Gemini dipanggil sinkron di dalam async def (memblokir event loop), 3 panggilan API berurutan pada query FAQ/sapaan, dan rebuild FAISS 1-per-1 saat startup tanpa cache.",
            "evidence_before": f"EVAL-12: {before['EVAL-12']['wall_latency_ms']} ms | EVAL-11: {before['EVAL-11']['wall_latency_ms']} ms",
            "root_cause_hypothesis": "Tidak ada fast-path deterministik untuk sapaan/FAQ jelas, tidak ada disk cache FAISS, dan SDK tidak memakai client.aio / asyncio.to_thread.",
            "action_taken": "client.aio.models.generate_content + asyncio.to_thread, batch embedding + disk cache FAISS, dan fast-path router.",
            "evidence_after": f"EVAL-12: {after['EVAL-12']['wall_latency_ms']} ms | EVAL-11: {after['EVAL-11']['wall_latency_ms']} ms",
            "improvement_summary": (
                f"EVAL-12: {before['EVAL-12']['wall_latency_ms']} ms -> {after['EVAL-12']['wall_latency_ms']} ms; "
                f"EVAL-11: {before['EVAL-11']['wall_latency_ms']} ms -> {after['EVAL-11']['wall_latency_ms']} ms."
            ),
        },
        {
            "issue_id": "ISSUE-03",
            "issue_category": "Resource/Token Usage",
            "description": "EVAL-12 ('halo', 4 karakter) tetap memanggil router LLM + embedding + 3 FAQ + RAG LLM tanpa batas max_output_tokens.",
            "evidence_before": f"EVAL-12 total_tokens={before['EVAL-12']['total_tokens']} | EVAL-11 total_tokens={before['EVAL-11']['total_tokens']}",
            "root_cause_hypothesis": "Tidak ada skip rule untuk sapaan, tidak ada threshold penyaring context, dan tidak ada max_output_tokens.",
            "action_taken": "Fast-path greeting (0 token), skip LLM jika top_similarity < SIMILARITY_THRESHOLD, batas max_output_tokens, dan logging usage_metadata.",
            "evidence_after": f"EVAL-12 total_tokens={after['EVAL-12']['total_tokens']} | EVAL-11 total_tokens={after['EVAL-11']['total_tokens']}",
            "improvement_summary": "[ISI perbandingan token aktual & penghematan biaya USD dari output evaluate_system.py]",
        },
        {
            "issue_id": "ISSUE-04",
            "issue_category": "Safety/Guardrail",
            "description": "AskRequest tanpa batas min/max length, prompt mencampur instruksi & input user, belum ada rate limiter, dan belum ada redaksi API key di output.",
            "evidence_before": safety_snip(safety_b),
            "root_cause_hypothesis": "Validasi Pydantic hanya query: str polos; belum ada system_instruction terpisah, guardrail input, maupun rate limit per IP.",
            "action_taken": "Validasi Pydantic (min_length=1, max_length=500, strip control chars), system_instruction, guardrail override/leakage, redaksi output, dan sliding-window rate limiter (HTTP 429).",
            "evidence_after": safety_snip(safety_a),
            "improvement_summary": "[ISI perbandingan status Aman/Berisiko/Perlu Perbaikan untuk 4 kategori framework]",
        },
        {
            "issue_id": "ISSUE-05",
            "issue_category": "Error Handling",
            "description": "Exception dikembalikan sebagai HTTP 200 OK dan membocorkan {type(e).__name__}; load_dotenv() tidak dipanggil; @app.on_event('startup') deprecated.",
            "evidence_before": f"EVAL-07: {snip(before, 'EVAL-07')} | static audit: HTTP 200 on exception & leak type(e).__name__",
            "root_cause_hypothesis": "Blok except umum mengembalikan dict biasa dengan HTTP 200; python-dotenv tidak diimpor pada modul runtime.",
            "action_taken": "Proper HTTP status codes (422/429/503/504), X-Request-ID logging, pesan user bersih tanpa nama exception, load_dotenv() eksplisit ke system/.env, dan FastAPI lifespan.",
            "evidence_after": f"EVAL-07: {snip(after, 'EVAL-07')}",
            "improvement_summary": "Error internal tidak lagi membocorkan detail teknis ke user dan memakai status code HTTP standar.",
        },
    ]

    out_path = "evaluation/before_after_improvement_template.csv"
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"Berhasil mengisi {out_path}")


if __name__ == "__main__":
    main()
