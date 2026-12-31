"""Typed state for the VulnFixer LangGraph agent."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from typing_extensions import TypedDict


class AgentState(TypedDict, total=False):
    # ── Identity ───────────────────────────────────────────────────────────
    scan_id: str
    agent_run_id: str

    # ── Repository ─────────────────────────────────────────────────────────
    repository_url: str
    repository_owner: str
    repository_name: str
    repository_path: Optional[str]      # local workspace clone path
    default_branch: str
    commit_sha: Optional[str]

    # ── Manifests & Findings ───────────────────────────────────────────────
    manifests: List[Dict[str, Any]]
    findings: List[Dict[str, Any]]      # normalized finding dicts
    selected_finding_ids: List[str]
    current_finding_id: Optional[str]
    current_finding: Optional[Dict[str, Any]]

    # ── Repair state ───────────────────────────────────────────────────────
    repair_plan: Optional[Dict[str, Any]]
    attempt_count: int                  # 0-indexed, incremented before each attempt
    max_attempts: int                   # always 3
    changed_files: List[str]
    patch_diff: Optional[str]
    failure_logs: Optional[str]
    failure_category: Optional[str]
    llm_repair_patch: Optional[str]     # patch suggested by LLM on retry

    # ── Test & scan results ────────────────────────────────────────────────
    test_results: Optional[Dict[str, Any]]
    scan_results_after_fix: List[Dict[str, Any]]

    # ── Review / approval ──────────────────────────────────────────────────
    approval_status: Optional[str]      # approved | rejected | pending | None
    pull_request_url: Optional[str]

    # ── Final status ───────────────────────────────────────────────────────
    final_status: Optional[str]
    errors: List[str]
    warnings: List[str]

    # ── Internal flow control ──────────────────────────────────────────────
    skip_to_report: bool                # set True to bypass repair flow
    contents: Dict[str, str]
    upgrade_ok: bool
    repair_succeeded: bool

