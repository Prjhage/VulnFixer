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

    severity_raw = vuln.get("severity") or vuln.get("database_specific", {}).get("severity")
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
        for pkg in parse_requirements_txt(content):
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
        return []

    # Build batch query (strip internal _name/_version keys)
    queries = [
        {"package": p["package"], "version": p["version"]}
        for p in packages_to_scan
    ]

    findings: List[Dict] = []
    async with httpx.AsyncClient() as client:
        try:
            data = await _osv_batch_query(queries, client)
        except Exception as exc:
            log.error("osv_batch_query_failed", error=str(exc), manifest=manifest_path)
            return []

        results = data.get("results", [])
        for idx, result in enumerate(results):
            vulns = result.get("vulns", [])
            if not vulns:
                continue
            pkg_meta = packages_to_scan[idx] if idx < len(packages_to_scan) else {}
            pkg_name = pkg_meta.get("_name", "unknown")
            pkg_version = pkg_meta.get("_version", "unknown")

            for vuln in vulns:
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
    tasks = []
    for m in manifests:
        path = m["path"]
        ecosystem = m["ecosystem"]
        content = m.get("content") or ""
        # If we have a lockfile, prefer its resolved versions
        resolved = None
        if path == "package-lock.json":
            resolved = parse_package_lock(content)
        tasks.append(scan_manifest(path, ecosystem, content, resolved))

    results = await asyncio.gather(*tasks, return_exceptions=True)
    all_findings: List[Dict] = []
    for r in results:
        if isinstance(r, Exception):
            log.error("scan_manifest_exception", error=str(r))
        else:
            all_findings.extend(r)

    # De-duplicate by (package, version, advisory_id)
    seen = set()
    deduped = []
    for f in all_findings:
        key = (f["package_name"], f["installed_version"], f.get("advisory_id"))
        if key not in seen:
            seen.add(key)
            deduped.append(f)

    return deduped
