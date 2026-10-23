"""Reviews and Approvals API router."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db import repositories as db_repo
from app.schemas.schemas import ApprovalOut, ApprovalRequest, PullRequestOut

router = APIRouter(prefix="/api/scans", tags=["reviews"])


@router.post("/{scan_id}/approval", response_model=ApprovalOut, status_code=status.HTTP_201_CREATED)
async def submit_approval(
    scan_id: str,
    body: ApprovalRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """
    Submit an approval or rejection decision for a scan's proposed PR.

    Approval is stored in the database and read by the LangGraph agent —
    the LLM never determines whether approval was granted.
    """
    scan = await db_repo.get_scan(db, scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")

    if scan.status not in ("awaiting_approval", "completed"):
        raise HTTPException(
            status_code=409,
            detail=f"Scan status is '{scan.status}'. Only scans awaiting approval can be approved.",
        )

    # Check for existing approval
    existing = await db_repo.get_approval(db, scan_id)
    if existing:
        raise HTTPException(
            status_code=409,
            detail=f"Approval already recorded: {existing.decision}. Cannot change decision.",
        )

    approval = await db_repo.create_approval(
        db,
        scan_id=scan_id,
        decision=body.decision,
        user_id=body.user_id,
        notes=body.notes,
    )
    await db_repo.create_audit_log(
        db, action=f"approval_{body.decision}", scan_id=scan_id,
        actor=body.user_id, details={"decision": body.decision, "notes": body.notes}
    )

    if body.decision == "approved":
        await db_repo.update_scan(db, scan_id, status="approved")
        # Trigger PR creation if approved — re-run the PR creation step
        from app.api.scans import _run_repair_job
        repo = await db_repo.get_repository(db, scan.repository_id)
        if repo:
            background_tasks.add_task(_run_pull_request_job, scan_id, scan.repository_id)
    else:
        await db_repo.update_scan(db, scan_id, status="rejected")

    return approval


async def _run_pull_request_job(scan_id: str, repo_id: str):
    """Re-invoke just the PR creation step after approval."""
    from app.agents.nodes import create_pull_request, finalize_report, cleanup_workspace
    from app.db.database import get_db_context

    async with get_db_context() as db:
        scan = await db_repo.get_scan(db, scan_id)
        repo = await db_repo.get_repository(db, repo_id)
        findings = await db_repo.list_findings(db, scan_id)

    if not scan or not repo:
        return

    from app.agents.state import AgentState
    state: AgentState = {
        "scan_id": scan_id,
        "repository_url": repo.url,
        "repository_owner": repo.owner,
        "repository_name": repo.name,
        "default_branch": repo.default_branch,
        "approval_status": "approved",
        "findings": [
            {
                "id": f.id,
                "package_name": f.package_name,
                "ecosystem": f.ecosystem,
                "installed_version": f.installed_version,
                "fixed_version": f.fixed_version,
                "severity": f.severity,
                "advisory_id": f.advisory_id,
                "manifest_file": f.manifest_file,
            }
            for f in findings
        ],
        "changed_files": [],
        "scan_results_after_fix": [],
        "test_results": None,
        "errors": [],
        "warnings": [],
        "attempt_count": 0,
        "max_attempts": 3,
        "skip_to_report": False,
        "repair_succeeded": True,
    }
    await create_pull_request(state)
    await finalize_report(state)


@router.get("/{scan_id}/approval", response_model=ApprovalOut | None)
async def get_approval(scan_id: str, db: AsyncSession = Depends(get_db)):
    approval = await db_repo.get_approval(db, scan_id)
    if not approval:
        return None
    return approval


@router.post("/{scan_id}/pull-request", response_model=PullRequestOut | None)
async def get_pull_request(scan_id: str, db: AsyncSession = Depends(get_db)):
    pr = await db_repo.get_pull_request(db, scan_id)
    if not pr:
        raise HTTPException(status_code=404, detail="No pull request found for this scan")
    return pr
