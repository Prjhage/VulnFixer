"""OSV.dev scanning service — queries the OSV batch API for vulnerability data."""
from __future__ import annotations

import asyncio
import re
from typing import Any, Dict, List, Optional

import httpx
import structlog
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import get_settings
from app.services.repository_service import (
    parse_package_json,
    parse_package_lock,
    parse_requirements_txt,
)

log = structlog.get_logger(__name__)

SEVERITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "UNKNOWN": 4}


def _normalize_severity(raw: Any) -> Optional[str]:
    """Map OSV severity field to a canonical label."""
    if isinstance(raw, list) and raw:
        raw = raw[0]
    if isinstance(raw, dict):
        sev = raw.get("type") or raw.get("score", "")
    else:
        sev = str(raw) if raw else ""

    sev = str(sev).upper()
    for level in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
        if level in sev:
            return level
    # CVSS numeric score
    try:
        score = float(sev)
        if score >= 9.0:
            return "CRITICAL"
        if score >= 7.0:
            return "HIGH"
        if score >= 4.0:
            return "MEDIUM"
        return "LOW"
    except ValueError:
        return "UNKNOWN"


def _extract_fixed_version(vuln: Dict, ecosystem: str, package_name: str) -> Optional[str]:
    """Find the earliest fixed version from OSV 'fixed' ranges."""
    for affected in vuln.get("affected", []):
        pkg = affected.get("package", {})
        if pkg.get("name", "").lower() != package_name.lower():
            continue
        for r in affected.get("ranges", []):
            for event in r.get("events", []):
                if "fixed" in event:
                    return event["fixed"]
    return None


def _extract_affected_range(vuln: Dict, package_name: str) -> Optional[str]:
    """Build a human-readable affected version range string."""
    parts = []
    for affected in vuln.get("affected", []):
        pkg = affected.get("package", {})
        if pkg.get("name", "").lower() != package_name.lower():
            continue
        for r in affected.get("ranges", []):
            introduced = None
            fixed = None
            for event in r.get("events", []):
                if "introduced" in event:
                    introduced = event["introduced"]
                if "fixed" in event:
                    fixed = event["fixed"]
            if introduced or fixed:
                lo = f">={introduced}" if introduced and introduced != "0" else ""
                hi = f"<{fixed}" if fixed else ""
                parts.append(", ".join(filter(None, [lo, hi])))
    return "; ".join(parts) if parts else None


def _normalize_finding(vuln: Dict, package_name: str, ecosystem: str, installed_version: str, manifest_file: str) -> Dict:
    """Convert a raw OSV vulnerability object to a normalized finding dict."""
    osv_id = vuln.get("id", "UNKNOWN")
    aliases = vuln.get("aliases", [])
    cve = next((a for a in aliases if a.startswith("CVE-")), None)
    advisory_id = cve or osv_id

    severity_raw = vuln.get("database_specific", {}).get("severity") or vuln.get("severity")
    severity = _normalize_severity(severity_raw)

    description = vuln.get("summary") or vuln.get("details", "")
    if len(description) > 1000:
        description = description[:997] + "..."

    return {
        "package_name": package_name,
        "ecosystem": ecosystem,
        "installed_version": installed_version,
        "fixed_version": _extract_fixed_version(vuln, ecosystem, package_name),
        "severity": severity,
        "advisory_id": advisory_id,
        "affected_range": _extract_affected_range(vuln, package_name),
        "description": description,
        "source": "osv",
        "manifest_file": manifest_file,
        "status": "detected",
        "raw_osv_id": osv_id,
    }


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
async def _osv_batch_query(packages: List[Dict], client: httpx.AsyncClient) -> Dict:
    """Call the OSV querybatch endpoint."""
    settings = get_settings()
    url = f"{settings.osv_api_base_url}/querybatch"
    payload = {"queries": packages}
    resp = await client.post(url, json=payload, timeout=30)
    if resp.status_code == 429:
        raise httpx.HTTPStatusError("Rate limited", request=resp.request, response=resp)
    resp.raise_for_status()
    return resp.json()


@retry(stop=stop_after_attempt(3), wait=wait_exponential(), reraise=True)
async def _advisory(client: httpx.AsyncClient, advisory_id: str) -> Dict:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", advisory_id) or advisory_id in {".", ".."}:
        raise ValueError("Invalid OSV identifier")
    response = await client.get(
        f"{get_settings().osv_api_base_url}/vulns/{advisory_id}", timeout=30
    )
    response.raise_for_status()
    data = response.json()
    if data.get("id") != advisory_id or not data.get("affected"):
        raise ValueError("Incomplete OSV advisory")
    return data


async def scan_manifest(
    manifest_path: str,
    ecosystem: str,
    content: str,
    resolved_packages: Optional[List[Dict]] = None,
) -> List[Dict]:
    """
    Scan a single manifest for vulnerabilities using OSV.dev.
    Returns normalized finding dicts.
    """
    packages_to_scan: List[Dict[str, Any]] = []

    if resolved_packages:
        for pkg in resolved_packages:
            if pkg.get("version") and pkg["version"] != "unknown":
                packages_to_scan.append({
                    "package": {"name": pkg["name"], "ecosystem": ecosystem},
                    "version": pkg["version"],
                    "_name": pkg["name"],
                    "_version": pkg["version"],
                })
    elif ecosystem == "PyPI":
        packages = parse_requirements_txt(content)
        lines = [line for line in content.splitlines() if line.strip() and not line.lstrip().startswith("#")]
        if len(packages) != len(lines) or any(not pkg.get("version") for pkg in packages):
            raise ValueError("Only pinned Python requirements are supported")
        for pkg in packages:
            if pkg.get("version"):
                packages_to_scan.append({
                    "package": {"name": pkg["name"], "ecosystem": "PyPI"},
                    "version": pkg["version"],
                    "_name": pkg["name"],
                    "_version": pkg["version"],
                })
    elif ecosystem == "npm":
        for pkg in parse_package_json(content):
            ver = pkg.get("version_spec", "").lstrip("^~>=")
            if re.match(r"^\d+\.\d+", ver):
                packages_to_scan.append({
                    "package": {"name": pkg["name"], "ecosystem": "npm"},
                    "version": ver,
                    "_name": pkg["name"],
                    "_version": ver,
                })

    if not packages_to_scan:
        log.info("scan_manifest_no_resolvable_packages", manifest=manifest_path)
        raise ValueError(f"No resolvable dependencies in {manifest_path}")

    # Build batch query (strip internal _name/_version keys)
    queries = [
        {"package": p["package"], "version": p["version"]}
        for p in packages_to_scan
    ]

    findings: List[Dict] = []
    async with httpx.AsyncClient() as client:
        data = await _osv_batch_query(queries, client)
        results = data.get("results")
        if not isinstance(results, list) or len(results) != len(queries):
            raise ValueError("Incomplete OSV batch response")
        details = {}
        for idx, result in enumerate(results):
            if result.get("next_page_token") or "error" in result:
                raise ValueError("Incomplete OSV results for package")
            vulns = result.get("vulns", [])
            if not isinstance(vulns, list):
                raise ValueError("Invalid OSV result")
            pkg_meta = packages_to_scan[idx] if idx < len(packages_to_scan) else {}
            pkg_name = pkg_meta.get("_name", "unknown")
            pkg_version = pkg_meta.get("_version", "unknown")

            for summary in vulns:
                advisory_id = summary["id"]
                if advisory_id not in details:
                    details[advisory_id] = await _advisory(client, advisory_id)
                vuln = details[advisory_id]
                finding = _normalize_finding(
                    vuln,
                    package_name=pkg_name,
                    ecosystem=ecosystem,
                    installed_version=pkg_version,
                    manifest_file=manifest_path,
                )
                findings.append(finding)
                log.info("finding_detected", pkg=pkg_name, advisory=finding["advisory_id"], severity=finding["severity"])

    return findings


async def scan_all_manifests(manifests: List[Dict]) -> List[Dict]:
    """Scan all discovered manifests in parallel."""
    supported = [m for m in manifests if m["path"] in {"package.json", "package-lock.json", "requirements.txt"}]
    if not supported:
        raise ValueError("No supported manifests to scan")
    tasks = []
    for m in supported:
        path = m["path"]
        ecosystem = m["ecosystem"]
        content = m.get("content") or ""
        # If we have a lockfile, prefer its resolved versions
        resolved = None
        if path == "package-lock.json":
            resolved = parse_package_lock(content)
            if not resolved:
                raise ValueError("Unsupported or empty package lock")
        tasks.append(scan_manifest(path, ecosystem, content, resolved))

    results = await asyncio.gather(*tasks)
    all_findings = [finding for group in results for finding in group]

    # De-duplicate by (package, version, advisory_id)
    seen = set()
    deduped = []
    for f in all_findings:
        key = (f["package_name"], f["installed_version"], f.get("advisory_id"))
        if key not in seen:
            seen.add(key)
            deduped.append(f)

    return deduped

