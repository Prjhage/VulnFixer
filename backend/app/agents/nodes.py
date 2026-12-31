"""LangGraph node implementations for VulnFixer."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import structlog

from app.agents.prompts import FAILURE_ANALYSIS_PROMPT, REPAIR_PLAN_PROMPT
from app.agents.state import AgentState
from app.core.config import get_settings
from app.db.database import get_db_context
from app.db import repositories as db_repo
from app.services import (
    repository_service,
    scanner_service,
    sandbox_service,
    repair_service,
    test_service,
    github_service,
)

log = structlog.get_logger(__name__)


# ─── LLM helpers ─────────────────────────────────────────────────────────────

def _get_llm():
    """Return a LangChain LLM instance based on configured provider."""
    settings = get_settings()
    provider = settings.llm_provider.lower()
    try:
        if provider == "ollama":
            from langchain_ollama import ChatOllama
            return ChatOllama(
                base_url=settings.ollama_base_url,
                model=settings.ollama_model,
                temperature=0.1,
            )
        elif provider == "openai":
            from langchain_openai import ChatOpenAI
            return ChatOpenAI(
                api_key=settings.llm_api_key,
                model=settings.llm_model or "gpt-4o-mini",
                temperature=0.1,
            )
    except Exception as exc:
        log.warning("llm_init_failed", provider=provider, error=str(exc))
    return None


async def _emit_event(scan_id: str, event_type: str, node: str, message: str, data: Dict = None):
    """Persist a scan event to the database."""
    try:
        async with get_db_context() as db:
            await db_repo.create_scan_event(db, scan_id, event_type, node, message, data)
    except Exception as exc:
        log.warning("emit_event_failed", scan_id=scan_id, error=str(exc))


async def _update_agent_run(state: AgentState, **kwargs):
    """Update the AgentRun record in the DB."""
    run_id = state.get("agent_run_id")
    if run_id:
        try:
            async with get_db_context() as db:
                await db_repo.update_agent_run(db, run_id, **kwargs)
        except Exception as exc:
            log.warning("update_agent_run_failed", run_id=run_id, error=str(exc))


# ─── Node 1: inspect_repository ───────────────────────────────────────────────

async def inspect_repository(state: AgentState) -> AgentState:
    node = "inspect_repository"
    scan_id = state["scan_id"]
    await _emit_event(scan_id, "node_start", node, "Inspecting repository metadata")
    await _update_agent_run(state, current_node=node)

    try:
        owner, name = repository_service.parse_owner_repo(state["repository_url"])
        token = get_settings().github_token or None
        meta = await github_service.get_repository_metadata(owner, name)
        branch = meta.get("default_branch", "main")
        sha = await repository_service.get_commit_sha(owner, name, branch, token)

        async with get_db_context() as db:
            await db_repo.update_scan(db, scan_id,
                status="running",
                started_at=datetime.now(timezone.utc),
                commit_sha=sha,
            )

        await _emit_event(scan_id, "node_done", node,
                          f"Repository: {owner}/{name} @ {branch} ({sha or 'unknown SHA'})")
        return {
            **state,
            "repository_owner": owner,
            "repository_name": name,
            "default_branch": branch,
            "commit_sha": sha,
        }
    except Exception as exc:
        log.error("inspect_repository_failed", error=str(exc))
        await _emit_event(scan_id, "node_error", node, str(exc))
        return {**state, "errors": state.get("errors", []) + [str(exc)], "skip_to_report": True}


# ─── Node 2: discover_manifests ───────────────────────────────────────────────

async def discover_manifests(state: AgentState) -> AgentState:
    node = "discover_manifests"
    scan_id = state["scan_id"]
    await _emit_event(scan_id, "node_start", node, "Discovering manifest files")
    await _update_agent_run(state, current_node=node)

    try:
        token = get_settings().github_token or None
        manifests = await repository_service.discover_manifests(
            state["repository_owner"],
            state["repository_name"],
            state.get("commit_sha") or state.get("default_branch", "main"),
            token,
        )
        paths = [m["path"] for m in manifests]
        async with get_db_context() as db:
            await db_repo.update_scan(db, scan_id, manifests_found=paths)

        await _emit_event(scan_id, "node_done", node,
                          f"Found {len(manifests)} manifest(s): {', '.join(paths) or 'none'}")
        if not manifests:
            return {**state, "manifests": [], "skip_to_report": True,
                    "warnings": state.get("warnings", []) + ["No supported manifest files found."]}
        return {**state, "manifests": manifests}
    except Exception as exc:
        log.error("discover_manifests_failed", error=str(exc))
        await _emit_event(scan_id, "node_error", node, str(exc))
        return {**state, "errors": state.get("errors", []) + [str(exc)], "skip_to_report": True}


# ─── Node 3: scan_dependencies ────────────────────────────────────────────────

async def scan_dependencies(state: AgentState) -> AgentState:
    node = "scan_dependencies"
    scan_id = state["scan_id"]
    await _emit_event(scan_id, "node_start", node, "Scanning dependencies via OSV.dev")
    await _update_agent_run(state, current_node=node)

    try:
        raw_findings = await scanner_service.scan_all_manifests(state.get("manifests", []))
        await _emit_event(scan_id, "node_done", node,
                          f"OSV scan complete — {len(raw_findings)} raw finding(s)")
        return {**state, "findings": raw_findings}
    except Exception as exc:
        log.error("scan_dependencies_failed", error=str(exc))
        await _emit_event(scan_id, "node_error", node, str(exc))
        return {**state, "errors": state.get("errors", []) + [str(exc)], "findings": [], "skip_to_report": True}


# ─── Node 4: normalize_findings ───────────────────────────────────────────────

async def normalize_findings(state: AgentState) -> AgentState:
    """Persist normalized findings to DB."""
    node = "normalize_findings"
    scan_id = state["scan_id"]
    await _emit_event(scan_id, "node_start", node, "Persisting findings")
    await _update_agent_run(state, current_node=node)

    findings = state.get("findings", [])
    selected = state.get("selected_finding_ids", [])
    if selected:
        if len(selected) != 1:
            raise ValueError("Select one finding per repair")
        async with get_db_context() as db:
            old = await db_repo.get_finding(db, selected[0])
            if old and old.scan_id == scan_id:
                keys = ("manifest_file", "ecosystem", "package_name", "installed_version", "advisory_id")
                for item in findings:
                    if all(item.get(k) == getattr(old, k) for k in keys):
                        item["id"] = old.id
                        return state
        raise ValueError("Selected finding changed or disappeared. Start a fresh scan.")
    persisted_ids = []

    async with get_db_context() as db:
        for f in findings:
            finding = await db_repo.create_finding(db, scan_id=scan_id, **{
                k: v for k, v in f.items()
                if k in ("package_name", "ecosystem", "installed_version", "fixed_version",
                          "severity", "advisory_id", "affected_range", "description",
                          "source", "status", "manifest_file")
            })
            f["id"] = finding.id
            persisted_ids.append(finding.id)

    await _emit_event(scan_id, "node_done", node, f"Persisted {len(persisted_ids)} finding(s)")
    return {**state, "findings": findings}


# ─── Node 5: prioritize_findings ──────────────────────────────────────────────

async def prioritize_findings(state: AgentState) -> AgentState:
    """Sort findings by severity and filter to selected IDs."""
    node = "prioritize_findings"
    scan_id = state["scan_id"]
    await _emit_event(scan_id, "node_start", node, "Prioritizing findings")
    await _update_agent_run(state, current_node=node)

    SEV_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "UNKNOWN": 4}
    findings = sorted(state.get("findings", []),
                      key=lambda f: SEV_ORDER.get(f.get("severity", "UNKNOWN"), 4))

    selected_ids = state.get("selected_finding_ids", [])
    if selected_ids:
        findings = [f for f in findings if f.get("id") in selected_ids]

    summary = {
        "total": len(state.get("findings", [])),
        "selected": len(findings),
        "by_severity": {},
    }
    for f in state.get("findings", []):
        sev = f.get("severity", "UNKNOWN")
        summary["by_severity"][sev] = summary["by_severity"].get(sev, 0) + 1

    async with get_db_context() as db:
        await db_repo.update_scan(db, scan_id, summary=summary)

    await _emit_event(scan_id, "node_done", node,
                      f"{len(findings)} finding(s) selected for repair")
    return {**state, "findings": findings}


# ─── Node 6: create_workspace ─────────────────────────────────────────────────

async def create_workspace(state: AgentState) -> AgentState:
    node = "create_workspace"
    scan_id = state["scan_id"]
    await _emit_event(scan_id, "node_start", node, "Creating workspace and cloning repository")
    await _update_agent_run(state, current_node=node)

    settings = get_settings()
    ws_path = sandbox_service.create_workspace(settings.workspace_base_dir)

    token = settings.github_token or None
    rc, stdout, stderr = await sandbox_service.clone_repository(
        state["repository_url"], ws_path, token
    )
    if rc != 0:
        sandbox_service.cleanup_workspace(ws_path)
        err = f"Clone failed (exit {rc}): {stderr[:500]}"
        await _emit_event(scan_id, "node_error", node, err)
        return {**state, "errors": state.get("errors", []) + [err], "skip_to_report": True}

    import subprocess
    from pathlib import Path
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ws_path, text=True).strip()
    if head != state.get("commit_sha") or any(p.is_symlink() for p in Path(ws_path).rglob("*")):
        sandbox_service.cleanup_workspace(ws_path)
        raise ValueError("Checkout changed or contains unsupported symlinks")
    await _emit_event(scan_id, "node_done", node, f"Workspace ready: {ws_path}")
    return {**state, "repository_path": ws_path}


# ─── Node 7: plan_repair ──────────────────────────────────────────────────────

async def plan_repair(state: AgentState) -> AgentState:
    node = "plan_repair"
    scan_id = state["scan_id"]
    await _emit_event(scan_id, "node_start", node, "Planning repair")
    await _update_agent_run(state, current_node=node)

    findings = state.get("findings", [])
    if not findings:
        return {**state, "skip_to_report": True}

    # Pick first finding for this run (iterate over multiple if needed in future)
    current_finding = findings[0]
    state = {**state, "current_finding": current_finding, "current_finding_id": current_finding.get("id")}

    plan = {
        "package_name": current_finding.get("package_name"),
        "ecosystem": current_finding.get("ecosystem"),
        "installed_version": current_finding.get("installed_version"),
        "fixed_version": current_finding.get("fixed_version"),
        "manifest_file": current_finding.get("manifest_file"),
        "advisory_id": current_finding.get("advisory_id"),
        "action": "upgrade" if current_finding.get("fixed_version") else "no_fix",
    }

    # LLM enrichment (optional, falls back gracefully)
    llm = _get_llm()
    if llm and plan["action"] == "upgrade":
        try:
            prompt = REPAIR_PLAN_PROMPT.format(**{
                **current_finding,
                "description": (current_finding.get("description") or "")[:500],
            })
            resp = await llm.ainvoke(prompt)
            content = resp.content if hasattr(resp, "content") else str(resp)
            match = re.search(r"\{.*\}", content, re.DOTALL)
            if match:
                llm_plan = json.loads(match.group())
                plan["llm_rationale"] = llm_plan.get("rationale", "")
        except Exception as exc:
            log.warning("plan_repair_llm_failed", error=str(exc))

    await _emit_event(scan_id, "node_done", node,
                      f"Plan: {plan['action']} {plan.get('package_name')} to {plan.get('fixed_version', 'N/A')}")
    return {**state, "repair_plan": plan, "attempt_count": 0}


# ─── Node 8: apply_dependency_upgrade ─────────────────────────────────────────

async def apply_dependency_upgrade(state: AgentState) -> AgentState:
    node = "apply_dependency_upgrade"
    scan_id = state["scan_id"]
    attempt = state.get("attempt_count", 0) + 1
    await _emit_event(scan_id, "node_start", node, f"Attempt {attempt}: applying dependency upgrade")
    await _update_agent_run(state, current_node=node, attempt_count=attempt)

    finding = state.get("current_finding", {})
    ws_path = state.get("repository_path")

    if not ws_path or finding.get("manifest_file") not in {"requirements.txt", "package.json"}:
        raise ValueError("Repair requires a checkout and a supported direct dependency")
    result = await repair_service.apply_dependency_upgrade(ws_path, finding)

    return {
        **state,
        "attempt_count": attempt,
        "upgrade_ok": bool(result.get("success")),
        "changed_files": result.get("changed_files", []),
        "failure_logs": result.get("stderr") if not result.get("success") else None,
    }


# ─── Node 9: run_tests ────────────────────────────────────────────────────────

async def run_tests(state: AgentState) -> AgentState:
    node = "run_tests"
    scan_id = state["scan_id"]
    await _emit_event(scan_id, "node_start", node, "Running tests and security rescan")
    await _update_agent_run(state, current_node=node)

    ws_path = state.get("repository_path")
    if not ws_path:
        raise ValueError("Missing test workspace")
    test_results = await test_service.run_tests(ws_path)

    patch_diff = sandbox_service.capture_diff(ws_path)
    changed_files = sandbox_service.list_changed_files(ws_path)

    await _emit_event(scan_id, "node_done", node,
                      f"Tests {'passed' if test_results.get('passed') else 'failed/skipped'}")
    return {**state, "test_results": test_results, "patch_diff": patch_diff, "changed_files": changed_files}


# ─── Node 10: rescan_dependencies ─────────────────────────────────────────────

async def rescan_dependencies(state: AgentState) -> AgentState:
    node = "rescan_dependencies"
    scan_id = state["scan_id"]
    await _emit_event(scan_id, "node_start", node, "Re-scanning dependencies after fix")
    await _update_agent_run(state, current_node=node)

    ws_path = state.get("repository_path")
    manifests = state.get("manifests", [])

    # Re-read manifest contents from workspace
    updated_manifests = []
    for m in manifests:
        local_path = os.path.join(ws_path or "", m["path"]) if ws_path else None
        if local_path and os.path.exists(local_path):
            with open(local_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        else:
            content = m.get("content", "")
        updated_manifests.append({**m, "content": content})

    post_findings = await scanner_service.scan_all_manifests(updated_manifests)
    await _emit_event(scan_id, "node_done", node,
                      f"Post-repair scan: {len(post_findings)} finding(s) remain")
    return {**state, "scan_results_after_fix": post_findings}


# ─── Node 11: evaluate_results ────────────────────────────────────────────────

async def evaluate_results(state: AgentState) -> AgentState:
    node = "evaluate_results"
    scan_id = state["scan_id"]
    await _emit_event(scan_id, "node_start", node, "Evaluating repair results")
    await _update_agent_run(state, current_node=node)

    test_results = state.get("test_results", {})
    post_findings = state.get("scan_results_after_fix", [])
    finding = state.get("current_finding", {})
    finding_id = state.get("current_finding_id")

    # Check if the specific vulnerability is gone
    advisory_id = finding.get("advisory_id")
    pkg_name = finding.get("package_name")
    still_vulnerable = any(
        f.get("advisory_id") == advisory_id and f.get("package_name") == pkg_name
        for f in post_findings
    )

    tests_ok = test_results.get("ran") and test_results.get("passed") and not test_results.get("skipped")
    repair_succeeded = bool(tests_ok and not still_vulnerable and state.get("patch_diff")
                            and state.get("upgrade_ok") and not state.get("errors"))

    # Persist RepairAttempt
    async with get_db_context() as db:
        if finding_id:
            await db_repo.create_repair_attempt(
                db,
                finding_id=finding_id,
                attempt_number=state.get("attempt_count", 1),
                patch_diff=state.get("patch_diff"),
                test_results=test_results,
                failure_logs=state.get("failure_logs"),
                post_scan_results={"findings": post_findings, "still_vulnerable": still_vulnerable},
                status="success" if repair_succeeded else "failed",
            )
            await db_repo.update_finding(db, finding_id,
                status="validation_passed" if repair_succeeded else "validation_failed")

    await _emit_event(scan_id, "node_done", node,
                      f"Repair {'SUCCEEDED' if repair_succeeded else 'FAILED'} "
                      f"(still_vulnerable={still_vulnerable}, tests_ok={tests_ok})")
    return {**state, "repair_succeeded": repair_succeeded}


# ─── Node 12: analyze_failure ─────────────────────────────────────────────────

async def analyze_failure(state: AgentState) -> AgentState:
    node = "analyze_failure"
    scan_id = state["scan_id"]
    await _emit_event(scan_id, "node_start", node, "Analyzing failure and planning retry")
    await _update_agent_run(state, current_node=node)

    failure_logs = state.get("failure_logs", "") or ""
    test_results = state.get("test_results", {})
    test_stderr = test_results.get("stderr", "") if test_results else ""
    combined_logs = f"{failure_logs}\n{test_stderr}"[:2000]

    failure_category = repair_service.classify_failure("", combined_logs)

    llm_patch = None
    llm = _get_llm()
    if llm:
        try:
            finding = state.get("current_finding", {})
            # Collect relevant source files (limited)
            ws_path = state.get("repository_path", "")
            relevant_files = ""
            for fname in state.get("changed_files", [])[:3]:
                fpath = os.path.join(ws_path, fname)
                if os.path.exists(fpath):
                    with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                        content = f.read()[:1000]
                    relevant_files += f"\n=== {fname} ===\n{content}\n"

            prompt = FAILURE_ANALYSIS_PROMPT.format(
                package_name=finding.get("package_name", ""),
                installed_version=finding.get("installed_version", ""),
                fixed_version=finding.get("fixed_version", ""),
                failure_category=failure_category,
                failure_logs=combined_logs,
                relevant_files=relevant_files or "(none available)",
            )
            resp = await llm.ainvoke(prompt)
            content = resp.content if hasattr(resp, "content") else str(resp)
            # Only use it if it looks like a diff
            if content.strip().startswith("---") or content.strip().startswith("diff"):
                llm_patch = content
        except Exception as exc:
            log.warning("analyze_failure_llm_failed", error=str(exc))

    await _emit_event(scan_id, "node_done", node,
                      f"Failure category: {failure_category}, LLM patch: {'yes' if llm_patch else 'no'}")
    return {**state, "failure_category": failure_category, "llm_repair_patch": llm_patch}


# ─── Node 13: repair_compatibility ────────────────────────────────────────────

async def repair_compatibility(state: AgentState) -> AgentState:
    """Apply LLM-generated patch for retry attempt."""
    node = "repair_compatibility"
    scan_id = state["scan_id"]
    await _emit_event(scan_id, "node_start", node, "Applying LLM-suggested repair")
    await _update_agent_run(state, current_node=node)

    ws_path = state.get("repository_path")
    patch = state.get("llm_repair_patch")

    if not patch or not ws_path:
        await _emit_event(scan_id, "node_done", node, "No LLM patch available — skipping compatibility repair")
        return state

    success, error = repair_service._apply_llm_patch(ws_path, patch)
    if not success:
        await _emit_event(scan_id, "node_error", node, f"LLM patch failed: {error}")
        return {**state, "failure_logs": (state.get("failure_logs") or "") + f"\nLLM patch error: {error}"}

    await _emit_event(scan_id, "node_done", node, "LLM patch applied")
    return state


# ─── Node 14: prepare_review ──────────────────────────────────────────────────

async def prepare_review(state: AgentState) -> AgentState:
    if not state.get("repair_succeeded"):
        return {**state, "approval_status": "blocked"}
    node = "prepare_review"
    scan_id = state["scan_id"]
    await _emit_event(scan_id, "node_start", node, "Preparing review package")
    await _update_agent_run(state, current_node=node)

    from app.db.models import ReviewSnapshot
    from pathlib import Path

    files = state["changed_files"]
    allowed = {"requirements.txt", "package.json", "package-lock.json"}
    if not files or not set(files) <= allowed or not state.get("commit_sha"):
        raise ValueError("Only tracked root manifests at a known commit can be published")
    payload = {k: state[k] for k in (
        "scan_id", "commit_sha", "repository_owner", "repository_name", "default_branch",
        "findings", "changed_files", "test_results", "scan_results_after_fix",
        "patch_diff", "repair_succeeded",
    )}
    root = Path(state["repository_path"])
    payload["contents"] = {name: (root / name).read_bytes().decode("utf-8") for name in files}
    async with get_db_context() as db:
        db.add(ReviewSnapshot(scan_id=scan_id, payload=payload))
        await db.flush()
        await db.commit()

    await _emit_event(scan_id, "node_done", node,
                      "Review ready — awaiting explicit human approval before PR creation")
    return {**state, "approval_status": "pending"}


# ─── Node 15: await_approval ──────────────────────────────────────────────────

async def await_approval(state: AgentState) -> AgentState:
    """Read approval from the database — never inferred from LLM."""
    if not state.get("repair_succeeded"):
        return state
    node = "await_approval"
    scan_id = state["scan_id"]
    await _update_agent_run(state, current_node=node)

    # Only the authenticated approval endpoint can resume a snapshot.
    return {**state, "approval_status": "pending"}


async def create_pull_request(state: AgentState) -> AgentState:
    node = "create_pull_request"
    scan_id = state["scan_id"]
    await _emit_event(scan_id, "node_start", node, "Creating GitHub pull request")
    await _update_agent_run(state, current_node=node)

    # Hard gate — must be explicitly approved
    if state.get("approval_status") != "approved":
        err = "PR creation blocked: scan has not been explicitly approved."
        await _emit_event(scan_id, "node_error", node, err)
        return {**state, "errors": state.get("errors", []) + [err]}

    settings = get_settings()
    if not settings.github_token:
        err = "PR creation skipped: GITHUB_TOKEN is not configured."
        await _emit_event(scan_id, "node_done", node, err)
        async with get_db_context() as db:
            await db_repo.update_scan(db, scan_id, status="completed")
        return {**state, "warnings": state.get("warnings", []) + [err]}

    owner = state.get("repository_owner", "")
    repo = state.get("repository_name", "")
    base_branch = state.get("default_branch", "main")
    branch_name = github_service.generate_branch_name(scan_id)
    findings = state.get("findings", [])
    repair_attempts_data: List[Dict] = []

    try:
        # Get base SHA
        base_sha = await github_service.get_latest_sha(owner, repo, base_branch)

        if not base_sha or state.get("commit_sha") != base_sha:
            raise ValueError("Base branch changed. Rescan before publishing.")
        contents = state.get("contents")
        if not contents or not state.get("repair_succeeded"):
            raise ValueError("Missing validated changes")
        await github_service.create_branch(owner, repo, branch_name, base_sha)
        for fname, content in contents.items():
            existing_sha = await github_service.get_file_sha(owner, repo, fname, branch_name)
            await github_service.push_file(
                owner, repo, fname, content,
                message=f"vulnfixer: update {fname} [{scan_id[:8]}]",
                branch=branch_name, sha=existing_sha,
            )

        # Generate PR body
        body = github_service.generate_pr_body(
            scan_id=scan_id,
            findings=findings,
            repair_attempts=repair_attempts_data,
            test_results=state.get("test_results"),
            post_scan_results=state.get("scan_results_after_fix", []),
            warnings=state.get("warnings", []),
        )

        pr_data = await github_service.create_pull_request(
            owner, repo, branch_name, base_branch,
            title=f"vulnfixer: Remediate {len(findings)} vulnerability/vulnerabilities [{scan_id[:8]}]",
            body=body,
        )
        pr_url = pr_data.get("html_url", "")
        pr_number = pr_data.get("number")

        async with get_db_context() as db:
            await db_repo.create_pull_request(db, scan_id,
                pr_url=pr_url, pr_number=pr_number, branch_name=branch_name, status="open")
            await db_repo.create_audit_log(db, action="pull_request_created", scan_id=scan_id,
                details={"pr_url": pr_url, "branch": branch_name})

        await _emit_event(scan_id, "node_done", node, f"PR created: {pr_url}")
        return {**state, "pull_request_url": pr_url}

    except Exception as exc:
        log.error("create_pull_request_failed", error=str(exc))
        await _emit_event(scan_id, "node_error", node, str(exc))
        return {**state, "errors": state.get("errors", []) + [str(exc)]}


# ─── Node 17: finalize_report ─────────────────────────────────────────────────

async def finalize_report(state: AgentState) -> AgentState:
    node = "finalize_report"
    scan_id = state["scan_id"]
    await _emit_event(scan_id, "node_start", node, "Finalizing report")
    await _update_agent_run(state, current_node=node)

    errors = state.get("errors", [])
    repair_ok = state.get("repair_succeeded", False)
    findings = state.get("findings", [])

    if errors:
        final_status = "failed"
    elif not state.get("manifests") and not state.get("pull_request_url"):
        final_status = "incomplete"
    elif not findings:
        final_status = "clean"
    elif repair_ok and state.get("pull_request_url"):
        final_status = "pr_created"
    elif repair_ok:
        final_status = "validated_no_pr"
    else:
        final_status = "manual_review_required"

    async with get_db_context() as db:
        await db_repo.update_scan(db, scan_id,
            status=("failed" if errors or final_status == "incomplete" else
                    "awaiting_approval" if state.get("approval_status") == "pending" else "completed"),
            completed_at=datetime.now(timezone.utc),
        )
        if state.get("agent_run_id"):
            await db_repo.update_agent_run(db, state["agent_run_id"],
                status="completed",
                completed_at=datetime.now(timezone.utc),
            )

    await _emit_event(scan_id, "node_done", node, f"Final status: {final_status}")
    return {**state, "final_status": final_status}


# ─── Node 18: cleanup_workspace ───────────────────────────────────────────────

async def cleanup_workspace(state: AgentState) -> AgentState:
    node = "cleanup_workspace"
    scan_id = state["scan_id"]
    ws_path = state.get("repository_path")
    if ws_path:
        sandbox_service.cleanup_workspace(ws_path)
        await _emit_event(scan_id, "node_done", node, f"Workspace cleaned: {ws_path}")
    return {**state, "repository_path": None}

