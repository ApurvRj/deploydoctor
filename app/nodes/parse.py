from __future__ import annotations

import re

from app.schemas import AgentState, ParsedLog

_ANSI_RE = re.compile(r"\x1B\[[0-?]*[ -/]*[@-~]")

# Ordered patterns for common CI/CD secrets before sending logs to an LLM.
_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._\-~+/]+=*", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{16,}\b"), "[REDACTED_API_KEY]"),
    (
        re.compile(
            r"((?:password|passwd|secret|token|api_key|apikey|client_secret)\s*[:=]\s*)"
            r"(['\"]?)[^\s'\"]+\2",
            re.IGNORECASE,
        ),
        r"\1[REDACTED]",
    ),
]

_TIMESTAMP_PREFIX_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?\s+"
)

_STAGE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^##\[group\](.+)$"),
    re.compile(r"^\[Pipeline\]\s+stage\s+\((.+?)\)", re.IGNORECASE),
    re.compile(r"^(?:Executing|Failed)\s+step\s+\[(.+?)\]", re.IGNORECASE),
    re.compile(r"^(?:Stage|Step|Job)\s*[:\-]\s*(.+)$", re.IGNORECASE),
]

_ERROR_LINE_RE = re.compile(
    r"(?:##\[error\]|"
    r"\b(?:ERROR|FATAL|CRITICAL|PANIC|FAIL(?:ED)?|Exception|Traceback)\b|"
    r"\bexit code\s+[1-9]\d*\b|"
    r"\b(?:OOMKilled|CrashLoopBackOff|ImagePullBackOff|ErrImagePull|PermissionDenied)\b|"
    r"\bYAML(?:Exception|Error)?\b|"
    r"did not find expected key|"
    r"Error:\s+)",
    re.IGNORECASE,
)

MAX_EXTRACTED_LINES = 140
MAX_SUMMARY_CHARS = 8000


def strip_ansi(text: str) -> str:
    """Remove ANSI terminal escape codes."""
    return _ANSI_RE.sub("", text)


def redact_secrets(text: str) -> tuple[str, int]:
    """Mask common tokens, API keys, and credential assignments."""
    redacted = text
    total_hits = 0
    for pattern, replacement in _SECRET_PATTERNS:
        redacted, count = pattern.subn(replacement, redacted)
        total_hits += count
    return redacted, total_hits


def _merge_windows(indices: list[int], total_lines: int, before: int, after: int) -> list[tuple[int, int]]:
    """Merge overlapping [start, end] line windows around matched error lines."""
    if not indices:
        return []
    windows: list[tuple[int, int]] = []
    for idx in indices:
        start = max(0, idx - before)
        end = min(total_lines - 1, idx + after)
        if windows and start <= windows[-1][1] + 1:
            prev_start, prev_end = windows[-1]
            windows[-1] = (prev_start, max(prev_end, end))
        else:
            windows.append((start, end))
    return windows


def parse_log_text(raw_log: str) -> ParsedLog:
    """Clean a raw CI/CD log and extract failing stage and error windows."""
    cleaned = strip_ansi(raw_log)
    redacted, secret_count = redact_secrets(cleaned)
    lines = redacted.splitlines()
    raw_count = len(lines)

    last_stage: str | None = None
    failing_stage: str | None = None
    error_indices: list[int] = []

    for idx, line in enumerate(lines):
        stripped = _TIMESTAMP_PREFIX_RE.sub("", line.strip())
        for stage_re in _STAGE_PATTERNS:
            match = stage_re.match(stripped)
            if match:
                last_stage = match.group(1).strip()
                break

        if _ERROR_LINE_RE.search(line):
            error_indices.append(idx)
            if last_stage:
                failing_stage = last_stage

    if error_indices:
        windows = _merge_windows(error_indices, raw_count, before=3, after=8)
        extracted_lines: list[str] = []
        for start, end in windows:
            if extracted_lines:
                extracted_lines.append("...")
            extracted_lines.extend(lines[start : end + 1])
    else:
        # Fallback: keep the tail of the log when no explicit error keyword matched.
        extracted_lines = lines[-60:]
        failing_stage = failing_stage or last_stage

    if len(extracted_lines) > MAX_EXTRACTED_LINES:
        extracted_lines = extracted_lines[-MAX_EXTRACTED_LINES:]

    summary = "\n".join(extracted_lines).strip()
    if len(summary) > MAX_SUMMARY_CHARS:
        summary = summary[-MAX_SUMMARY_CHARS:]

    return ParsedLog(
        failing_stage=failing_stage,
        error_summary=summary,
        line_count_raw=raw_count,
        line_count_extracted=len(extracted_lines),
        redacted_secrets_count=secret_count,
    )


def parse_node(state: AgentState) -> AgentState:
    """LangGraph node that cleans and condenses raw_log into parsed_log."""
    parsed = parse_log_text(state["raw_log"])
    return {"parsed_log": parsed}
