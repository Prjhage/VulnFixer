# VulnFixer 🛡️
### AI-Powered Dependency Vulnerability Remediation Platform

VulnFixer is an end-to-end autonomous dependency security platform powered by **LangGraph**, **FastAPI**, **OSV.dev**, **Model Context Protocol (MCP)**, and a modern **React.js (JavaScript + JSX)** frontend.

It continuously inspects package manifests (`requirements.txt`, `package.json`), queries live vulnerability advisories via the OSV.dev API, creates isolated workspace environments, applies targeted semver upgrades, executes validation test suites, and enforces a **zero-trust Human-In-The-Loop approval gate** before publishing GitHub pull requests.

---

## 🌟 Key Features

- **Autonomous Multi-Agent Workflow**: Built with **LangGraph StateGraph** featuring cyclic retry bounds, deterministic loop-breaking (max 3 attempts), and automated failure classification (removed APIs, dependency conflicts, syntax regressions).
- **Zero-Trust Human Approval Gate**: The LLM agent is strictly forbidden from directly opening pull requests. Pull requests are gated by a database-backed human approval step where a security analyst inspects proposed unified diffs and test results.
- **MCP Server Interfaces**:
  - `github_server.py`: Enforces authorization checks prior to any branch creation or pull request creation.
  - `sandbox_server.py`: Provides isolated workspace creation, unified patch application, dry-run dependency checks, and security verification.
- **Enterprise Security Guardrails**:
  - **Path Traversal Defense**: Prevents directory traversal attacks (`../`) in manifests and patch files.
  - **Secret Redaction**: Masks GitHub tokens, bearer credentials, and API keys across all audit logs and real-time SSE telemetry streams.
  - **Safe Semver Pinning**: Pins exact patch versions in manifests instead of unbounded wildcards.
- **High-Performance React.js Frontend**:
  - Built with **React.js (JavaScript & JSX)** and **Vite**.
  - Styled with a dark cybersecurity design system (Inter, JetBrains Mono, glassmorphism, glowing telemetry indicators).
  - Live Server-Sent Events (SSE) log terminal streaming agent steps in real-time.
  - Interactive unified diff viewer with syntax highlighting and copy support.
  - Interactive Recharts charts for severity distributions and vulnerability trends.

---

## 🏗️ Architecture

```
                    ┌────────────────────────┐
                    │  React.js (Vite + JSX) │
                    │   Cybersecurity UI     │
                    └───────────┬────────────┘
                                │ REST / SSE
                                ▼
                    ┌────────────────────────┐
                    │  FastAPI Backend Core  │
                    │   Port 8000 (Async)    │
                    └───────────┬────────────┘
                                │
        ┌───────────────────────┼───────────────────────┐
        ▼                       ▼                       ▼
┌──────────────┐      ┌──────────────────┐    ┌──────────────────┐
│ SQLite/PG DB │      │ LangGraph Agent  │    │ MCP Server Gate  │
│ Repos, Scans │      │ StateGraph Nodes │    │ GitHub & Sandbox │
│ Findings, PRs│      │ OSV + Test Loops │    │ Auth Enforcement │
└──────────────┘      └──────────────────┘    └──────────────────┘
```

---

## 🚀 Quickstart Guide

### 1. Prerequisites
- **Python 3.10+** (Python 3.12 recommended)
- **Node.js 18+** & **npm**
- **Git**

### 2. Backend Setup
```bash
# Navigate to backend
cd vulnfixer/backend

# Install dependencies
pip install -r requirements.txt

# Start the FastAPI server (runs on http://localhost:8000)
uvicorn app.main:app --reload --port 8000
```
Verify the backend is live at: `http://localhost:8000/api/health`

### 3. Frontend Setup (React.js + JavaScript/JSX)
```bash
# Navigate to frontend
cd vulnfixer/frontend

# Install frontend dependencies
npm install

# Start the Vite development server (runs on http://localhost:3000)
npm run dev
```
Open `http://localhost:3000` in your browser. The Vite server proxies all `/api` requests directly to `http://localhost:8000`.

---

## 🧪 Running the Test Suite

VulnFixer includes a comprehensive automated test suite covering URL validation, OSV vulnerability normalization, manifest parsing, secret redaction, retry loop bounds, and human approval enforcement:

```bash
cd vulnfixer/backend
python -m pytest tests/test_vulnfixer.py -v
```
**Results**: `42 passed in ~2s`

---

## 📋 Human-In-The-Loop Remediation Walkthrough

1. **Connect Repository**: Navigate to **Repositories** and paste a GitHub URL (e.g. `https://github.com/owner/repo`).
2. **Run Scan**: Click **Launch Scan**. The agent clones the repository into an isolated sandbox, detects manifests (`requirements.txt`, `package.json`), and queries OSV.dev for known CVEs.
3. **Select Vulnerabilities**: On the **Scan Details** page, inspect the vulnerability severity badges and select the packages you wish to remediate.
4. **Autonomous Agent Execution**: Click **Remediate**. Watch real-time execution in the live SSE terminal as the agent pins safe versions and runs tests.
5. **Review & Approve**: Once tests pass, the scan transitions to `awaiting_approval`. Navigate to the **Review & Approve** gate, inspect the unified diff, add notes, and click **Authorize & Create Pull Request**.
6. **PR Generated**: The agent pushes the verified patch branch and outputs the direct GitHub Pull Request URL.
