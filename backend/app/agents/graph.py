"""VulnFixer LangGraph StateGraph definition."""
from __future__ import annotations

import os

from langgraph.graph import END, START, StateGraph

from app.agents.nodes import (
    analyze_failure,
    apply_dependency_upgrade,
    await_approval,
    cleanup_workspace,
    create_pull_request,
    create_workspace,
    discover_manifests,
    evaluate_results,
    finalize_report,
    inspect_repository,
    normalize_findings,
    plan_repair,
    prepare_review,
    prioritize_findings,
    repair_compatibility,
    rescan_dependencies,
    run_tests,
    scan_dependencies,
)
from app.agents.routing import (
    route_after_approval,
    route_after_evaluate,
    route_after_findings,
)
from app.agents.state import AgentState


def build_graph() -> StateGraph:
    """Build and compile the VulnFixer StateGraph."""
    graph = StateGraph(AgentState)

    # ── Add all nodes ────────────────────────────────────────────────────────
    graph.add_node("inspect_repository", inspect_repository)
    graph.add_node("discover_manifests", discover_manifests)
    graph.add_node("scan_dependencies", scan_dependencies)
    graph.add_node("normalize_findings", normalize_findings)
    graph.add_node("prioritize_findings", prioritize_findings)
    graph.add_node("create_workspace", create_workspace)
    graph.add_node("plan_repair", plan_repair)
    graph.add_node("apply_dependency_upgrade", apply_dependency_upgrade)
    graph.add_node("run_tests", run_tests)
    graph.add_node("rescan_dependencies", rescan_dependencies)
    graph.add_node("evaluate_results", evaluate_results)
    graph.add_node("analyze_failure", analyze_failure)
    graph.add_node("repair_compatibility", repair_compatibility)
    graph.add_node("prepare_review", prepare_review)
    graph.add_node("await_approval", await_approval)
    graph.add_node("create_pull_request", create_pull_request)
    graph.add_node("finalize_report", finalize_report)
    graph.add_node("cleanup_workspace", cleanup_workspace)

    # ── Linear edges ─────────────────────────────────────────────────────────
    graph.add_edge(START, "inspect_repository")
    graph.add_edge("inspect_repository", "discover_manifests")
    graph.add_edge("discover_manifests", "scan_dependencies")
    graph.add_edge("scan_dependencies", "normalize_findings")
    graph.add_edge("normalize_findings", "prioritize_findings")

    # ── Conditional: findings present? ───────────────────────────────────────
    graph.add_conditional_edges(
        "prioritize_findings",
        route_after_findings,
        {
            "create_workspace": "create_workspace",
            "finalize_report": "finalize_report",
        },
    )

    graph.add_edge("create_workspace", "plan_repair")
    graph.add_edge("plan_repair", "apply_dependency_upgrade")
    graph.add_edge("apply_dependency_upgrade", "run_tests")
    graph.add_edge("run_tests", "rescan_dependencies")
    graph.add_edge("rescan_dependencies", "evaluate_results")

    # ── Conditional: repair succeeded? ───────────────────────────────────────
    graph.add_conditional_edges(
        "evaluate_results",
        route_after_evaluate,
        {
            "prepare_review": "prepare_review",
            "analyze_failure": "analyze_failure",
        },
    )

    # Retry loop: analyze -> repair_compatibility -> apply_upgrade -> run_tests -> rescan -> evaluate
    graph.add_edge("analyze_failure", "repair_compatibility")
    graph.add_edge("repair_compatibility", "apply_dependency_upgrade")

    graph.add_edge("prepare_review", "await_approval")

    # ── Conditional: approved? ────────────────────────────────────────────────
    graph.add_conditional_edges(
        "await_approval",
        route_after_approval,
        {
            "create_pull_request": "create_pull_request",
            "finalize_report": "finalize_report",
        },
    )

    graph.add_edge("create_pull_request", "finalize_report")
    graph.add_edge("finalize_report", "cleanup_workspace")
    graph.add_edge("cleanup_workspace", END)

    return graph.compile()


# Module-level compiled graph (lazy init)
_compiled_graph = None


def get_compiled_graph():
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_graph()
    return _compiled_graph
