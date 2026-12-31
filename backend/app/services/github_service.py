"""GitHub integration service — branches, PRs, and repository metadata."""
from __future__ import annotations

import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

import httpx
import structlog

from app.core.config import get_settings

log = structlog.get_logger(__name__)


def _headers(token: Optional[str] = None) -> Dict[str, str]:
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def _token() -> Optional[str]:
    return get_settings().github_token or None


async def get_repository_metadata(owner: str, repo: str) -> Dict[str, Any]:
    """Fetch basic repository metadata from GitHub API."""
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}",
            headers=_headers(_token()),
        )
        if resp.status_code == 404:
            raise ValueError(f"Repository {owner}/{repo} not found or not accessible.")
        resp.raise_for_status()
        data = resp.json()
        return {
            "owner": owner,
            "name": repo,
            "full_name": data.get("full_name", f"{owner}/{repo}"),
            "default_branch": data.get("default_branch", "main"),
            "private": data.get("private", False),
            "description": data.get("description"),
            "html_url": data.get("html_url"),
            "clone_url": data.get("clone_url"),
        }


async def get_latest_sha(owner: str, repo: str, branch: str) -> str:
    """Get the current HEAD SHA of a branch."""
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/git/refs/heads/{branch}",
            headers=_headers(_token()),
        )
        resp.raise_for_status()
        return resp.json()["object"]["sha"]


async def create_branch(owner: str, repo: str, branch_name: str, base_sha: str) -> Dict[str, Any]:
    """Create a new branch from a given SHA."""
    token = _token()
    if not token:
        raise RuntimeError("GitHub token is required to create branches.")
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            f"https://api.github.com/repos/{owner}/{repo}/git/refs",
            json={"ref": f"refs/heads/{branch_name}", "sha": base_sha},
            headers=_headers(token),
        )
        if resp.status_code == 422:
            raise ValueError(f"Branch '{branch_name}' already exists or SHA is invalid.")
        resp.raise_for_status()
        return resp.json()


async def push_file(owner: str, repo: str, path: str, content: str, message: str, branch: str, sha: Optional[str] = None) -> Dict:
    """Create or update a file on GitHub."""
    import base64
    token = _token()
    if not token:
        raise RuntimeError("GitHub token is required to push files.")
    payload: Dict[str, Any] = {
        "message": message,
        "content": base64.b64encode(content.encode()).decode(),
        "branch": branch,
    }
    if sha:
        payload["sha"] = sha
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.put(
            f"https://api.github.com/repos/{owner}/{repo}/contents/{path}",
            json=payload,
            headers=_headers(token),
        )
        resp.raise_for_status()
        return resp.json()


async def get_file_sha(owner: str, repo: str, path: str, branch: str) -> Optional[str]:
    """Get existing file SHA (needed to update a file)."""
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/contents/{path}?ref={branch}",
            headers=_headers(_token()),
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json().get("sha")


async def check_existing_pr(owner: str, repo: str, head_branch: str, base_branch: str) -> Optional[Dict]:
    """Check if a PR already exists for this branch pair (idempotency check)."""
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/pulls",
            params={"head": f"{owner}:{head_branch}", "base": base_branch, "state": "open"},
            headers=_headers(_token()),
        )
        resp.raise_for_status()
        prs = resp.json()
        return prs[0] if prs else None


async def create_pull_request(
    owner: str,
    repo: str,
    head_branch: str,
    base_branch: str,
    title: str,
    body: str,
) -> Dict[str, Any]:
    """Create a pull request. Raises if no token or PR already exists."""
    token = _token()
    if not token:
        raise RuntimeError("GitHub token is required to create pull requests.")

    # Idempotency check
    existing = await check_existing_pr(owner, repo, head_branch, base_branch)
    if existing:
        log.info("pr_already_exists", pr_url=existing.get("html_url"))
        return existing

    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(
            f"https://api.github.com/repos/{owner}/{repo}/pulls",
            json={
                "title": title,
                "body": body,
                "head": head_branch,
                "base": base_branch,
                "draft": False,
            },
            headers=_headers(token),
        )
        resp.raise_for_status()
        return resp.json()


def generate_branch_name(scan_id: str) -> str:
    """Generate a unique remediation branch name."""
    short = scan_id[:8]
    return f"vulnfixer/remediation-{short}"


def generate_pr_body(
    scan_id: str,
    findings: List[Dict[str, Any]],
    repair_attempts: List[Dict[str, Any]],
    test_results: Optional[Dict[str, Any]],
    post_scan_results: List[Dict[str, Any]],
    warnings: List[str],
) -> str:
    """Generate a meaningful PR body with advisory info and AI disclosure."""
    lines = [
        "## 🔒 VulnFixer — Automated Dependency Remediation",
        "",
        "> ⚠️ **This PR was generated by AI tooling (VulnFixer).** "
        "Review all changes carefully before merging.",
        "",
        "### Vulnerabilities Addressed",
        "",
    ]
    for f in findings:
        sev = f.get("severity", "UNKNOWN")
        lines.append(
            f"- **{f.get('package_name')}** `{f.get('installed_version')}` → "
            f"`{f.get('fixed_version', 'N/A')}` | "
            f"Severity: {sev} | Advisory: `{f.get('advisory_id', 'N/A')}`"
        )

    lines += ["", "### Repair Attempts", ""]
    for attempt in repair_attempts:
        status = attempt.get("status", "unknown")
        lines.append(f"- Attempt {attempt.get('attempt_number', '?')}: `{status}`")
        if attempt.get("failure_category"):
            lines.append(f"  - Failure category: `{attempt['failure_category']}`")

    if test_results:
        lines += ["", "### Test Results", ""]
        if test_results.get("skipped"):
            lines.append(f"⚠️ Tests were skipped: {test_results.get('skip_reason', 'Unknown')}")
        elif test_results.get("passed"):
            lines.append("✅ Tests passed")
        else:
            lines.append("❌ Tests failed")

    lines += ["", "### Post-Repair Vulnerability Scan", ""]
    if post_scan_results is not None:
        remaining = [r for r in post_scan_results if r.get("advisory_id")]
        if remaining:
            lines.append(f"⚠️ **{len(remaining)} vulnerability/vulnerabilities remain after repair.**")
            for r in remaining:
                lines.append(f"- `{r.get('advisory_id')}` in `{r.get('package_name')}`")
        else:
            lines.append("✅ No vulnerabilities detected after repair.")
    else:
        lines.append("⚠️ Post-repair scan was not completed.")

    if warnings:
        lines += ["", "### Warnings & Limitations", ""]
        for w in warnings:
            lines.append(f"- {w}")

    lines += [
        "",
        "---",
        "*Generated by [VulnFixer](https://github.com) — do not merge without human review.*",
    ]
    return "\n".join(lines)

