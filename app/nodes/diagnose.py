from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from app.config import get_settings
from app.llm import get_structured_llm
from app.prompts.rca import DIAGNOSE_SYSTEM_PROMPT
from app.schemas import AgentState, DiagnosisLLMOutput, FailureCategory, RCAReport


def _format_retrieved_context(state: AgentState) -> str:
    docs = state.get("retrieved_docs", [])
    if not docs:
        return "No matching runbooks or past incidents were retrieved."

    blocks: list[str] = []
    for doc in docs:
        blocks.append(
            f"[{doc.doc_id}] ({doc.doc_type} | category={doc.category} | "
            f"similarity={doc.similarity:.3f}) {doc.title}\n{doc.content}"
        )
    return "\n\n---\n\n".join(blocks)


def diagnose_node(state: AgentState) -> AgentState:
    """Generate structured RCA diagnosis and evaluate the confidence gate."""
    settings = get_settings()
    parsed = state["parsed_log"]
    category = state.get("failure_category", FailureCategory.UNKNOWN)
    docs = state.get("retrieved_docs", [])

    context_text = _format_retrieved_context(state)
    prompt = (
        f"Failure category: {category.value}\n"
        f"Failing stage: {parsed.failing_stage or 'unknown'}\n\n"
        f"Extracted error log:\n```\n{parsed.error_summary}\n```\n\n"
        f"Retrieved runbooks and past incidents:\n{context_text}"
    )

    diagnosis: DiagnosisLLMOutput = get_structured_llm(DiagnosisLLMOutput).invoke(
        [
            SystemMessage(content=DIAGNOSE_SYSTEM_PROMPT),
            HumanMessage(content=prompt),
        ]
    )

    top_similarity = max((d.similarity for d in docs), default=0.0)
    needs_review = (
        diagnosis.confidence < settings.min_confidence
        or top_similarity < settings.min_retrieval_similarity
        or not docs
    )
    return {
        "diagnosis": diagnosis,
        "needs_human_review": needs_review,
    }


def _build_report(
    state: AgentState,
    *,
    needs_human_review: bool,
    clarifying_questions: list[str],
) -> RCAReport:
    """Construct the final RCAReport from graph state."""
    parsed = state["parsed_log"]
    category = state.get("failure_category", FailureCategory.UNKNOWN)
    diagnosis = state["diagnosis"]
    docs = state.get("retrieved_docs", [])

    return RCAReport(
        failure_category=category,
        failing_stage=parsed.failing_stage,
        root_cause=diagnosis.root_cause,
        confidence=diagnosis.confidence,
        needs_human_review=needs_human_review,
        suggested_fix=diagnosis.suggested_fix,
        evidence=diagnosis.evidence,
        clarifying_questions=clarifying_questions,
        yaml_patch=diagnosis.yaml_patch,
        retrieved_docs=docs,
    )


def finalize_report_node(state: AgentState) -> AgentState:
    """Build final RCAReport when confidence gate passes."""
    return {
        "report": _build_report(
            state,
            needs_human_review=False,
            clarifying_questions=[],
        )
    }


def escalate_node(state: AgentState) -> AgentState:
    """Build conservative RCAReport flagged for human review when gate fails."""
    diagnosis = state["diagnosis"]
    questions = diagnosis.clarifying_questions or [
        "Can you share the full failing stage configuration or preceding log lines?",
        "Were any recent infra, secret, or dependency changes deployed prior to this run?",
    ]
    return {
        "report": _build_report(
            state,
            needs_human_review=True,
            clarifying_questions=questions,
        )
    }
