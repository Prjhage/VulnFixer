"""Database repository layer — CRUD helpers for all models."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AgentRun,
    Approval,
    AuditLog,
    Finding,
    PullRequest,
    RepairAttempt,
    Repository,
    Scan,
    ScanEvent,
)


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ─── Repository ──────────────────────────────────────────────────────────────

async def create_repository(db: AsyncSession, url: str, owner: str, name: str, default_branch: str = "main") -> Repository:
    repo = Repository(id=_uuid(), url=url, owner=owner, name=name, default_branch=default_branch)
    db.add(repo)
    await db.commit()
    await db.refresh(repo)
    return repo


async def get_repository(db: AsyncSession, repo_id: str) -> Optional[Repository]:
    result = await db.execute(select(Repository).where(Repository.id == repo_id))
    return result.scalar_one_or_none()


async def get_repository_by_url(db: AsyncSession, url: str) -> Optional[Repository]:
    result = await db.execute(select(Repository).where(Repository.url == url))
    return result.scalar_one_or_none()


async def list_repositories(db: AsyncSession, skip: int = 0, limit: int = 100) -> Sequence[Repository]:
    result = await db.execute(select(Repository).offset(skip).limit(limit))
    return result.scalars().all()


# ─── Scan ─────────────────────────────────────────────────────────────────────

async def create_scan(db: AsyncSession, repository_id: str) -> Scan:
    scan = Scan(id=_uuid(), repository_id=repository_id, status="pending")
    db.add(scan)
    await db.commit()
    await db.refresh(scan)
    return scan


async def get_scan(db: AsyncSession, scan_id: str) -> Optional[Scan]:
    result = await db.execute(select(Scan).where(Scan.id == scan_id))
    return result.scalar_one_or_none()


async def list_scans(db: AsyncSession, skip: int = 0, limit: int = 100) -> Sequence[Scan]:
    result = await db.execute(select(Scan).order_by(Scan.started_at.desc().nullsfirst()).offset(skip).limit(limit))
    return result.scalars().all()


async def update_scan(db: AsyncSession, scan_id: str, **kwargs) -> None:
    await db.execute(update(Scan).where(Scan.id == scan_id).values(**kwargs))
    await db.commit()


# ─── Finding ──────────────────────────────────────────────────────────────────

async def create_finding(db: AsyncSession, **kwargs) -> Finding:
    finding = Finding(id=_uuid(), created_at=_now(), **kwargs)
    db.add(finding)
    await db.commit()
    await db.refresh(finding)
    return finding


async def list_findings(db: AsyncSession, scan_id: str) -> Sequence[Finding]:
    result = await db.execute(select(Finding).where(Finding.scan_id == scan_id))
    return result.scalars().all()


async def get_finding(db: AsyncSession, finding_id: str) -> Optional[Finding]:
    result = await db.execute(select(Finding).where(Finding.id == finding_id))
    return result.scalar_one_or_none()


async def update_finding(db: AsyncSession, finding_id: str, **kwargs) -> None:
    await db.execute(update(Finding).where(Finding.id == finding_id).values(**kwargs))
    await db.commit()


# ─── AgentRun ─────────────────────────────────────────────────────────────────

async def create_agent_run(db: AsyncSession, scan_id: str) -> AgentRun:
    run = AgentRun(id=_uuid(), scan_id=scan_id)
    db.add(run)
    await db.commit()
    await db.refresh(run)
    return run


async def update_agent_run(db: AsyncSession, run_id: str, **kwargs) -> None:
    await db.execute(update(AgentRun).where(AgentRun.id == run_id).values(**kwargs))
    await db.commit()


async def get_latest_agent_run(db: AsyncSession, scan_id: str) -> Optional[AgentRun]:
    result = await db.execute(
        select(AgentRun).where(AgentRun.scan_id == scan_id).order_by(AgentRun.started_at.desc()).limit(1)
    )
    return result.scalar_one_or_none()


# ─── RepairAttempt ────────────────────────────────────────────────────────────

async def create_repair_attempt(db: AsyncSession, finding_id: str, attempt_number: int, **kwargs) -> RepairAttempt:
    attempt = RepairAttempt(id=_uuid(), finding_id=finding_id, attempt_number=attempt_number, created_at=_now(), **kwargs)
    db.add(attempt)
    await db.commit()
    await db.refresh(attempt)
    return attempt


async def list_repair_attempts(db: AsyncSession, finding_id: str) -> Sequence[RepairAttempt]:
    result = await db.execute(
        select(RepairAttempt).where(RepairAttempt.finding_id == finding_id).order_by(RepairAttempt.attempt_number)
    )
    return result.scalars().all()


async def update_repair_attempt(db: AsyncSession, attempt_id: str, **kwargs) -> None:
    await db.execute(update(RepairAttempt).where(RepairAttempt.id == attempt_id).values(**kwargs))
    await db.commit()


# ─── Approval ─────────────────────────────────────────────────────────────────

async def create_approval(db: AsyncSession, scan_id: str, decision: str, user_id: str = "local_user", notes: str | None = None) -> Approval:
    approval = Approval(id=_uuid(), scan_id=scan_id, decision=decision, user_id=user_id, notes=notes, created_at=_now())
    db.add(approval)
    await db.commit()
    await db.refresh(approval)
    return approval


async def get_approval(db: AsyncSession, scan_id: str) -> Optional[Approval]:
    result = await db.execute(
        select(Approval).where(Approval.scan_id == scan_id).order_by(Approval.created_at.desc()).limit(1)
    )
    return result.scalar_one_or_none()


# ─── PullRequest ──────────────────────────────────────────────────────────────

async def create_pull_request(db: AsyncSession, scan_id: str, **kwargs) -> PullRequest:
    pr = PullRequest(id=_uuid(), scan_id=scan_id, created_at=_now(), **kwargs)
    db.add(pr)
    await db.commit()
    await db.refresh(pr)
    return pr


async def get_pull_request(db: AsyncSession, scan_id: str) -> Optional[PullRequest]:
    result = await db.execute(select(PullRequest).where(PullRequest.scan_id == scan_id).limit(1))
    return result.scalar_one_or_none()


async def update_pull_request(db: AsyncSession, pr_id: str, **kwargs) -> None:
    await db.execute(update(PullRequest).where(PullRequest.id == pr_id).values(**kwargs))
    await db.commit()


# ─── AuditLog ─────────────────────────────────────────────────────────────────

async def create_audit_log(db: AsyncSession, action: str, scan_id: str | None = None, actor: str = "system", details: Dict[str, Any] | None = None) -> AuditLog:
    log = AuditLog(id=_uuid(), scan_id=scan_id, actor=actor, action=action, details=details, created_at=_now())
    db.add(log)
    await db.commit()
    return log


async def list_audit_logs(db: AsyncSession, scan_id: str) -> Sequence[AuditLog]:
    result = await db.execute(
        select(AuditLog).where(AuditLog.scan_id == scan_id).order_by(AuditLog.created_at)
    )
    return result.scalars().all()


# ─── ScanEvent ────────────────────────────────────────────────────────────────

async def create_scan_event(db: AsyncSession, scan_id: str, event_type: str, node: str | None = None, message: str | None = None, data: Dict | None = None) -> ScanEvent:
    event = ScanEvent(id=_uuid(), scan_id=scan_id, event_type=event_type, node=node, message=message, data=data, created_at=_now())
    db.add(event)
    await db.commit()
    return event


async def list_scan_events(db: AsyncSession, scan_id: str, after_id: str | None = None) -> Sequence[ScanEvent]:
    q = select(ScanEvent).where(ScanEvent.scan_id == scan_id).order_by(ScanEvent.created_at)
    result = await db.execute(q)
    events = result.scalars().all()
    if after_id:
        ids = [e.id for e in events]
        if after_id in ids:
            idx = ids.index(after_id) + 1
            events = events[idx:]
    return events
