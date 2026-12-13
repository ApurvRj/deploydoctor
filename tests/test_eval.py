from __future__ import annotations

import json
from pathlib import Path

from app.schemas import FailureCategory

ROOT_DIR = Path(__file__).resolve().parents[1]


def test_eval_cases_have_valid_logs_and_categories() -> None:
    cases_path = ROOT_DIR / "eval" / "cases.jsonl"
    lines = [ln for ln in cases_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) >= 20

    valid_categories = {c.value for c in FailureCategory}
    for line in lines:
        case = json.loads(line)
        log_file = ROOT_DIR / case["log_path"]
        assert log_file.exists(), f"Missing eval log: {log_file}"
        assert case["expected_category"] in valid_categories
