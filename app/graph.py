from __future__ import annotations

from functools import lru_cache

from langgraph.graph import END, START, StateGraph

from app.nodes.classify import classify_node
from app.nodes.diagnose import diagnose_node, escalate_node, finalize_report_node
from app.nodes.parse import parse_node
from app.nodes.retrieve import retrieve_node
from app.schemas import AgentState, RCAReport


def _route_confidence_gate(state: AgentState) -> str:
    """Route low-confidence or ungrounded diagnoses to human review."""
    return "escalate" if state.get("needs_human_review", True) else "finalize"


def build_graph():
    """Compile the DeployDoctor LangGraph RCA workflow."""
    workflow = StateGraph(AgentState)

    workflow.add_node("parse", parse_node)
    workflow.add_node("classify", classify_node)
    workflow.add_node("retrieve", retrieve_node)
    workflow.add_node("diagnose", diagnose_node)
    workflow.add_node("finalize", finalize_report_node)
    workflow.add_node("escalate", escalate_node)

    workflow.add_edge(START, "parse")
    workflow.add_edge("parse", "classify")
    workflow.add_edge("classify", "retrieve")
    workflow.add_edge("retrieve", "diagnose")
    workflow.add_conditional_edges(
        "diagnose",
        _route_confidence_gate,
        {
            "finalize": "finalize",
            "escalate": "escalate",
        },
    )
    workflow.add_edge("finalize", END)
    workflow.add_edge("escalate", END)

    return workflow.compile()


@lru_cache(maxsize=1)
def get_compiled_graph():
    """Return a cached compiled LangGraph instance."""
    return build_graph()


def run_rca(raw_log: str, pipeline_source: str | None = None) -> RCAReport:
    """Run end-to-end RCA on a raw CI/CD failure log."""
    graph = get_compiled_graph()
    result = graph.invoke(
        {
            "raw_log": raw_log,
            "pipeline_source": pipeline_source,
        }
    )
    return result["report"]
