from __future__ import annotations

import json
from pathlib import Path
import sys
import time

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.graph import run_rca


def main() -> None:
    cases_path = ROOT_DIR / "eval" / "cases.jsonl"
    cases = [
        json.loads(line)
        for line in cases_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    correct_category = 0
    correct_gate = 0
    gate_cases = 0
    keyword_hits = 0
    keyword_cases = 0
    latencies: list[float] = []

    for case in cases:
        log_text = (ROOT_DIR / case["log_path"]).read_text(encoding="utf-8")
        t0 = time.perf_counter()
        report = run_rca(log_text)
        elapsed = time.perf_counter() - t0
        latencies.append(elapsed)

        cat_ok = report.failure_category.value == case["expected_category"]
        if cat_ok:
            correct_category += 1

        gate_str = ""
        if "expected_review" in case:
            gate_cases += 1
            gate_ok = report.needs_human_review == case["expected_review"]
            if gate_ok:
                correct_gate += 1
            gate_str = f" gate_ok={gate_ok}"

        kw_str = ""
        expected_kws = case.get("expected_keywords") or []
        if expected_kws:
            keyword_cases += 1
            combined = (
                report.root_cause + " " + " ".join(report.suggested_fix)
            ).lower()
            kw_ok = any(kw.lower() in combined for kw in expected_kws)
            if kw_ok:
                keyword_hits += 1
            kw_str = f" kw_ok={kw_ok}"

        top_sim = max((d.similarity for d in report.retrieved_docs), default=0.0)
        print(
            f"[{case['id']}] expected={case['expected_category']} "
            f"got={report.failure_category.value} cat_ok={cat_ok} "
            f"conf={report.confidence:.2f} top_sim={top_sim:.2f} "
            f"review={report.needs_human_review}{gate_str}{kw_str} "
            f"time={elapsed:.2f}s"
        )

    avg_latency = sum(latencies) / len(latencies) if latencies else 0.0
    print(f"\nCategory accuracy: {correct_category}/{len(cases)}")
    if gate_cases:
        print(f"Confidence gate accuracy: {correct_gate}/{gate_cases}")
    if keyword_cases:
        print(f"Fix/root-cause keyword match: {keyword_hits}/{keyword_cases}")
    print(f"Avg diagnosis latency: {avg_latency:.2f}s")


if __name__ == "__main__":
    main()
