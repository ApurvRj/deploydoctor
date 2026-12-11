from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from app.llm import get_structured_llm
from app.prompts.rca import CLASSIFY_SYSTEM_PROMPT
from app.schemas import AgentState, ClassificationResult


def classify_node(state: AgentState) -> AgentState:
    """Classify the parsed error log into a FailureCategory."""
    parsed = state["parsed_log"]
    prompt = (
        f"Failing stage: {parsed.failing_stage or 'unknown'}\n\n"
        f"Extracted error log:\n```\n{parsed.error_summary}\n```"
    )
    result: ClassificationResult = get_structured_llm(ClassificationResult).invoke(
        [
            SystemMessage(content=CLASSIFY_SYSTEM_PROMPT),
            HumanMessage(content=prompt),
        ]
    )
    return {
        "failure_category": result.failure_category,
        "classification_reasoning": result.reasoning,
    }
