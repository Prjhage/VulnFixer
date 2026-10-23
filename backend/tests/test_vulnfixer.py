"""Backend test suite — unit and integration tests for VulnFixer."""
from __future__ import annotations

import json
import os
import sys
import pytest
import pytest_asyncio
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test_vulnfixer.db")
os.environ.setdefault("ENVIRONMENT", "test")


# ─── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest_asyncio.fixture(scope="function")
async def test_db():
    """In-memory SQLite database for tests."""
    from app.db.database import Base, engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def client(test_db):
    """Test HTTP client."""
    from httpx import AsyncClient, ASGITransport
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


# ─── Test: URL validation ──────────────────────────────────────────────────────

class TestURLValidation:
    def test_valid_github_url(self):
        from app.core.security import validate_github_url
        result = validate_github_url("https://github.com/owner/repo")
        assert result == "https://github.com/owner/repo"

    def test_strips_git_suffix(self):
        from app.core.security import validate_github_url
        result = validate_github_url("https://github.com/owner/repo.git")
        assert result == "https://github.com/owner/repo"

    def test_rejects_non_github(self):
        from app.core.security import validate_github_url
        with pytest.raises(ValueError, match="github.com"):
            validate_github_url("https://gitlab.com/owner/repo")

    def test_rejects_local_path(self):
        from app.core.security import validate_github_url
        with pytest.raises(ValueError):
            validate_github_url("file:///etc/passwd")

    def test_rejects_ftp(self):
        from app.core.security import validate_github_url
        with pytest.raises(ValueError):
            validate_github_url("ftp://github.com/owner/repo")

    def test_rejects_missing_owner(self):
        from app.core.security import validate_github_url
        with pytest.raises(ValueError):
            validate_github_url("https://github.com/")

    def test_rejects_invalid_owner_chars(self):
        from app.core.security import validate_github_url
        with pytest.raises(ValueError):
            validate_github_url("https://github.com/<script>/repo")


# ─── Test: Path traversal ─────────────────────────────────────────────────────

class TestPathTraversal:
    def test_safe_subpath_valid(self, tmp_path):
        from app.core.security import safe_subpath
        result = safe_subpath(str(tmp_path), "subdir/file.txt")
        assert result.startswith(str(tmp_path))

    def test_safe_subpath_traversal_blocked(self, tmp_path):
        from app.core.security import safe_subpath
        with pytest.raises(ValueError, match="traversal"):
            safe_subpath(str(tmp_path), "../../etc/passwd")


# ─── Test: OSV normalization ───────────────────────────────────────────────────

class TestOSVNormalization:
    def test_severity_critical(self):
        from app.services.scanner_service import _normalize_severity
        assert _normalize_severity("CRITICAL") == "CRITICAL"

    def test_severity_from_score(self):
        from app.services.scanner_service import _normalize_severity
        assert _normalize_severity(9.5) == "CRITICAL"
        assert _normalize_severity(7.0) == "HIGH"
        assert _normalize_severity(5.0) == "MEDIUM"
        assert _normalize_severity(2.0) == "LOW"

    def test_severity_unknown(self):
        from app.services.scanner_service import _normalize_severity
        assert _normalize_severity("") == "UNKNOWN"
        assert _normalize_severity(None) == "UNKNOWN"

    def test_extract_fixed_version(self):
        from app.services.scanner_service import _extract_fixed_version
        vuln = {
            "affected": [{
                "package": {"name": "requests", "ecosystem": "PyPI"},
                "ranges": [{"type": "ECOSYSTEM", "events": [
                    {"introduced": "2.0.0"},
                    {"fixed": "2.28.0"},
                ]}],
            }]
        }
        result = _extract_fixed_version(vuln, "PyPI", "requests")
        assert result == "2.28.0"

    def test_no_fixed_version_returns_none(self):
        from app.services.scanner_service import _extract_fixed_version
        vuln = {"affected": [{"package": {"name": "pkg"}, "ranges": []}]}
        assert _extract_fixed_version(vuln, "PyPI", "pkg") is None


# ─── Test: Manifest parsing ────────────────────────────────────────────────────

class TestManifestParsing:
    def test_parse_requirements_txt(self):
        from app.services.repository_service import parse_requirements_txt
        content = """
requests==2.27.1
flask>=2.0
# comment
Django==3.2.0
"""
        packages = parse_requirements_txt(content)
        names = [p["name"] for p in packages]
        assert "requests" in names
        assert "Django" in names
        pinned = {p["name"]: p["version"] for p in packages if p["version"]}
        assert pinned["requests"] == "2.27.1"
        assert pinned["Django"] == "3.2.0"

    def test_parse_requirements_txt_empty(self):
        from app.services.repository_service import parse_requirements_txt
        assert parse_requirements_txt("") == []
        assert parse_requirements_txt("# only comments\n") == []

    def test_parse_package_json(self):
        from app.services.repository_service import parse_package_json
        content = json.dumps({
            "dependencies": {"lodash": "4.17.20"},
            "devDependencies": {"jest": "^28.0.0"},
        })
        packages = parse_package_json(content)
        names = [p["name"] for p in packages]
        assert "lodash" in names
        assert "jest" in names

    def test_parse_package_json_malformed(self):
        from app.services.repository_service import parse_package_json
        assert parse_package_json("not json{{{") == []


# ─── Test: Secret redaction ────────────────────────────────────────────────────

class TestSecretRedaction:
    def test_token_redacted(self):
        from app.services.sandbox_service import redact_secrets
        text = "Authorization: Bearer ghp_abc123def456ghi789jkl012mno345pqr678"
        result = redact_secrets(text)
        assert "ghp_" not in result
        assert "[REDACTED]" in result

    def test_api_key_redacted(self):
        from app.services.sandbox_service import redact_secrets
        text = "api_key=sk-secret123456789"
        result = redact_secrets(text)
        assert "sk-secret" not in result

    def test_normal_text_unchanged(self):
        from app.services.sandbox_service import redact_secrets
        text = "pip install requests==2.28.0"
        assert redact_secrets(text) == text


# ─── Test: Failure classification ─────────────────────────────────────────────

class TestFailureClassification:
    def test_dep_resolution(self):
        from app.services.repair_service import classify_failure
        assert classify_failure("", "could not find a version that satisfies") == "dependency_resolution"

    def test_removed_api(self):
        from app.services.repair_service import classify_failure
        assert classify_failure("", "ImportError: cannot import name 'foo'") == "removed_api"

    def test_test_regression(self):
        from app.services.repair_service import classify_failure
        assert classify_failure("", "FAILED tests/test_api.py::test_get") == "test_regression"

    def test_environment(self):
        from app.services.repair_service import classify_failure
        assert classify_failure("", "command not found: pytest") == "environment_failure"


# ─── Test: Repair version pinning ─────────────────────────────────────────────

class TestRepairVersionPinning:
    def test_pin_requirements_txt_existing(self):
        from app.services.repair_service import _pin_requirements_txt
        content = "requests==2.27.1\nflask==2.0.0\n"
        result = _pin_requirements_txt(content, "requests", "2.28.2")
        assert "requests==2.28.2" in result
        assert "flask==2.0.0" in result

    def test_pin_requirements_txt_adds_if_missing(self):
        from app.services.repair_service import _pin_requirements_txt
        content = "flask==2.0.0\n"
        result = _pin_requirements_txt(content, "requests", "2.28.2")
        assert "requests==2.28.2" in result

    def test_pin_package_json(self):
        from app.services.repair_service import _pin_package_json
        content = json.dumps({"dependencies": {"lodash": "^4.17.15"}})
        result = _pin_package_json(content, "lodash", "4.17.21")
        data = json.loads(result)
        assert data["dependencies"]["lodash"] == "4.17.21"

    def test_pin_package_json_not_found(self):
        from app.services.repair_service import _pin_package_json
        content = json.dumps({"dependencies": {"express": "4.17.1"}})
        # Should not crash if package not found
        result = _pin_package_json(content, "nonexistent", "1.0.0")
        assert json.loads(result)["dependencies"]["express"] == "4.17.1"


# ─── Test: Max retry enforcement ──────────────────────────────────────────────

class TestRetryEnforcement:
    def test_route_stops_at_max_attempts(self):
        from app.agents.routing import route_after_evaluate
        state = {
            "repair_succeeded": False,
            "attempt_count": 3,
            "max_attempts": 3,
        }
        assert route_after_evaluate(state) == "prepare_review"

    def test_route_continues_before_max(self):
        from app.agents.routing import route_after_evaluate
        state = {
            "repair_succeeded": False,
            "attempt_count": 1,
            "max_attempts": 3,
        }
        assert route_after_evaluate(state) == "analyze_failure"

    def test_route_succeeds(self):
        from app.agents.routing import route_after_evaluate
        state = {"repair_succeeded": True, "attempt_count": 1, "max_attempts": 3}
        assert route_after_evaluate(state) == "prepare_review"


# ─── Test: Approval gate ──────────────────────────────────────────────────────

class TestApprovalGate:
    def test_rejected_approval_goes_to_report(self):
        from app.agents.routing import route_after_approval
        assert route_after_approval({"approval_status": "rejected"}) == "finalize_report"

    def test_pending_approval_goes_to_report(self):
        from app.agents.routing import route_after_approval
        assert route_after_approval({"approval_status": "pending"}) == "finalize_report"

    def test_approved_goes_to_pr(self):
        from app.agents.routing import route_after_approval
        assert route_after_approval({"approval_status": "approved"}) == "create_pull_request"

    @pytest.mark.asyncio
    async def test_pr_creation_blocked_without_approval(self, test_db):
        """create_pull_request node must reject non-approved state."""
        from app.agents.nodes import create_pull_request as pr_node
        state = {
            "scan_id": "test-scan-id",
            "approval_status": "pending",
            "errors": [],
            "warnings": [],
        }
        result = await pr_node(state)
        assert any("blocked" in e.lower() or "not been explicitly" in e.lower()
                   for e in result.get("errors", []))


# ─── Test: No findings → clean report ────────────────────────────────────────

class TestNoFindings:
    def test_empty_findings_routes_to_report(self):
        from app.agents.routing import route_after_findings
        state = {"findings": [], "selected_finding_ids": [], "skip_to_report": False}
        assert route_after_findings(state) == "finalize_report"

    def test_skip_to_report_flag(self):
        from app.agents.routing import route_after_findings
        state = {"findings": [{"id": "1"}], "selected_finding_ids": ["1"], "skip_to_report": True}
        assert route_after_findings(state) == "finalize_report"


# ─── Test: API health endpoint ────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_health_endpoint(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert "status" in data
    assert data["database"] == "ok"


# ─── Test: API validation ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_invalid_repo_url_rejected(client):
    resp = await client.post("/api/repositories", json={"url": "https://gitlab.com/owner/repo"})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_local_path_rejected(client):
    resp = await client.post("/api/repositories", json={"url": "file:///etc/passwd"})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_scan_not_found(client):
    resp = await client.get("/api/scans/nonexistent-id")
    assert resp.status_code == 404
