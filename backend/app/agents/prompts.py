"""LLM prompt templates for VulnFixer agent nodes."""
from __future__ import annotations

REPAIR_PLAN_PROMPT = """\
You are a dependency security engineer. Given a known vulnerability in a dependency,
produce a narrowly-scoped repair plan.

Vulnerability:
- Package: {package_name}
- Ecosystem: {ecosystem}
- Installed version: {installed_version}
- Fixed version: {fixed_version}
- Advisory: {advisory_id}
- Description: {description}

Manifest file: {manifest_file}

Instructions:
- Propose ONLY the minimum version bump needed to resolve this advisory.
- Do NOT upgrade unrelated packages.
- If no compatible fixed version exists, say so explicitly.
- Output a JSON object with keys: "action" (upgrade|no_fix), "package", "from_version", "to_version", "rationale".
- Keep rationale under 150 words.

JSON only, no prose outside the JSON block.
"""

FAILURE_ANALYSIS_PROMPT = """\
You are a dependency repair engineer. A previous fix attempt failed.

Failed attempt details:
- Package: {package_name}
- Attempted upgrade: {installed_version} -> {fixed_version}
- Failure category: {failure_category}
- Failure logs (truncated to 2000 chars):
{failure_logs}

Relevant source files:
{relevant_files}

Task:
- Analyze the failure and propose a minimal corrective patch.
- Output a unified diff patch (starting with --- and +++ lines) that addresses only this failure.
- If no fix is possible, output: {{"action": "cannot_fix", "reason": "<explanation>"}}
- Do NOT introduce unrelated changes.
- Do NOT guess — base your patch only on the logs and files provided.

Output the patch or the JSON object. Nothing else.
"""
