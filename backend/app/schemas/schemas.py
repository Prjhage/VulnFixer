"""Pydantic schemas for all API request/response models."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


# ─── Common ────────────────────────────────────────────────────────────────────

class PaginatedResponse(BaseModel):
    total: int
    skip: int
    limit: int
    items: List[Any]


class ErrorResponse(BaseModel):
    error: str
    detail: Optional[str] = None


# ─── Repository ────────────────────────────────────────────────────────────────

class RepositoryCreate(BaseModel):
    url: str = Field(..., description="GitHub repository URL")

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        from app.core.security import validate_github_url
        return validate_github_url(v)


class RepositoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    url: str
    owner: str
    name: str
    default_branch: str
    created_at: datetime


# ─── Scan ──────────────────────────────────────────────────────────────────────

class ScanCreate(BaseModel):
    repository_id: str


class ScanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    repository_id: str
    status: str
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    summary: Optional[Dict[str, Any]]
    commit_sha: Optional[str]
    manifests_found: Optional[List[str]]


# ─── Finding ───────────────────────────────────────────────────────────────────

class FindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    scan_id: str
    package_name: str
    ecosystem: str
    installed_version: str
    fixed_version: Optional[str]
    severity: Optional[str]
    advisory_id: Optional[str]
    affected_range: Optional[str]
    description: Optional[str]
    source: str
    status: str
    manifest_file: Optional[str]
    created_at: datetime


# ─── Repair ────────────────────────────────────────────────────────────────────

class RepairRequest(BaseModel):
    finding_ids: List[str] = Field(..., min_length=1)


class RepairAttemptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    finding_id: str
    attempt_number: int
    patch_diff: Optional[str]
    test_results: Optional[Dict[str, Any]]
    failure_logs: Optional[str]
    failure_category: Optional[str]
    post_scan_results: Optional[Dict[str, Any]]
    status: str
    created_at: datetime


# ─── Review / Approval ─────────────────────────────────────────────────────────

class ApprovalRequest(BaseModel):
    decision: str = Field(..., pattern="^(approved|rejected)$")
    notes: Optional[str] = None
    user_id: str = "local_user"


class ApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    scan_id: str
    user_id: str
    decision: str
    notes: Optional[str]
    created_at: datetime


# ─── Pull Request ──────────────────────────────────────────────────────────────

class PullRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    scan_id: str
    pr_url: Optional[str]
    pr_number: Optional[int]
    branch_name: Optional[str]
    status: str
    created_at: datetime


# ─── Diff ──────────────────────────────────────────────────────────────────────

class DiffOut(BaseModel):
    scan_id: str
    diff: Optional[str]
    changed_files: List[str]
    attempt_number: Optional[int]


# ─── Scan Event ────────────────────────────────────────────────────────────────

class ScanEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    scan_id: str
    event_type: str
    node: Optional[str]
    message: Optional[str]
    data: Optional[Dict[str, Any]]
    created_at: datetime


# ─── Report ────────────────────────────────────────────────────────────────────

class ReportOut(BaseModel):
    scan_id: str
    repository_url: str
    commit_sha: Optional[str]
    scan_timestamp: Optional[datetime]
    scanner_sources: List[str]
    vulnerabilities_found: int
    findings: List[FindingOut]
    repair_attempts: List[RepairAttemptOut]
    unresolved_findings: List[FindingOut]
    approval: Optional[ApprovalOut]
    pull_request: Optional[PullRequestOut]
    limitations: List[str]
    warnings: List[str]


# ─── Audit Log ─────────────────────────────────────────────────────────────────

class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    scan_id: Optional[str]
    actor: str
    action: str
    details: Optional[Dict[str, Any]]
    created_at: datetime


# ─── Agent Run ─────────────────────────────────────────────────────────────────

class AgentRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    scan_id: str
    current_node: Optional[str]
    attempt_count: int
    status: str
    started_at: datetime
    completed_at: Optional[datetime]


# ─── Dashboard Stats ───────────────────────────────────────────────────────────

class DashboardStats(BaseModel):
    repositories_scanned: int
    vulnerabilities_found: int
    repairs_validated: int
    repairs_failed: int
    by_severity: Dict[str, int]
    recent_scans: List[ScanOut]
