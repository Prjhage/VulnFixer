"""Routing functions for LangGraph conditional edges."""
from __future__ import annotations

from app.agents.state import AgentState


def route_after_findings(state: AgentState) -> str:
    """After finding prioritization: skip repair if nothing to fix."""
    if state.get("skip_to_report") or not state.get("findings"):
        return "finalize_report"
    if not state.get("selected_finding_ids"):
        return "finalize_report"
    return "create_workspace"


def route_after_evaluate(state: AgentState) -> str:
    """After evaluating repair results."""
    if state.get("repair_succeeded"):
        return "prepare_review"
    attempt_count = state.get("attempt_count", 0)
    max_attempts = state.get("max_attempts", 3)
    if attempt_count >= max_attempts:
        # Exhausted — go to review with failure noted
        return "prepare_review"
    return "analyze_failure"


def route_after_approval(state: AgentState) -> str:
    """Route based on the approval decision read from the database."""
    approval = state.get("approval_status")
    if approval == "approved":
        return "create_pull_request"
    # rejected, pending, or missing — skip PR
    return "finalize_report"
