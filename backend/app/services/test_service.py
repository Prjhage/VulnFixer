"""Test runner service — discovers and runs project tests in a workspace."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, Optional

import structlog

from app.services.sandbox_service import run_command_in_workspace

log = structlog.get_logger(__name__)


def _detect_test_command(workspace_path: str) -> Optional[list]:
    """Auto-detect the appropriate test command for the repository."""
    # A test/ directory is also a common Node convention.
    pkg = Path(workspace_path) / "package.json"
    if pkg.is_file():
        import json
        scripts = json.loads(pkg.read_text(encoding="utf-8")).get("scripts", {})
        if scripts.get("test"):
            return ["npm", "test"]
        return None

    # Python projects
    if any(os.path.exists(os.path.join(workspace_path, f)) for f in ["pytest.ini", "setup.cfg", "pyproject.toml"]):
        return ["python", "-m", "pytest", "--tb=short", "-q"]
    if os.path.exists(os.path.join(workspace_path, "tests")):
        return ["python", "-m", "pytest", "--tb=short", "-q"]
    if os.path.exists(os.path.join(workspace_path, "test")):
        return ["python", "-m", "pytest", "--tb=short", "-q"]

    return None


async def run_tests(workspace_path: str, custom_command: Optional[list] = None) -> Dict[str, Any]:
    """
    Run tests in the workspace. Returns a structured result dict.

    Never treats a missing test infrastructure as success.
    """
    cmd = custom_command or _detect_test_command(workspace_path)

    if not cmd:
        return {
            "ran": False,
            "skipped": True,
            "skip_reason": "No test framework detected. Install pytest or add a test script.",
            "returncode": None,
            "stdout": "",
            "stderr": "",
            "passed": False,
        }

    log.info("running_tests", command=cmd, workspace=workspace_path)
    if cmd == ["npm", "test"]:
        cmd = ["sh", "-ec", "npm ci --offline --ignore-scripts && npm test"]
    elif cmd[0] == "python" and (Path(workspace_path) / "requirements.txt").is_file():
        cmd = ["sh", "-ec", "python -m pip install --no-index --find-links=/wheels --target=/tmp/deps -r requirements.txt && PYTHONPATH=/tmp/deps python -m pytest --tb=short -q"]
    rc, stdout, stderr = await run_command_in_workspace(workspace_path, cmd, timeout=180)

    passed = rc == 0
    if rc == 124:
        # Timeout
        return {
            "ran": True,
            "skipped": False,
            "returncode": 124,
            "stdout": stdout,
            "stderr": stderr,
            "passed": False,
            "error": "Tests timed out",
        }
    if rc == 127:
        return {
            "ran": False,
            "skipped": True,
            "skip_reason": stderr or "Test executable not found",
            "returncode": 127,
            "stdout": stdout,
            "stderr": stderr,
            "passed": False,
        }

    return {
        "ran": True,
        "skipped": False,
        "returncode": rc,
        "stdout": stdout,
        "stderr": stderr,
        "passed": passed,
    }

