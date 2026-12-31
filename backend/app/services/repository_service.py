"""Repository inspection and manifest discovery service."""
from __future__ import annotations

import re
import urllib.parse
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import httpx
import structlog

from app.core.config import get_settings

log = structlog.get_logger(__name__)

MANIFEST_FILES = [
    "package.json",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "requirements.txt",
    "requirements.in",
    "Pipfile",
    "Pipfile.lock",
    "pyproject.toml",
    "poetry.lock",
    "setup.py",
    "setup.cfg",
]

ECOSYSTEM_MAP = {
    "package.json": "npm",
    "package-lock.json": "npm",
    "yarn.lock": "npm",
    "pnpm-lock.yaml": "npm",
    "requirements.txt": "PyPI",
    "requirements.in": "PyPI",
    "Pipfile": "PyPI",
    "Pipfile.lock": "PyPI",
    "pyproject.toml": "PyPI",
    "poetry.lock": "PyPI",
    "setup.py": "PyPI",
    "setup.cfg": "PyPI",
}


def parse_owner_repo(url: str) -> Tuple[str, str]:
    """Extract owner and repo name from a GitHub URL."""
    path = urllib.parse.urlparse(url).path.strip("/").removesuffix(".git")
    parts = path.split("/")
    if len(parts) < 2:
        raise ValueError(f"Cannot parse owner/repo from URL: {url}")
    return parts[0], parts[1]


async def get_default_branch(owner: str, repo: str, token: Optional[str] = None) -> str:
    """Fetch default branch from GitHub API."""
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = f"https://api.github.com/repos/{owner}/{repo}"
    async with httpx.AsyncClient(timeout=15) as client:
        try:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            return resp.json().get("default_branch", "main")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise ValueError(f"Repository {owner}/{repo} not found or not accessible.")
            raise
        except Exception as exc:
            log.warning("get_default_branch_failed", error=str(exc))
            return "main"


async def get_commit_sha(owner: str, repo: str, branch: str, token: Optional[str] = None) -> Optional[str]:
    """Fetch current HEAD commit SHA for a branch."""
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = f"https://api.github.com/repos/{owner}/{repo}/commits/{branch}"
    async with httpx.AsyncClient(timeout=15) as client:
        try:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            return resp.json().get("sha")
        except Exception as exc:
            log.warning("get_commit_sha_failed", error=str(exc))
            return None


async def discover_manifests(owner: str, repo: str, branch: str = "main", token: Optional[str] = None) -> List[Dict]:
    """
    Scan the top-level of a GitHub repo for known manifest files.
    Returns list of {path, ecosystem, content} dicts.
    """
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    url = f"https://api.github.com/repos/{owner}/{repo}/git/trees/{branch}"
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            tree = resp.json().get("tree", [])
        except Exception as exc:
            log.error("discover_manifests_tree_failed", error=str(exc))
            return []

    found = []
    for item in tree:
        fname = item.get("path", "")
        if item.get("type") == "blob" and fname in MANIFEST_FILES:
            ecosystem = ECOSYSTEM_MAP.get(fname, "unknown")
            content = await _fetch_file_content(owner, repo, fname, branch, token)
            if content is None:
                raise RuntimeError(f"Could not read {fname}")
            found.append({
                "path": fname,
                "ecosystem": ecosystem,
                "content": content,
                "sha": item.get("sha"),
            })
            log.info("manifest_found", file=fname, ecosystem=ecosystem)

    return found


async def _fetch_file_content(owner: str, repo: str, path: str, branch: str, token: Optional[str] = None) -> Optional[str]:
    """Fetch raw file content from GitHub."""
    raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    async with httpx.AsyncClient(timeout=20) as client:
        try:
            resp = await client.get(raw_url, headers=headers)
            if resp.status_code == 200:
                return resp.text
        except Exception as exc:
            log.warning("fetch_file_content_failed", path=path, error=str(exc))
    return None


def parse_requirements_txt(content: str) -> List[Dict[str, str]]:
    """Parse requirements.txt into list of {name, version, specifier} dicts."""
    packages = []
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        # Handle extras and environment markers
        line = re.split(r"\s*;\s*", line)[0]
        match = re.match(r"^([A-Za-z0-9_.\-\[\]]+)\s*([=<>!~^]+.*)?$", line)
        if match:
            name = match.group(1).split("[")[0]  # strip extras
            specifier = (match.group(2) or "").strip()
            # Extract pinned version
            version = None
            if specifier:
                ver_match = re.match(r"==\s*([\w.\-]+)", specifier)
                if ver_match:
                    version = ver_match.group(1)
            packages.append({"name": name, "specifier": specifier, "version": version})
    return packages


def parse_package_json(content: str) -> List[Dict[str, str]]:
    """Extract dependencies from package.json."""
    import json
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return []
    packages = []
    for section in ("dependencies", "devDependencies", "peerDependencies"):
        for name, ver in data.get(section, {}).items():
            packages.append({"name": name, "version_spec": ver, "section": section})
    return packages


def parse_package_lock(content: str) -> List[Dict[str, str]]:
    """Extract resolved package versions from package-lock.json v2/v3."""
    import json
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return []
    packages = []
    # v2/v3 format
    for pkg_path, info in data.get("packages", {}).items():
        if not pkg_path:  # skip root
            continue
        name = info.get("name") or pkg_path.rsplit("node_modules/", 1)[-1]
        version = info.get("version", "unknown")
        packages.append({"name": name, "version": version})
    # v1 format fallback
    if not packages:
        for name, info in data.get("dependencies", {}).items():
            packages.append({"name": name, "version": info.get("version", "unknown")})
    return packages

