"""URL and path validation helpers for SSRF/traversal prevention."""
from __future__ import annotations

import ipaddress
import re
import urllib.parse

ALLOWED_GITHUB_HOST = "github.com"

_PRIVATE_RANGES = [
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
]


def validate_github_url(url: str) -> str:
    """Validate and normalise a GitHub repository URL.

    Raises ValueError with a descriptive message on failure.
    """
    if not url or not isinstance(url, str):
        raise ValueError("Repository URL must be a non-empty string.")

    url = url.strip().rstrip("/")

    parsed = urllib.parse.urlparse(url)

    if parsed.scheme not in ("https", "http"):
        raise ValueError(f"URL scheme '{parsed.scheme}' is not allowed. Use https://github.com/...")

    host = parsed.hostname or ""
    if host != ALLOWED_GITHUB_HOST:
        raise ValueError(
            f"Only github.com URLs are supported. Got: '{host}'"
        )

    # Block IP addresses that resolve to private ranges
    try:
        addr = ipaddress.ip_address(host)
        for net in _PRIVATE_RANGES:
            if addr in net:
                raise ValueError("Private/loopback IP addresses are not allowed.")
    except ValueError as exc:
        if "Private" in str(exc) or "loopback" in str(exc):
            raise
        # host is a hostname, not an IP — that's fine

    path = parsed.path.strip("/")
    parts = path.split("/")
    if len(parts) < 2 or not parts[0] or not parts[1]:
        raise ValueError(
            "URL must point to a GitHub repository: https://github.com/{owner}/{repo}"
        )

    owner, repo = parts[0], parts[1]
    if not re.fullmatch(r"[a-zA-Z0-9_.\-]+", owner):
        raise ValueError(f"Invalid GitHub owner name: '{owner}'")
    if not re.fullmatch(r"[a-zA-Z0-9_.\-]+", repo.removesuffix(".git")):
        raise ValueError(f"Invalid GitHub repository name: '{repo}'")

    # Normalise to canonical form
    return f"https://github.com/{owner}/{repo.removesuffix('.git')}"


def safe_subpath(base: str, user_path: str) -> str:
    """Resolve user_path relative to base and raise on traversal attempts."""
    import os
    base_abs = os.path.realpath(base)
    resolved = os.path.realpath(os.path.join(base_abs, user_path))
    if not resolved.startswith(base_abs + os.sep) and resolved != base_abs:
        raise ValueError(f"Path traversal detected: '{user_path}'")
    return resolved
