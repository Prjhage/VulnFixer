# Validated remediation (experimental)

Only use with trusted local projects. Bind the API to localhost. This is a single-reviewer prototype, not a multi-user service.

- Set API_KEY in the backend environment to a strong random reviewer key. Enter it in the review panel or use the X-API-Key header. Never put the key in Vite configuration. Set GITHUB_TOKEN before approving a PR.
- Select one direct dependency per repair. Start a fresh scan if the base commit changes. Only tracked root manifests can be published. The database retains reviewed file contents, so keep it private.
- A local Docker daemon and VULNFIXER_RUNNER_IMAGE are required for tests. Supply a trusted local Linux image with sh, cp, a non-root compatible toolchain, pytest and offline wheels at /wheels for Python, or npm with a prepopulated offline cache for Node. The runner cannot pull packages or images. npm ci requires a matching lockfile. Automatic lockfile regeneration is not supported.
- Scan coverage is limited to pinned requirements.txt, package.json version hints and supported package-lock.json files. Other manifests and unresolved dependencies may not be covered. Do not treat an empty report as a security guarantee.
- Run from backend with python -m pytest tests -q --asyncio-mode=auto. GitHub publishing, OSV responses and Docker invocation are mocked in regression tests. Verify the complete flow on a disposable test repository before deployment.
