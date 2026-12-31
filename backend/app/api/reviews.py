"""Reviews and Approvals API router."""
from __future__ import annotations

import secrets
from app.core.config import get_settings
from app.db.models import ReviewSnapshot
from fastapi import Header, APIRouter, BackgroundTasks, Depends, HTTPException, status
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
    x_api_key: str | None = Header(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Submit an approval or rejection decision for a scan's proposed PR.

    Approval is stored in the database and read by the LangGraph agent —
    the LLM never determines whether approval was granted.
    """
    key = get_settings().api_key
    if not key or not secrets.compare_digest((x_api_key or "").encode(), key.encode()):
        raise HTTPException(403, "Reviewer key required")
    scan = await db_repo.get_scan(db, scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")

    if scan.status != "awaiting_approval" or not await db.get(ReviewSnapshot, scan_id):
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
        user_id="local_reviewer",
        notes=body.notes,
    )
    await db_repo.create_audit_log(
        db, action=f"approval_{body.decision}", scan_id=scan_id,
        actor="local_reviewer", details={"decision": body.decision, "notes": body.notes}
    )

    if body.decision == "approved":
        await db_repo.update_scan(db, scan_id, status="approved")
        background_tasks.add_task(_run_pull_request_job, scan_id)
    else:
        await db_repo.update_scan(db, scan_id, status="rejected")
    return approval


async def _run_pull_request_job(scan_id: str):
    from app.agents.nodes import create_pull_request, finalize_report
    from app.db.database import get_db_context

    async with get_db_context() as db:
        approval = await db_repo.get_approval(db, scan_id)
        snapshot = await db.get(ReviewSnapshot, scan_id)
        scan = await db_repo.get_scan(db, scan_id)
        if not scan or scan.status != "approved" or not approval or approval.decision != "approved":
            return
        if not snapshot or not get_settings().github_token:
            await db_repo.update_scan(db, scan_id, status="failed")
            return
        state = {**snapshot.payload, "approval_status": "approved"}
    result = await create_pull_request(state)
    await finalize_report(result)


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

