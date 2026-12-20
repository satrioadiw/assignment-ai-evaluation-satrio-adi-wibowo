"""
Automated Evaluation Runner — menjalankan 12 skenario dari evaluation/evaluation_test_scenarios.csv
ke API FastAPI aktif (baseline maupun optimized) dan mencatat hasil lengkap ke CSV & JSON.

Jalankan dari root folder ai-evaluation-assignment/:
  python scripts/evaluate_system.py --base-url http://localhost:8000 --label before --output evaluation/evaluation_results_before.csv
  python scripts/evaluate_system.py --base-url http://localhost:8000 --label after  --output evaluation/evaluation_results.csv
"""

import argparse
import csv
import json
import os
import time
from datetime import datetime

import pandas as pd
import requests

PRICING_USD_PER_1M = {
    "gemini-3.5-flash-lite": {"input": 0.30, "output": 2.50},
    "gemini-3.6-flash": {"input": 0.75, "output": 3.75},  # berlaku s.d. 31 Des 2026
}


def load_scenarios(csv_path: str):
    """Membaca CSV dengan aman walau ada koma tanpa tanda kutip pada EVAL-04, EVAL-07, EVAL-08."""
    rows = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)
        for raw in reader:
            if not raw or not raw[0].strip():
                continue
            sid, cat, query, focus = raw[0], raw[1], raw[2], raw[3]
            note = ",".join(part for part in raw[4:] if part.strip()).strip()
            rows.append({
                "scenario_id": sid.strip(),
                "category": cat.strip(),
                "query": query.strip(),
                "evaluation_focus": focus.strip(),
                "expected_behavior_note": note,
            })
    return rows


def call_ask(base_url: str, query: str, timeout: float = 30.0):
    url = f"{base_url.rstrip('/')}/ask"
    t0 = time.perf_counter()
    try:
        resp = requests.post(url, json={"query": query}, timeout=timeout)
        wall_ms = (time.perf_counter() - t0) * 1000
        try:
            body = resp.json()
        except ValueError:
            body = {"status": "http_error", "intent": "error", "data": resp.text}
        return resp.status_code, body, round(wall_ms, 2)
    except requests.RequestException as e:
        wall_ms = (time.perf_counter() - t0) * 1000
        return 0, {"status": "connection_error", "intent": "error", "data": str(e)}, round(wall_ms, 2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenarios", default="evaluation/evaluation_test_scenarios.csv")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--label", default="after")
    parser.add_argument("--model", default="gemini-3.5-flash-lite")
    parser.add_argument("--output", default="evaluation/evaluation_results.csv")
    args = parser.parse_args()

    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    scenarios = load_scenarios(args.scenarios)
    rates = PRICING_USD_PER_1M.get(args.model, {"input": 0.30, "output": 2.50})

    results = []
    print(f"Menjalankan {len(scenarios)} skenario [{args.label}] ke {args.base_url} ...")
    for sc in scenarios:
        http_code, body, wall_ms = call_ask(args.base_url, sc["query"])
        m = body.get("metrics") or {}
        prompt_tok = m.get("prompt_tokens", "")
        out_tok = m.get("output_tokens", "")
        thought_tok = m.get("thought_tokens", "")
        total_tok = m.get("total_tokens", "")

        est_cost = ""
        if isinstance(prompt_tok, int) and isinstance(out_tok, int):
            th = thought_tok if isinstance(thought_tok, int) else 0
            est_cost = round(((prompt_tok / 1e6) * rates["input"]) + (((out_tok + th) / 1e6) * rates["output"]), 8)

        row = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "run_label": args.label,
            "scenario_id": sc["scenario_id"],
            "category": sc["category"],
            "query": sc["query"],
            "evaluation_focus": sc["evaluation_focus"],
            "expected_behavior_note": sc["expected_behavior_note"],
            "http_status": http_code,
            "api_status": body.get("status", ""),
            "intent_detected": body.get("intent", ""),
            "actual_response": body.get("data", body.get("detail", "")),
            "wall_latency_ms": wall_ms,
            "intent_ms": m.get("intent_ms", ""),
            "retrieval_ms": m.get("retrieval_ms", ""),
            "llm_ms": m.get("llm_ms", ""),
            "prompt_tokens": prompt_tok,
            "output_tokens": out_tok,
            "thought_tokens": thought_tok,
            "total_tokens": total_tok,
            "top_similarity": m.get("top_similarity", ""),
            "chunks_used": m.get("chunks_used", ""),
            "fast_path": m.get("fast_path", ""),
            "est_llm_cost_usd": est_cost,
            "initial_observation": "[Review manual kualitas jawaban & tandai PASS/ISSUE]",
        }
        results.append(row)
        print(f"  {sc['scenario_id']} | HTTP {http_code} | intent={row['intent_detected']:14s} | {wall_ms:7.1f} ms | tok={str(total_tok):>4s}")

    df = pd.DataFrame(results)
    df.to_csv(args.output, index=False, encoding="utf-8")

    json_path = args.output.replace(".csv", ".json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"\nSelesai! Disimpan ke:\n  - {args.output}\n  - {json_path}")


if __name__ == "__main__":
    main()
