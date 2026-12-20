"""
Calibration helper — mencetak skor cosine similarity aktual untuk setiap skenario FAQ
agar nilai SIMILARITY_THRESHOLD di system/.env dipilih berbasis data nyata.

Jalankan dari root folder ai-evaluation-assignment/:
  python scripts/calibrate_threshold.py
"""

import csv
import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT_DIR, "system"))

from app.rag import _semantic_search_sync, build_index  # noqa: E402


def main():
    build_index()
    scenarios_path = os.path.join(ROOT_DIR, "evaluation", "evaluation_test_scenarios.csv")
    print(f"{'ID':8s} | {'Category':20s} | {'Top1':6s} | {'Top2':6s} | {'Top3':6s} | Top-1 FAQ")
    print("-" * 100)
    with open(scenarios_path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)
        for raw in reader:
            if not raw or not raw[0].strip():
                continue
            sid, cat, query = raw[0].strip(), raw[1].strip(), raw[2].strip()
            if cat in ("Tool Call Valid", "Tool Call Invalid", "Tool Call Ambigu"):
                continue
            res = _semantic_search_sync(query, top_k=3)
            items = res["all_results"]
            sims = [f"{r['similarity']:.4f}" for r in items[:3]]
            while len(sims) < 3:
                sims.append("  -   ")
            top_q = items[0]["question"][:42] if items else "-"
            print(f"{sid:8s} | {cat:20s} | {sims[0]:6s} | {sims[1]:6s} | {sims[2]:6s} | {top_q}")


if __name__ == "__main__":
    main()
