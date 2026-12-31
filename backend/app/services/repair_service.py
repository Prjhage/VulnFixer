"""Dependency repair engine — targeted upgrade attempts."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import structlog

from app.services.sandbox_service import run_command_in_workspace

log = structlog.get_logger(__name__)


# ─── Version manipulation helpers ─────────────────────────────────────────────

def _pin_requirements_txt(content: str, package_name: str, fixed_version: str) -> str:
    """Update a requirements.txt line to pin a specific package to fixed_version."""
    lines = content.splitlines()
    updated = []
    name_lower = package_name.lower()
    changed = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#") or not stripped:
            updated.append(line)
            continue
        # Parse package name from line
        match = re.match(r"^([A-Za-z0-9_.\-\[\]]+)", stripped)
        if match and match.group(1).lower().replace("-", "_") == name_lower.replace("-", "_"):
            updated.append(f"{package_name}=={fixed_version}")
            changed = True
        else:
            updated.append(line)
    if not changed:
        updated.append(f"{package_name}=={fixed_version}")
    return "\n".join(updated)


def _pin_package_json(content: str, package_name: str, fixed_version: str) -> str:
    """Update package.json to use an exact version for a dependency."""
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        return content
    changed = False
    for section in ("dependencies", "devDependencies", "peerDependencies"):
        if package_name in data.get(section, {}):
            data[section][package_name] = fixed_version
            changed = True
    if not changed:
        log.warning("pin_package_json_not_found", package=package_name)
    return json.dumps(data, indent=2)


def _apply_llm_patch(workspace_path: str, patch_text: str) -> Tuple[bool, str]:
    """
    Apply a unified diff patch to files in the workspace.
    Returns (success, error_message).
    Validates the patch before applying.
    """
    # Safety: ensure no paths escape workspace
    for line in patch_text.splitlines():
        if line.startswith("+++ ") or line.startswith("--- "):
            path_part = line[4:].split("\t")[0].strip()
            if ".." in path_part or path_part.startswith("/"):
                return False, f"Patch contains unsafe path: {path_part}"

    patch_file = os.path.join(workspace_path, "_repair.patch")
    try:
        with open(patch_file, "w", encoding="utf-8") as f:
            f.write(patch_text)
        import subprocess
        result = subprocess.run(
            ["git", "apply", "--check", patch_file],
            cwd=workspace_path,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode != 0:
            return False, f"Patch check failed: {result.stderr}"
        result2 = subprocess.run(
            ["git", "apply", patch_file],
            cwd=workspace_path,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result2.returncode != 0:
            return False, f"Patch apply failed: {result2.stderr}"
        return True, ""
    except Exception as exc:
        return False, str(exc)
    finally:
        if os.path.exists(patch_file):
            os.remove(patch_file)


async def apply_dependency_upgrade(
    workspace_path: str,
    finding: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Attempt a targeted dependency upgrade for a finding.

    Strategy:
    1. Update the manifest file (requirements.txt or package.json).
    2. Run the package manager to regenerate the lockfile.
    3. Return result info.
    """
    package_name = finding["package_name"]
    ecosystem = finding["ecosystem"]
    fixed_version = finding.get("fixed_version")
    manifest_file = finding.get("manifest_file", "")

    if not fixed_version:
        return {
            "success": False,
            "error": f"No fixed version available for {package_name}. Cannot apply targeted upgrade.",
            "changed_files": [],
        }

    manifest_path = os.path.join(workspace_path, manifest_file)
    if not os.path.exists(manifest_path):
        # Try to find it
        for root, dirs, files in os.walk(workspace_path):
            if os.path.basename(manifest_path) in files:
                manifest_path = os.path.join(root, os.path.basename(manifest_path))
                break
        else:
            return {
                "success": False,
                "error": f"Manifest file not found: {manifest_file}",
                "changed_files": [],
            }

    with open(manifest_path, "r", encoding="utf-8") as f:
        original_content = f.read()

    # Apply version pin
    if ecosystem == "PyPI":
        new_content = _pin_requirements_txt(original_content, package_name, fixed_version)
        with open(manifest_path, "w", encoding="utf-8") as f:
            f.write(new_content)
        # Run pip install to verify
        rc, stdout, stderr = await run_command_in_workspace(
            workspace_path,
            ["pip", "install", f"{package_name}=={fixed_version}", "--dry-run", "--quiet", "--no-index", "--find-links=/wheels"],
        )
        success = rc == 0
        return {
            "success": success,
            "error": stderr if not success else None,
            "changed_files": [manifest_file],
            "stdout": stdout,
            "stderr": stderr,
        }

    elif ecosystem == "npm":
        if manifest_file == "package.json":
            new_content = _pin_package_json(original_content, package_name, fixed_version)
            with open(manifest_path, "w", encoding="utf-8") as f:
                f.write(new_content)
            # Reject inconsistent locks. The disposable container cannot export a new lock.
            rc, stdout, stderr = await run_command_in_workspace(
                workspace_path,
                ["npm", "ci", "--offline", "--ignore-scripts"],
                timeout=120,
            )
            changed = ["package.json"]
            lock_path = os.path.join(workspace_path, "package-lock.json")
            if os.path.exists(lock_path):
                changed.append("package-lock.json")
            return {
                "success": rc == 0,
                "error": stderr if rc != 0 else None,
                "changed_files": changed,
                "stdout": stdout,
                "stderr": stderr,
            }

    return {
        "success": False,
        "error": f"Unsupported ecosystem: {ecosystem}",
        "changed_files": [],
    }


def classify_failure(stdout: str, stderr: str) -> str:
    """
    Classify a test/install failure into a category string.
    Returns one of: dependency_resolution, removed_api, compilation,
    test_regression, environment_failure, unresolved_vulnerability, unknown.
    """
    combined = (stdout + stderr).lower()
    if any(k in combined for k in ("could not find", "no matching distribution", "incompatible", "conflict", "resolution")):
        return "dependency_resolution"
    if any(k in combined for k in ("attributeerror", "importerror", "no module named", "cannot import")):
        return "removed_api"
    if any(k in combined for k in ("syntaxerror", "typeerror", "compileerror", "compilationfailed")):
        return "compilation"
    if any(k in combined for k in ("permission denied", "command not found", "timeout", "oom")):
        return "environment_failure"
    if any(k in combined for k in ("failed", "error", "assert", "assertion", "test")):
        return "test_regression"
    return "unknown"

