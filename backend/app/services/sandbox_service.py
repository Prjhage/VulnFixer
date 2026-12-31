"""Run package managers and tests in disposable offline containers."""
from __future__ import annotations

import asyncio
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import structlog

from app.core.config import get_settings
from app.core.security import safe_subpath

log = structlog.get_logger(__name__)

# Allowed executable names (not arbitrary shell commands)
ALLOWED_COMMANDS = {
    "pip", "pip3", "python", "python3",
    "npm", "npx", "node",
    "yarn", "pnpm",
    "pytest", "python3",
    "git", "diff", "sh",
}

# Patterns that indicate secret values in env / args
_SECRET_PATTERNS = [
    re.compile(r"(token|key|secret|password|passwd|auth|api_key)\s*=\s*\S+", re.IGNORECASE),
    re.compile(r"Bearer\s+\S+", re.IGNORECASE),
    re.compile(r"ghp_[a-zA-Z0-9]{36}"),
]


def redact_secrets(text: str) -> str:
    """Remove secret-like strings from log output."""
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    return text


def create_workspace(base_dir: str) -> str:
    """Create an isolated temporary directory for a repair run."""
    os.makedirs(base_dir, exist_ok=True)
    ws_id = str(uuid.uuid4())[:8]
    ws_path = os.path.join(base_dir, f"workspace_{ws_id}")
    os.makedirs(ws_path, exist_ok=True)
    log.info("workspace_created", path=ws_path)
    return ws_path


def cleanup_workspace(workspace_path: str) -> None:
    """Remove workspace directory and all contents."""
    try:
        if workspace_path and os.path.exists(workspace_path):
            shutil.rmtree(workspace_path, ignore_errors=True)
            log.info("workspace_cleaned", path=workspace_path)
    except Exception as exc:
        log.warning("workspace_cleanup_failed", path=workspace_path, error=str(exc))


async def run_command_in_workspace(
    workspace_path: str,
    command: List[str],
    timeout: Optional[int] = None,
    env_extra: Optional[Dict[str, str]] = None,
) -> Tuple[int, str, str]:
    """
    Run a command inside a workspace directory.

    Returns (returncode, stdout, stderr).
    Raises ValueError for disallowed commands or path violations.
    """
    settings = get_settings()
    timeout = timeout or settings.sandbox_timeout_seconds

    if not command:
        raise ValueError("Command must be non-empty.")

    exe = os.path.basename(command[0]).split(".")[0]  # strip .exe on windows
    if exe not in ALLOWED_COMMANDS:
        raise ValueError(f"Command '{exe}' is not in the allowed list: {sorted(ALLOWED_COMMANDS)}")

    # Resolve workspace to catch traversal
    ws_real = os.path.realpath(workspace_path)
    if not os.path.isdir(ws_real):
        raise ValueError(f"Workspace path does not exist: {workspace_path}")

    image = os.getenv("VULNFIXER_RUNNER_IMAGE")
    if not image or image.startswith("-"):
        raise RuntimeError("Set VULNFIXER_RUNNER_IMAGE to a trusted offline runner image")
    if env_extra:
        raise ValueError("Host environment overrides are not supported")
    name = "vf-" + uuid.uuid4().hex
    # Copy into writable ephemeral storage. Never expose the clone's git config.
    command = [
        "docker", "run", "--rm", "--pull=never", "--name", name,
        "--network=none", "--read-only", "--cap-drop=ALL",
        "--security-opt=no-new-privileges", "--user=65534:65534",
        "--cpus=1", "--memory=1g", "--pids-limit=128",
        "--tmpfs=/tmp:rw,size=768m,mode=1777", "--env=HOME=/tmp",
        "--mount", f"type=bind,src={ws_real},dst=/source,readonly",
        "--tmpfs=/source/.git:ro,size=1m", "--entrypoint=/bin/sh", image,
        "-ec", 'mkdir /tmp/project && cp -R /source/. /tmp/project/ && cd /tmp/project && exec "$@"',
        "runner", *command,
    ]

    log.info("sandbox_run", command=redact_secrets(shlex.join(command)), workspace=ws_real)

    try:
        proc = await asyncio.create_subprocess_exec(
            *command,
            cwd=ws_real,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,

        )
        stdout_bytes, stderr_bytes = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        stdout = redact_secrets(stdout_bytes.decode("utf-8", errors="replace"))
        stderr = redact_secrets(stderr_bytes.decode("utf-8", errors="replace"))
        rc = proc.returncode or 0
        log.info("sandbox_done", returncode=rc)
        return rc, stdout, stderr
    except asyncio.TimeoutError:
        try:
            proc.kill()
            await proc.wait()
            stop = await asyncio.create_subprocess_exec("docker", "rm", "-f", name)
            await stop.wait()
        except Exception:
            pass
        log.warning("sandbox_timeout", command=command[0], timeout=timeout)
        return 124, "", f"Command timed out after {timeout}s"
    except FileNotFoundError:
        return 127, "", f"Executable not found: {command[0]}"


async def clone_repository(repo_url: str, workspace_path: str, token: Optional[str] = None) -> Tuple[int, str, str]:
    """Clone a GitHub repository into the workspace."""
    if token:
        # Embed token in URL — never log the URL with token
        parsed = repo_url.replace("https://", f"https://x-access-token:{token}@")
        clone_url = parsed
    else:
        clone_url = repo_url

    cmd = ["git", "clone", "--depth=1", clone_url, workspace_path]
    # Use basic subprocess (not workspace runner) since workspace doesn't exist yet
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
        )
        stdout = redact_secrets(result.stdout)
        stderr = redact_secrets(result.stderr)
        return result.returncode, stdout, stderr
    except subprocess.TimeoutExpired:
        return 124, "", "Clone timed out after 120s"
    except FileNotFoundError:
        return 127, "", "git executable not found. Please install Git."


def capture_diff(workspace_path: str) -> str:
    """Capture git diff of all staged/unstaged changes in workspace."""
    try:
        result = subprocess.run(
            ["git", "diff", "HEAD"],
            cwd=workspace_path,
            capture_output=True,
            text=True,
            timeout=30,
        )
        diff = result.stdout
        if not diff:
            result2 = subprocess.run(
                ["git", "diff"],
                cwd=workspace_path,
                capture_output=True,
                text=True,
                timeout=30,
            )
            diff = result2.stdout
        return diff
    except Exception as exc:
        log.warning("capture_diff_failed", error=str(exc))
        return ""


def list_changed_files(workspace_path: str) -> List[str]:
    """List files changed relative to HEAD."""
    try:
        result = subprocess.run(
            ["git", "diff", "--name-only", "HEAD"],
            cwd=workspace_path,
            capture_output=True,
            text=True,
            timeout=30,
        )
        files = [f.strip() for f in result.stdout.splitlines() if f.strip()]
        if not files:
            result2 = subprocess.run(
                ["git", "diff", "--name-only"],
                cwd=workspace_path,
                capture_output=True,
                text=True,
                timeout=30,
            )
            files = [f.strip() for f in result2.stdout.splitlines() if f.strip()]
        return files
    except Exception:
        return []

