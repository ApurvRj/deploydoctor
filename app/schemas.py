from __future__ import annotations

from enum import Enum
from typing import Any, TypedDict

from pydantic import BaseModel, Field


class FailureCategory(str, Enum):
    """Supported CI/CD failure categories."""

    BUILD = "build"
    TEST = "test"
    CONFIG_YAML = "config/YAML"
    AUTH_RBAC = "auth/RBAC"
    INFRA = "infra"
    DEPLOYMENT_VERIFICATION = "deployment/verification"
    UNKNOWN = "unknown"


class ParsedLog(BaseModel):
    """Cleaned and condensed representation of a failed pipeline log."""

    failing_stage: str | None = Field(
        default=None,
        description="Detected stage/step name where the failure occurred.",
    )
    error_summary: str = Field(
        description="Condensed error blocks, exit codes, and stack traces."
    )
    line_count_raw: int = Field(description="Total lines in the original raw log.")
    line_count_extracted: int = Field(
        description="Number of lines retained after noise stripping."
    )
    redacted_secrets_count: int = Field(
        default=0,
        description="Count of potential secrets/tokens masked during parsing.",
    )


class RetrievedDoc(BaseModel):
    """A runbook chunk or past incident returned from Supabase pgvector."""

    doc_id: str
    doc_type: str
    category: str
    title: str
    source_path: str
    content: str
    similarity: float
    metadata: dict[str, Any] = Field(default_factory=dict)


class ClassificationResult(BaseModel):
    """Structured output for the Classifier node."""

    failure_category: FailureCategory
    reasoning: str = Field(
        description="Brief explanation linking error signals to the category."
    )


class DiagnosisLLMOutput(BaseModel):
    """Structured output returned by the Diagnosis LLM."""

    root_cause: str = Field(description="Concise technical root cause.")
    confidence: float = Field(ge=0.0, le=1.0)
    suggested_fix: list[str] = Field(
        min_length=1,
        description="Ordered, actionable remediation steps.",
    )
    evidence: list[str] = Field(
        default_factory=list,
        description="IDs or titles of retrieved runbooks/incidents used.",
    )
    clarifying_questions: list[str] = Field(
        default_factory=list,
        description="Questions to ask if confidence is low.",
    )
    yaml_patch: str | None = Field(
        default=None,
        description="Optional YAML snippet or patch for config/YAML failures.",
    )


class RCAReport(BaseModel):
    """Final API / UI response returned by DeployDoctor."""

    failure_category: FailureCategory
    failing_stage: str | None = None
    root_cause: str
    confidence: float = Field(ge=0.0, le=1.0)
    needs_human_review: bool = False
    suggested_fix: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    clarifying_questions: list[str] = Field(default_factory=list)
    yaml_patch: str | None = None
    retrieved_docs: list[RetrievedDoc] = Field(default_factory=list)


class AgentState(TypedDict, total=False):
    """LangGraph shared state passed between nodes."""

    raw_log: str
    pipeline_source: str | None
    parsed_log: ParsedLog
    failure_category: FailureCategory
    classification_reasoning: str
    retrieved_docs: list[RetrievedDoc]
    diagnosis: DiagnosisLLMOutput
    needs_human_review: bool
    report: RCAReport
