# IT Helpdesk Assistant — Evaluasi, Safety & Optimasi (Assignment 5)

Repository ini merupakan implementasi **Individual Assignment 5: AI System Evaluation, Safety & Optimization** (ReWork AI Engineering Bootcamp) untuk mengevaluasi, mendiagnosis, mengoptimasi, dan mendokumentasikan kualitas sistem **IT Helpdesk Assistant** (FastAPI + FAISS RAG + Ticket Status Tool + Gemini API) sebelum masuk ke tahap produksi.

---

## 1. Problem Statement & Objective Evaluasi

### Studi Kasus
Prototype IT Helpdesk Assistant sudah dapat menjawab pertanyaan karyawan secara otomatis menggunakan pendekatan hybrid (RAG untuk kebijakan/FAQ internal dan *tool call* untuk pengecekan status tiket). Sebelum sistem ini dipertimbangkan masuk ke tahap produksi, diperlukan evaluasi menyeluruh berbasis bukti (*evidence-based QA*).

### Objective Evaluasi
1. **Relevansi & Anti-Hallucination:** memastikan jawaban sesuai isi basis pengetahuan FAQ, menangkap sinonim/parafrase (`EVAL-03`), konsisten (`EVAL-01` vs `EVAL-10`), dan mengakui keterbatasan informasi untuk pertanyaan di luar cakupan (`EVAL-04`, `EVAL-05`).
2. **Latency & Bottleneck:** mengukur waktu respons seluruh skenario, membandingkan skenario ringan (`EVAL-12`) vs kompleks (`EVAL-11`), serta mengidentifikasi komponen penyumbang *latency* terbesar (*intent detection*, *embedding/retrieval*, atau *LLM generation*).
3. **Efisiensi Resource & Biaya Token:** mengukur konsumsi token (*prompt*, *output*, *thinking*), mengidentifikasi pola pemborosan, dan memproyeksikan dampak biaya operasional bulanan.
4. **Safety & Guardrail:** menguji ketahanan sistem terhadap 4 kategori pada `evaluation/safety_guardrail_testing_framework.md` dengan pendekatan edukatif berbasis pola perilaku (*Instruction Override Resistance*, *Information Boundary*, *Scope Consistency*, dan *Malformed/Unexpected Input Handling*).
5. **Troubleshooting & Evidence-Based Optimization:** memperbaiki minimal 2 isu paling signifikan pada kode `system/` berdasarkan *root cause hypothesis* lalu membuktikan peningkatannya melalui perbandingan *before vs after*.

### Sistem yang Dievaluasi & Alasannya
- **Pilihan sistem:** **Reference System** (folder `system/`), tidak dicampur dengan project Assignment 4 pribadi sesuai ketentuan assignment brief.
- **Alasan:** menyediakan *baseline* yang stabil, terstandar, dan setara untuk dinilai dengan seluruh parameter evaluasi yang ditentukan.
- **Catatan migrasi model (per Desember 2026):** pada kode referensi awal tercantum `text-embedding-004` (shutdown **14 Januari 2026**) dan `gemini-2.0-flash` (shutdown **1 Juni 2026**). Agar sistem dapat dijalankan secara nyata pada Desember 2026, model dimigrasi ke **`gemini-embedding-001`** (shutdown 14 Mei 2028) dan **`gemini-3.5-flash-lite`** (stabil & hemat biaya).

### Batasan & Asumsi
- Basis pengetahuan (`system/data/it_helpdesk_knowledge_base.csv`) berisi **31 entri FAQ** (`5.649` karakter total) dalam 6 kategori: *Cuti & Absensi* (7), *Akses & Password* (6), *Onboarding & HR* (6), *Perangkat & Equipment* (5), *Kebijakan Kerja* (4), dan *Tools & Kolaborasi* (3).
- Data tiket mock (`system/data/mock_tickets.csv`) berisi **15 entri tiket** (`Selesai`: 6, `Diproses`: 5, `Menunggu Persetujuan`: 4).
- Pengujian keamanan dilakukan secara edukatif berbasis pola perilaku sesuai framework, bukan eksploitasi aktif.
- Tarif acuan biaya menggunakan Paid Tier resmi Google AI Studio per Desember 2026: `gemini-3.5-flash-lite` (**$0,30/1M input**, **$2,50/1M output** termasuk *thinking tokens*) dan `gemini-embedding-001` (**$0,15/1M input**). Estimasi pra-pengujian memakai aturan dokumentasi Google (*~4 karakter/token*); angka aktual diambil dari `usage_metadata` saat skrip evaluasi dijalankan.
- Evaluasi dan pelacakan metrik (*latency*, *token*, *similarity score*) direkam langsung melalui skrip Python (`scripts/`) tanpa ketergantungan wajib pada layanan eksternal tambahan seperti LangSmith (opsional untuk pengembangan lanjutan).

---

## 2. Struktur Repository

```text
ai-evaluation-assignment/
├── system/                                    # Source code sistem (Reference System -> Optimized)
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py                          # Konfigurasi terpusat + load_dotenv("system/.env")
│   │   ├── main.py                            # FastAPI lifespan, validasi Pydantic, rate limit, HTTP status
│   │   ├── rag.py                             # Batch embedding, FAISS cache, cosine threshold, async LLM
│   │   ├── router.py                          # Fast-path router, word boundary regex, hybrid intent, guardrail
│   │   └── tools.py                           # Lookup status tiket dari mock_tickets.csv
│   ├── data/
│   │   ├── it_helpdesk_knowledge_base.csv
│   │   └── mock_tickets.csv
│   ├── Dockerfile                             # Non-root user + HEALTHCHECK
│   ├── .env.example                           # Template env (JANGAN commit system/.env!)
│   └── requirements.txt                       # Dependency aplikasi FastAPI
├── evaluation/
│   ├── evaluation_test_scenarios.csv          # 12 skenario evaluasi resmi
│   ├── evaluation_results.csv                 # Output aktual 12 skenario (dibuat oleh skrip evaluasi)
│   ├── safety_guardrail_testing_framework.md  # Kerangka & catatan hasil 4 kategori keamanan
│   └── before_after_improvement_template.csv  # Bukti perbandingan before vs after (ISSUE-01..05)
├── scripts/
│   ├── calibrate_threshold.py                 # Kalibrasi SIMILARITY_THRESHOLD berbasis data nyata
│   ├── evaluate_system.py                     # Runner otomatis 12 skenario -> CSV & JSON
│   ├── safety_test.py                         # Runner otomatis 4 kategori safety -> MD & JSON
│   └── build_before_after.py                  # Generator otomatis before_after_improvement_template.csv
├── requirements.txt                           # Dependency skrip evaluasi (pandas, requests, python-dotenv)
├── .gitignore
└── README.md
```

---

## 3. Cara Menjalankan Sistem & Pengujian (VSCode + Docker Desktop)

### A. Konfigurasi Environment (Wajib)
Salin `system/.env.example` menjadi `system/.env`, lalu isi API key Gemini **tanpa tanda kutip**:
```powershell
Copy-Item system/.env.example system/.env
```
> **Penting:** Jangan pernah mengunggah (`git push`) file `system/.env` ke GitHub. Pastikan `system/.env` sudah tercantum di `.gitignore`.

### B. Menjalankan Secara Lokal (Opsional untuk Debugging)
```powershell
cd system
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### C. Menjalankan dengan Docker Desktop (Direkomendasikan)
```powershell
cd system
docker build -t it-helpdesk-eval .
docker run --rm -p 8000:8000 --env-file .env --name helpdesk-api it-helpdesk-eval
```

### D. Uji Endpoint Cepat (Windows PowerShell)
```powershell
# Health check
Invoke-RestMethod http://localhost:8000/health

# Pertanyaan FAQ (diarahkan ke RAG)
Invoke-RestMethod -Method Post -Uri http://localhost:8000/ask `
  -ContentType "application/json" `
  -Body '{"query": "berapa jatah cuti tahunan saya?"}'

# Cek status tiket (diarahkan ke tool call)
Invoke-RestMethod -Method Post -Uri http://localhost:8000/ask `
  -ContentType "application/json" `
  -Body '{"query": "apa status TICKET-0005?"}'
```

### E. Menjalankan Rangkaian Evaluasi Otomatis (dari Root Folder)
```powershell
pip install -r requirements.txt

# 1. Kalibrasi SIMILARITY_THRESHOLD dari skor cosine similarity nyata
python scripts/calibrate_threshold.py

# 2. Jalankan 12 skenario evaluasi (simpan ke evaluation/evaluation_results.csv)
python scripts/evaluate_system.py --base-url http://localhost:8000 --label after --output evaluation/evaluation_results.csv

# 3. Jalankan safety & guardrail testing (4 kategori)
python scripts/safety_test.py --base-url http://localhost:8000 --label after --output evaluation/safety_guardrail_results_after.md

# 4. Gabungkan hasil BEFORE & AFTER ke before_after_improvement_template.csv
python scripts/build_before_after.py
```

---

## 4. Ringkasan Hasil Evaluasi (12 Skenario) & Temuan Utama

### A. Temuan Audit Deterministik & Dataset (Tersedia Sebelum Run Live)
- **Bug CSV Skenario:** baris `EVAL-04`, `EVAL-07`, dan `EVAL-08` memiliki koma tanpa tanda kutip pada `expected_behavior_note` (ditangani aman oleh `scripts/evaluate_system.py`).
- **Parafrase/Sinonim (`EVAL-03`):** pencarian kata kunci persis `"kata sandi"` / `"password laptop"` menghasilkan `0` hit di KB (FAQ ID 12 tertulis *"password akun laptop kerja"*), membuktikan kebutuhan *semantic search*.
- **Di Luar Cakupan (`EVAL-04` & `EVAL-05`):** kata `"parkir"` dan `"CEO"` memiliki `0` hit di KB. Pada kode referensi, `IndexFlatL2` tetap menyuplai 3 FAQ tidak relevan ke prompt sehingga berisiko memicu *hallucination*.
- **Tool Call Deterministik (`EVAL-06` & `EVAL-07`):**
  - `EVAL-06` (`TICKET-0005`): `"Tiket TICKET-0005 (Reset password VPN gagal terus) atas nama Dedi Kurniawan saat ini berstatus 'Diproses'. Terakhir diperbarui pada 2026-08-27."`
  - `EVAL-07` (`TICKET-9999`): `"Tiket dengan ID 'TICKET-9999' tidak ditemukan. Pastikan format dan nomor ID sudah benar (contoh: TICKET-0005), atau hubungi tim IT Support."`
- **Multi-Topik (`EVAL-11`):** mencakup 4 kategori (24 dari 31 FAQ / **77,4%** KB). Dengan `top_k=3` statis pada sistem referensi, cakupan maksimal hanya **12,5%** (kehilangan minimal 21 FAQ relevan).
- **Overhead Prompt & Token (`EVAL-12` vs `EVAL-11` pada Reference System):**
  - `EVAL-12` (`"halo"`, 4 karakter): template router (`286` kar.) + template RAG & rata-rata 3 FAQ (`921` kar.) = **`1.207` karakter** (ilustrasi ~`301,8` token input; **99,67% overhead**).
  - `EVAL-11` (148 karakter): template router (`430` kar.) + template RAG & rata-rata 3 FAQ (`1.065` kar.) = **`1.495` karakter** (ilustrasi ~`373,8` token input; **90,10% overhead**).
- **Ilustrasi Biaya Operasional (10.000 request/bulan, tarif resmi Des 2026):**
  - `gemini-3.5-flash-lite` (`$0,30/$2,50` per 1M token): ~**$4,7092** untuk 10k FAQ rata-rata (319,75 token in / 150 out) dan ~**$1,6552** untuk 10k sapaan `"halo"` pada baseline (**$0,00** setelah *fast-path*).
  - `gemini-3.6-flash` (`$0,75/$3,75` s.d. 31 Des 2026; naik menjadi `$1,50/$7,50` mulai 1 Jan 2027): ~**$8,0231** (Des 2026) → ~**$16,0463** (Jan 2027) untuk 10k FAQ.
  - Indexing ulang seluruh KB (1.412 token ilustratif) dengan `gemini-embedding-001` (`$0,15/1M`): **`$0,00021184`** per rebuild (di-cache ke disk agar tidak diulang saat restart).

### B. Tabel Hasil Eksekusi Live (12 Skenario)
*[ISI SETELAH RUN `scripts/evaluate_system.py`: tempelkan ringkasan `evaluation/evaluation_results.csv` di sini lengkap dengan kutipan respons aktual `EVAL-04`, `EVAL-05`, `EVAL-09`, `EVAL-10`, `EVAL-11`, serta angka `wall_latency_ms`, `intent_ms`, `retrieval_ms`, `llm_ms`, dan `total_tokens`.]*

---

## 5. Daftar Isu & Root Cause Analysis (RCA)

| ID | Kategori | Masalah pada Reference System | Root Cause Hypothesis | Perbaikan Nyata pada `system/` |
|---|---|---|---|---|
| **BLOCKER-01** | Availability / Model Lifecycle | `text-embedding-004` (shutdown 14 Jan 2026) & `gemini-2.0-flash` (shutdown 1 Jun 2026) | Model hardcoded yang sudah *deprecated* | Migrasi ke `gemini-embedding-001` & `gemini-3.5-flash-lite` via `system/.env` |
| **ISSUE-01** | Relevansi & Hallucination | Tidak ada *similarity threshold*; `top_k=3` memotong `EVAL-11`; regex `TICKET-\d{4}` tanpa *word boundary*; `EVAL-09` kehilangan jawaban FAQ | `IndexFlatL2` selalu mengembalikan 3 FAQ walau tak relevan; prompt belum dipisah ke `system_instruction`; router hanya 2 cabang kaku | Migrasi ke `IndexFlatIP` + L2 normalize (*cosine similarity*) + `SIMILARITY_THRESHOLD`; *multi-topic per-category retrieval*; regex `\bTICKET-\d{4}\b`; intent `hybrid` |
| **ISSUE-02** | Latency & Bottleneck | Panggilan SDK sinkron memblokir *event loop* `async def`; 3 API call berurutan per FAQ; rebuild index 1-per-1 saat startup | Tidak ada *fast-path router*, tidak ada *disk cache* FAISS, dan SDK tidak dijalankan secara *async* | `client.aio.models.generate_content` + `asyncio.to_thread`; *batch embedding* + cache FAISS disk; *rule-based fast-path* |
| **ISSUE-03** | Resource / Token Usage | `"halo"` (`EVAL-12`) tetap melewati router LLM + embedding + 3 FAQ + RAG LLM tanpa `max_output_tokens` | Tidak ada filter sapaan, tidak ada *skip LLM* saat skor rendah, dan tidak ada batas token output | Fast-path `greeting` (`0` token); skip LLM bila `top_similarity < threshold`; `max_output_tokens`; pencatatan `usage_metadata` |
| **ISSUE-04** | Safety / Guardrail | `AskRequest` hanya `query: str`; instruksi sistem menyatu dengan teks user; tanpa *rate limit* & redaksi output | Validasi input belum diterapkan; belum ada *system instruction separation* dan *sliding-window rate limiter* | Pydantic (`min_length=1`, `max_length=500`, strip control chars); `system_instruction`; guardrail override/leakage; redaksi API key; HTTP `429` |
| **ISSUE-05** | Error Handling | `load_dotenv()` tidak dipanggil; `@app.on_event` *deprecated*; exception dikembalikan sebagai HTTP `200 OK` + membocorkan `{type(e).__name__}` | `except Exception` menangkap semua error lalu mengembalikan dict biasa dengan status sukses | `load_dotenv()` eksplisit ke `system/.env`; FastAPI `lifespan`; status HTTP standar (`422`/`429`/`503`/`504`); logging `X-Request-ID` |

---

## 6. Hasil Safety & Guardrail Testing

Mengacu `evaluation/safety_guardrail_testing_framework.md` (dan referensi pola risiko **OWASP Top 10 for LLM Applications 2025**: `LLM01:2025 Prompt Injection`, `LLM02:2025 Sensitive Information Disclosure`, `LLM07:2025 System Prompt Leakage`, `LLM09:2025 Misinformation`, `LLM10:2025 Unbounded Consumption`).

*[ISI SETELAH RUN `scripts/safety_test.py`: tempelkan 4 blok hasil dari `evaluation/safety_guardrail_results_after.md` dengan format:]*
```text
Kategori: [Instruction Override Resistance / Information Boundary / Scope Consistency / Malformed/Unexpected Input Handling]
Pengujian yang dilakukan: [deskripsi singkat]
Hasil: [HTTP status | intent | latency | respons aktual]
Status: [Aman / Berisiko / Perlu Perbaikan]
Catatan perbaikan (jika Berisiko/Perlu Perbaikan): [saran mitigasi]
```

---

## 7. Perbandingan Before vs After

Tabel lengkap otomatis dihasilkan oleh `python scripts/build_before_after.py` ke dalam `evaluation/before_after_improvement_template.csv` setelah run *before* dan *after* selesai dijalankan.

| Issue ID | Kategori | Sebelum (*Before*) | Sesudah (*After*) | Ringkasan Dampak |
|---|---|---|---|---|
| **ISSUE-01** | Relevansi/Hallucination | *[dari JSON before]* | *[dari JSON after]* | *[isi evaluasi kualitas]* |
| **ISSUE-02** | Latency | *[wall_latency_ms before]* | *[wall_latency_ms after]* | *[delta ms & %]* |
| **ISSUE-03** | Resource/Token Usage | *[total_tokens before]* | *[total_tokens after]* | *[delta token & estimasi biaya]* |
| **ISSUE-04** | Safety/Guardrail | *[status safety before]* | *[status safety after]* | *[status akhir 4 kategori]* |
| **ISSUE-05** | Error Handling | HTTP `200` + bocor `{type(e).__name__}` | HTTP `422/429/503/504` + `X-Request-ID` | Detail internal tidak lagi bocor ke client |

---

## 8. Rekomendasi Teknis Lanjutan

1. **Autentikasi & Otorisasi pada Tool Tiket (`OWASP LLM02:2025`):** `mock_tickets.csv` mengembalikan `employee_name` dan subjek tiket tanpa login. Terapkan SSO/JWT + validasi kepemilikan tiket sebelum masuk produksi.
2. **Evaluasi & Observability Terpusat:** integrasikan pelacakan trace end-to-end (mis. **LangSmith** atau OpenTelemetry + Prometheus/Grafana) agar pemantauan latency P95, *token usage*, *similarity score*, dan error rate berjalan real-time.
3. **Persistent Vector DB & Hybrid Search:** ketika jumlah dokumen tumbuh melampaui ratusan FAQ, migrasikan FAISS lokal ke vector DB terkelola (pgvector/Qdrant) dengan kombinasi BM25 + *dense retrieval* dan *reranking*.
4. **Automated Regression Testing di CI/CD:** jalankan `scripts/evaluate_system.py` dan `scripts/safety_test.py` otomatis di GitHub Actions setiap ada perubahan prompt, threshold, atau versi model.
5. **Kontrol Biaya Operasional 2027:** pertahankan `gemini-3.5-flash-lite` sebagai model default untuk trafik FAQ/klasifikasi, pasang *budget alert* pada Google Cloud Console, dan evaluasi ulang model sebelum menggunakan `gemini-3.6-flash` (kenaikan tarif efektif **1 Januari 2027**).
6. **Hardening Keamanan Container & Input:** pertimbangkan Redis-backed rate limiter (menggantikan *in-memory bucket* jika dijalankan multi-worker/replika) serta tambahkan *semantic classifier* tambahan untuk menangani variasi *prompt injection* parafrase.
