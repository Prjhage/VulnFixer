"""Scans API router — creates scans and runs the LangGraph agent."""
from __future__ import annotations

import asyncio
from typing import Any, AsyncGenerator, Dict, List

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db import repositories as db_repo
from app.schemas.schemas import (
    AgentRunOut,
    DashboardStats,
    FindingOut,
    RepairRequest,
    ScanCreate,
    ScanEventOut,
    ScanOut,
)

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/scans", tags=["scans"])


# ─── Background job ──────────────────────────────────────────────────────────

async def _run_scan_job(scan_id: str, repository_url: str, selected_finding_ids: List[str]):
    """Run the full LangGraph agent for a scan."""
    from app.agents.graph import get_compiled_graph
    from app.agents.state import AgentState
    from app.db.database import get_db_context

    async with get_db_context() as db:
        agent_run = await db_repo.create_agent_run(db, scan_id)

    initial_state: AgentState = {
        "scan_id": scan_id,
        "agent_run_id": agent_run.id,
        "repository_url": repository_url,
        "selected_finding_ids": selected_finding_ids,
        "attempt_count": 0,
        "max_attempts": 3,
        "findings": [],
        "manifests": [],
        "changed_files": [],
        "scan_results_after_fix": [],
        "errors": [],
        "warnings": [],
        "skip_to_report": False,
        "repair_succeeded": False,
    }

    try:
        graph = get_compiled_graph()
        final_state = await graph.ainvoke(initial_state)
        log.info("scan_completed", scan_id=scan_id, status=final_state.get("final_status"))
    except Exception as exc:
        log.error("scan_agent_error", scan_id=scan_id, error=str(exc))
        async with get_db_context() as db:
            await db_repo.update_scan(db, scan_id, status="failed")
            await db_repo.create_scan_event(db, scan_id, "error", None, str(exc))


# ─── Repair background job ────────────────────────────────────────────────────

async def _run_repair_job(scan_id: str, repository_url: str, finding_ids: List[str]):
    """Re-run the agent with selected finding IDs for targeted repair."""
    await _run_scan_job(scan_id, repository_url, finding_ids)


# ─── Endpoints ───────────────────────────────────────────────────────────────

@router.post("", response_model=ScanOut, status_code=status.HTTP_202_ACCEPTED)
async def create_scan(
    body: ScanCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Create a new scan and start it in the background."""
    repo = await db_repo.get_repository(db, body.repository_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    scan = await db_repo.create_scan(db, body.repository_id)
    background_tasks.add_task(_run_scan_job, scan.id, repo.url, [])
    return scan


@router.get("", response_model=List[ScanOut])
async def list_scans(skip: int = 0, limit: int = 50, db: AsyncSession = Depends(get_db)):
    return await db_repo.list_scans(db, skip=skip, limit=min(limit, 200))


@router.get("/dashboard", response_model=DashboardStats)
async def get_dashboard(db: AsyncSession = Depends(get_db)):
    """Aggregate stats for the dashboard — real data only."""
    from sqlalchemy import func, select
    from app.db.models import Finding, Scan, Repository

    total_repos_result = await db.execute(select(func.count(Repository.id)))
    total_repos = total_repos_result.scalar() or 0

    total_vulns_result = await db.execute(select(func.count(Finding.id)))
    total_vulns = total_vulns_result.scalar() or 0

    repairs_passed_result = await db.execute(
        select(func.count(Finding.id)).where(Finding.status == "validation_passed")
    )
    repairs_passed = repairs_passed_result.scalar() or 0

    repairs_failed_result = await db.execute(
        select(func.count(Finding.id)).where(Finding.status == "validation_failed")
    )
    repairs_failed = repairs_failed_result.scalar() or 0

    # Severity breakdown
    from app.db.models import Finding
    sev_result = await db.execute(select(Finding.severity, func.count(Finding.id)).group_by(Finding.severity))
    by_severity = {row[0] or "UNKNOWN": row[1] for row in sev_result.all()}

    recent = await db_repo.list_scans(db, skip=0, limit=10)

    return DashboardStats(
        repositories_scanned=total_repos,
        vulnerabilities_found=total_vulns,
        repairs_validated=repairs_passed,
        repairs_failed=repairs_failed,
        by_severity=by_severity,
        recent_scans=[ScanOut.model_validate(s) for s in recent],
    )


@router.get("/{scan_id}", response_model=ScanOut)
async def get_scan(scan_id: str, db: AsyncSession = Depends(get_db)):
    scan = await db_repo.get_scan(db, scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    return scan


@router.get("/{scan_id}/events")
async def get_scan_events(scan_id: str, request: Request, db: AsyncSession = Depends(get_db)):
    """
    Server-Sent Events stream of scan progress.
    Clients can poll or subscribe.
    """
    scan = await db_repo.get_scan(db, scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")

    async def event_stream() -> AsyncGenerator[str, None]:
        last_id = None
        while True:
            if await request.is_disconnected():
                break
            async with db.begin_nested():
                events = await db_repo.list_scan_events(db, scan_id, after_id=last_id)
            for event in events:
                last_id = event.id
                data = {
                    "id": event.id,
                    "type": event.event_type,
                    "node": event.node,
                    "message": event.message,
                    "data": event.data,
                    "created_at": event.created_at.isoformat(),
                }
                yield f"data: {str(data)}\n\n"

            # Check if scan is complete
            current_scan = await db_repo.get_scan(db, scan_id)
            if current_scan and current_scan.status in ("completed", "failed", "cancelled"):
                yield "data: {\"type\": \"done\"}\n\n"
                break
            await asyncio.sleep(1)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/{scan_id}/findings", response_model=List[FindingOut])
async def get_scan_findings(
    scan_id: str,
    severity: str | None = None,
    status: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    scan = await db_repo.get_scan(db, scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    findings = await db_repo.list_findings(db, scan_id)
    if severity:
        findings = [f for f in findings if f.severity == severity.upper()]
    if status:
        findings = [f for f in findings if f.status == status]
    return findings


@router.post("/{scan_id}/repair", status_code=status.HTTP_202_ACCEPTED)
async def trigger_repair(
    scan_id: str,
    body: RepairRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Trigger a targeted repair for selected finding IDs."""
    scan = await db_repo.get_scan(db, scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    if scan.status not in ("completed", "failed"):
        raise HTTPException(status_code=409, detail=f"Scan is currently '{scan.status}' — wait for it to finish")

    repo = await db_repo.get_repository(db, scan.repository_id)
    await db_repo.update_scan(db, scan_id, status="running")
    await db_repo.create_audit_log(db, action="repair_triggered", scan_id=scan_id,
                                   details={"finding_ids": body.finding_ids})
    background_tasks.add_task(_run_repair_job, scan_id, repo.url, body.finding_ids)
    return {"message": "Repair job started", "scan_id": scan_id}


@router.get("/{scan_id}/diff")
async def get_diff(scan_id: str, db: AsyncSession = Depends(get_db)):
    """Return the patch diff from the most recent repair attempt."""
    from sqlalchemy import select
    from app.db.models import Finding, RepairAttempt

    scan = await db_repo.get_scan(db, scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")

    from app.db.models import ReviewSnapshot
    snapshot = await db.get(ReviewSnapshot, scan_id)
    if snapshot:
        return {"scan_id": scan_id, "diff": snapshot.payload["patch_diff"],
                "changed_files": snapshot.payload["changed_files"], "attempt_number": None}

    # Get the most recent successful or latest attempt
    from sqlalchemy import select as sa_select
    result = await db.execute(
        sa_select(RepairAttempt)
        .join(Finding, RepairAttempt.finding_id == Finding.id)
        .where(Finding.scan_id == scan_id)
        .order_by(RepairAttempt.created_at.desc())
        .limit(1)
    )
    attempt = result.scalar_one_or_none()
    if not attempt:
        return {"scan_id": scan_id, "diff": None, "changed_files": [], "attempt_number": None}

    return {
        "scan_id": scan_id,
        "diff": attempt.patch_diff,
        "changed_files": [],
        "attempt_number": attempt.attempt_number,
    }


@router.get("/{scan_id}/report")
async def get_report(scan_id: str, db: AsyncSession = Depends(get_db)):
    """Generate a full remediation report for a scan."""
    scan = await db_repo.get_scan(db, scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")

    repo = await db_repo.get_repository(db, scan.repository_id)
    findings = await db_repo.list_findings(db, scan_id)
    approval = await db_repo.get_approval(db, scan_id)
    pr = await db_repo.get_pull_request(db, scan_id)
    audit_logs = await db_repo.list_audit_logs(db, scan_id)

    from sqlalchemy import select
    from app.db.models import Finding, RepairAttempt
    repair_result = await db.execute(
        select(RepairAttempt)
        .join(Finding, RepairAttempt.finding_id == Finding.id)
        .where(Finding.scan_id == scan_id)
        .order_by(RepairAttempt.created_at)
    )
    repair_attempts = repair_result.scalars().all()

    unresolved = [f for f in findings if f.status not in ("validation_passed",)]
    limitations = []
    warnings = []
    if any(f.fixed_version is None for f in findings):
        limitations.append("Some vulnerabilities have no known fixed version.")
    if not scan.commit_sha:
        warnings.append("Repository commit SHA was not captured.")

    return {
        "scan_id": scan_id,
        "repository_url": repo.url if repo else None,
        "commit_sha": scan.commit_sha,
        "scan_timestamp": scan.started_at,
        "scanner_sources": ["osv.dev"],
        "vulnerabilities_found": len(findings),
        "findings": [FindingOut.model_validate(f).model_dump() for f in findings],
        "repair_attempts": [
            {
                "id": a.id,
                "finding_id": a.finding_id,
                "attempt_number": a.attempt_number,
                "patch_diff": a.patch_diff,
                "test_results": a.test_results,
                "failure_logs": a.failure_logs,
                "failure_category": a.failure_category,
                "post_scan_results": a.post_scan_results,
                "status": a.status,
                "created_at": a.created_at.isoformat(),
            }
            for a in repair_attempts
        ],
        "unresolved_findings": [FindingOut.model_validate(f).model_dump() for f in unresolved],
        "approval": {"decision": approval.decision, "user_id": approval.user_id, "notes": approval.notes} if approval else None,
        "pull_request": {"pr_url": pr.pr_url, "branch_name": pr.branch_name, "status": pr.status} if pr else None,
        "limitations": limitations,
        "warnings": warnings,
        "audit_log_count": len(audit_logs),
    }

