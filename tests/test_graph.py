from __future__ import annotations

import unittest

from app.graph import _route_confidence_gate
from app.nodes.diagnose import escalate_node, finalize_report_node
from app.schemas import DiagnosisLLMOutput, FailureCategory, ParsedLog, RetrievedDoc


def _sample_state(needs_review: bool, yaml_patch: str | None = None) -> dict:
    return {
        "parsed_log": ParsedLog(
            failing_stage="Deploy to staging",
            error_summary="yaml: line 42: did not find expected key",
            line_count_raw=10,
            line_count_extracted=4,
        ),
        "failure_category": FailureCategory.CONFIG_YAML,
        "retrieved_docs": [
            RetrievedDoc(
                doc_id="data/runbooks/k8s_yaml_indent_error.md#chunk-0",
                doc_type="runbook",
                category="config/YAML",
                title="Helm / Kubernetes YAML Parse Error",
                source_path="data/runbooks/k8s_yaml_indent_error.md",
                content="Check nindent indentation.",
                similarity=0.72,
            )
        ],
        "diagnosis": DiagnosisLLMOutput(
            root_cause="Mismatched YAML indentation in deployment template.",
            confidence=0.88 if not needs_review else 0.42,
            suggested_fix=["Run helm template --debug", "Fix nindent 10"],
            evidence=["data/runbooks/k8s_yaml_indent_error.md#chunk-0"],
            clarifying_questions=[] if not needs_review else ["Share templates/deployment.yaml?"],
            yaml_patch=yaml_patch,
        ),
        "needs_human_review": needs_review,
    }


class TestGraphGateAndReports(unittest.TestCase):
    def test_route_confidence_gate(self) -> None:
        self.assertEqual(_route_confidence_gate({"needs_human_review": False}), "finalize")
        self.assertEqual(_route_confidence_gate({"needs_human_review": True}), "escalate")
        self.assertEqual(_route_confidence_gate({}), "escalate")

    def test_finalize_report_preserves_yaml_patch(self) -> None:
        state = _sample_state(needs_review=False, yaml_patch="resources:\n  limits:\n    memory: 512Mi")
        out = finalize_report_node(state)
        report = out["report"]
        self.assertFalse(report.needs_human_review)
        self.assertEqual(report.clarifying_questions, [])
        self.assertIn("memory: 512Mi", report.yaml_patch or "")

    def test_escalate_node_sets_review_and_questions(self) -> None:
        state = _sample_state(needs_review=True)
        out = escalate_node(state)
        report = out["report"]
        self.assertTrue(report.needs_human_review)
        self.assertEqual(report.clarifying_questions, ["Share templates/deployment.yaml?"])


if __name__ == "__main__":
    unittest.main()
