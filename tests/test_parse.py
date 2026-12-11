from __future__ import annotations

import unittest

from app.nodes.parse import parse_log_text, redact_secrets, strip_ansi


class TestLogParser(unittest.TestCase):
    def test_strip_ansi_removes_color_codes(self) -> None:
        raw = "\x1b[31mERROR:\x1b[0m deployment failed"
        self.assertEqual(strip_ansi(raw), "ERROR: deployment failed")

    def test_redact_secrets_masks_tokens_and_keys(self) -> None:
        raw = (
            "Authorization: Bearer abc.def.ghi\n"
            "GITHUB_TOKEN=ghp_1234567890abcdefghij123456\n"
            "AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE\n"
            "ANTHROPIC_API_KEY=sk-ant-api03-secretvalue12345678\n"
        )
        redacted, count = redact_secrets(raw)
        self.assertNotIn("abc.def.ghi", redacted)
        self.assertNotIn("ghp_1234567890", redacted)
        self.assertNotIn("AKIAIOSFODNN7EXAMPLE", redacted)
        self.assertNotIn("secretvalue12345678", redacted)
        self.assertGreaterEqual(count, 4)

    def test_parse_log_extracts_stage_and_error(self) -> None:
        raw = (
            "##[group]Checkout\n"
            "Fetching repo...\n"
            "##[group]Deploy to staging\n"
            "Run helm upgrade orders-api\n"
            "Error: UPGRADE FAILED: yaml: line 42: did not find expected key\n"
            "##[error]Process completed with exit code 1.\n"
        )
        parsed = parse_log_text(raw)
        self.assertEqual(parsed.failing_stage, "Deploy to staging")
        self.assertIn("did not find expected key", parsed.error_summary)
        self.assertEqual(parsed.line_count_raw, 6)

    def test_parse_log_handles_timestamp_prefixed_stage(self) -> None:
        raw = (
            "2026-12-10T09:14:04Z ##[group]Deploy to staging cluster\n"
            "2026-12-10T09:14:05Z Run helm upgrade orders-api\n"
            "2026-12-10T09:14:06Z ##[error]Process completed with exit code 1.\n"
        )
        parsed = parse_log_text(raw)
        self.assertEqual(parsed.failing_stage, "Deploy to staging cluster")

    def test_parse_log_handles_harness_and_jenkins_stages(self) -> None:
        harness_log = (
            "Executing step [Helm Deploy] on delegate harness-prod-del-02\n"
            "Error: template: nil pointer\n"
            "Failed step [Helm Deploy] with exit code 1\n"
        )
        self.assertEqual(parse_log_text(harness_log).failing_stage, "Helm Deploy")

        jenkins_log = (
            "[Pipeline] stage (Push Docker Image)\n"
            "denied: Your authorization token has expired.\n"
            "ERROR: script returned exit code 1\n"
        )
        self.assertEqual(parse_log_text(jenkins_log).failing_stage, "Push Docker Image")


if __name__ == "__main__":
    unittest.main()
