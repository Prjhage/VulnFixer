# VulnFixer

VulnFixer helps you investigate dependency advisories and test upgrades in Python and npm projects. Choose the **CLI** for local work or the **web platform** for a GitHub review workflow.

| | [CLI on PyPI](https://pypi.org/project/vulnfixer/) | Web platform in this repository |
|---|---|---|
| Start here | Install with pip | Run the [backend](backend/) and [frontend](frontend/) |
| Input | A local project directory | A connected GitHub repository |
| Investigate | OSV findings, source references, HTML and JSON reports | Scan history, findings and live workflow events |
| Test a change | Preview a pin change, run tests and apply or roll back supported edits | Stage changes, run tests, rescan and review a diff |
| AI assistance | No model or API key required | LangGraph workflow with optional Ollama or OpenAI assistance |
| Deliver changes | Local files under your control | GitHub pull request after human approval |

These are separate implementations. **Installing the CLI does not install or connect to the web platform.** The CLI runs independently of FastAPI, React, LangGraph and MCP. Its HTML report opens locally in a browser.

## CLI quick start

Use Python 3.10 or newer, preferably in a virtual environment. From the root of a project you want to check, run:

```bash
python -m pip install vulnfixer
vulnfixer --version
vulnfixer doctor .
vulnfixer scan . --severity --html report.html
```

Start with the offline inventory from `doctor`. Review skipped entries, then open `report.html` after the scan. Use a new filename for each report.

| Command | What it does |
|---|---|
| `vulnfixer usage .` | Find imports and direct calls offline. JavaScript and TypeScript analysis requires Node.js 22+. |
| `vulnfixer scan . --usage --severity --json-out findings.json` | Save findings with severity and source references. |
| `vulnfixer recommend .` | Check candidate upgrades against advisories. Verify compatibility with your tests. |
| `vulnfixer fix --help` | Review preview, test and apply options for supported pins. |
| `vulnfixer rollback .` or `vulnfixer rollback . --npm` | Restore a supported requirements.txt or npm manifest edit. |

The CLI reads `requirements.txt`, `pyproject.toml`, `uv.lock`, `package.json` and npm lockfiles v2 and v3. Prefer lockfiles for exact versions. Static references show where a package appears in code. They cannot establish runtime exposure.

**Privacy and testing.** Online scans send package names and versions to [OSV](https://osv.dev/). Recommendations can contact package registries. Use a clean working tree and only run installation or test steps on trusted projects. Temporary copies can still execute code on your machine.

**License.** The [0.1.0 CLI distribution](https://pypi.org/project/vulnfixer/0.1.0/) is proprietary and free for personal, educational and internal business use. See the license bundled with the wheel for redistribution and modification terms.

## Web platform

The React and Vite frontend communicates with FastAPI over REST and server-sent events. The backend stores scan and review records in a database and runs the [LangGraph workflow](backend/app/agents/graph.py).

1. **Inspect a repository.** Connect a GitHub repository you trust and launch a scan. The backend discovers manifests and checks dependency versions against OSV.
2. **Choose a repair.** Review the findings and select packages to update. The workflow prepares a workspace, applies a proposed upgrade, runs tests and rescans dependencies.
3. **Investigate failures.** When configured, a model can explain a repair plan or propose a compatibility patch after a failed test. The [agent nodes](backend/app/agents/nodes.py) handle retries and evaluation.
4. **Review the diff.** Inspect changed files and test results. The [review API](backend/app/api/reviews.py) records approval or rejection. Creating a pull request requires explicit approval and GitHub write access.

The repository also includes [MCP server modules](backend/app/mcp/) for GitHub, OSV and workspace operations.

### Run the backend

Use Git, Python 3.12 (recommended), Node.js 18+ and npm. Clone the repository and use a Python virtual environment for the backend.

```bash
git clone https://github.com/Prjhage/VulnFixer.git
cd VulnFixer/backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

Check [backend health](http://localhost:8000/health). See [backend settings](backend/app/core/config.py) for database configuration, model provider settings and GitHub access. Keep credentials on the backend and out of version control. Configure `GITHUB_TOKEN` only for repositories where you have permission to create branches and pull requests.

### Run the frontend

In a second terminal, start from the cloned repository root:

```bash
cd frontend
npm install
npm run dev
```

Open [localhost:3000](http://localhost:3000). Vite proxies `/api` requests to the backend on port 8000.

### Run the platform tests

From the repository root with the backend environment active:

```bash
cd backend
python -m pytest tests/test_vulnfixer.py -v
```

These tests cover the web platform. To check a CLI installation, run `vulnfixer --version` and `vulnfixer doctor .` in a supported project.
