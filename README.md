<p align="left"><img src="src/deploylens/static/logo.svg" width="56" alt="DeployLens logo"></p>

# DeployLens

**Kubernetes incident investigation, with evidence behind every finding.**

DeployLens is a Python application that turns exported pod states, events, deployments, and logs into an investigation report. It separates what the data actually says from possible explanations and useful next checks.

Run it locally, open the dashboard, and try one of six reproducible scenarios. You do not need a Kubernetes cluster, cloud account, or AI API key.

## What works today

- Upload Kubernetes JSON/YAML exports and plain-text logs through a responsive dashboard.
- Identify out-of-memory termination, image-pull failures, restart backoff, configuration startup errors, failed probes, scheduling failures, volume problems, and rollout timeouts.
- Inspect the source filename, JSON/YAML document location, and excerpt behind each finding.
- Review a UTC timeline, with unknown timestamps explicitly marked.
- Export Markdown and JSON reports; revisit or delete investigations in local SQLite history.
- Analyze files directly from the command line.
- Explore synthetic scenarios for memory, images, probes, configuration, capacity, and no known failure signals.

**Status:** working local MVP. Diagnostics are deterministic rules. Live cluster connections, deployment revision comparison, and LLM explanations are future work. Results describe supplied snapshots and can include historical failures.

## Quick start

Requires Python 3.11 or newer.

```bash
git clone https://github.com/ashwinikumar29/deploylens.git
cd deploylens
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
deploylens serve
```

On Windows, activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell.

Open **http://127.0.0.1:8000**. Choose **Out-of-memory restart**, open its supporting evidence, and export the report. API documentation is available at **http://127.0.0.1:8000/docs** (Swagger UI assets require internet access; the dashboard itself does not).

If you downloaded a ZIP, extract it and start at `cd deploylens` instead of cloning.

## Why this project

A failed deployment often means switching between pod status, event output, previous logs, and rollout conditions. DeployLens puts that evidence in one place without treating a symptom as a proven root cause.

For example, `CrashLoopBackOff` alone produces an investigation into repeated exits. If the same container has an `OOMKilled` termination, DeployLens instead highlights the memory failure and, when available, the configured memory limit. It does not claim a memory leak without profiling evidence.

Readiness probe failures are distinguished from restart-causing liveness/startup behavior. Events for an older pod UID are excluded when a different UID for the same namespace/name is present in the snapshot. Log filenames are not used to invent pod identity.

## Import your own diagnostic files

Export only workloads and events you are authorized to inspect:

```bash
kubectl get pods -n YOUR_NAMESPACE -o json > pods.json
kubectl get events -n YOUR_NAMESPACE -o json > events.json
kubectl get deployment YOUR_DEPLOYMENT -n YOUR_NAMESPACE -o yaml > deployment.yaml
kubectl logs YOUR_POD -n YOUR_NAMESPACE -c YOUR_CONTAINER --previous --timestamps > previous.log
```

Use current logs without `--previous` if there is no previous container instance. For large workloads, export a specific pod and narrow the event set rather than uploading an entire namespace. The commands above only read Kubernetes data; DeployLens never runs them for you.

Accepted input:

- `.json`, `.yaml`, `.yml`: `Pod`, `Event`, `Deployment`, and their Kubernetes Lists. Multi-document YAML is supported.
- `.log`, `.txt`: error/warning context, with RFC 3339 timestamps at the beginning of lines when available.
- At most 16 files, 200,000 UTF-8 bytes per file, and 1,000,000 UTF-8 bytes per bundle.
- Kubernetes Secrets and ConfigMaps are rejected. YAML anchors, aliases, and explicit tags are rejected.
- Plain `kubectl describe` text is not a structured resource export; use `-o json` or `-o yaml`.

Review and remove sensitive information before uploading. Credential masking is best effort, not a guarantee of anonymization. Raw input files are not stored, but derived reports can still contain sensitive operational context. No uploaded data is sent to an AI provider.

## Command line

```bash
deploylens analyze pods.json events.json previous.log --title 'Checkout API investigation'
deploylens analyze pods.json --format json --output report.json
deploylens analyze pods.json events.json --output report.md
```

CLI analysis writes only the output you request; it does not add to dashboard history. Invalid input returns exit code 2.

To extract a bundled example into ordinary input files:

```bash
python scripts/extract_sample.py 01-memory --output demo-input
deploylens analyze demo-input/pods.json demo-input/events.json demo-input/deployment.json demo-input/previous.log
```

## Docker

```bash
docker build -t deploylens .
docker run --rm -p 127.0.0.1:8000:8000 -v deploylens-data:/data deploylens
```

The container runs as a non-root user. The named volume preserves dashboard history.

## API

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/healthz` | Process health and version |
| GET | `/api/samples` | Sample catalog |
| GET | `/api/samples/{id}` | Input bundle for a sample |
| POST | `/api/incidents` | Analyze and save a bundle |
| GET | `/api/incidents` | Latest 100 investigations |
| GET | `/api/incidents/{id}` | Saved report |
| GET | `/api/incidents/{id}/report.md` | Markdown download |
| GET | `/api/incidents/{id}/report.json` | JSON download |
| DELETE | `/api/incidents/{id}` | Delete a saved investigation |

The POST body is `{"title": "Investigation name", "files": [{"name": "pods.json", "content": "...file text..."}]}`. Malformed exports return 422 without echoing raw input. HTTP bodies over 2,000,000 bytes return 413.

## Development and verification

```bash
python -m pip install -e '.[dev]'
python -m pytest -q
python -m ruff check .
python -m ruff format --check .
python -m build
```

Optional browser smoke test, with the app already running:

```bash
npm install
npx playwright install chromium
npm run test:browser
```

GitHub Actions runs Python tests, lint, formatting, and package build checks. The browser smoke script exercises sample analysis, evidence, tabs, exports, uploaded files, mobile layout, and saved history.

The tested runtime dependency snapshot is in `requirements-tested.txt`; install it before `pip install -e '.[dev]'` if you need those exact runtime versions. Development tools remain bounded by `pyproject.toml`.

## Architecture

```text
src/deploylens/
  api.py          FastAPI routes and HTTP input boundaries
  engine.py       Deterministic rules and timeline assembly
  parser.py       Bounded Kubernetes JSON/YAML parsing
  redact.py       Best-effort masking for derived excerpts
  report.py       Portable Markdown rendering
  store.py        SQLite report persistence
  cli.py          Local server and offline analysis commands
  samples/        Six synthetic incident input bundles
  static/         Dashboard HTML, CSS, JavaScript, and logo
tests/            Scenario, input, API, and browser checks
```

The browser uses a small JavaScript client; parsing, validation, diagnostics, report generation, and persistence are Python. FastAPI serves both the dashboard and API. SQLite stores only derived reports, in `~/.deploylens/incidents.sqlite3` by default. Set `DEPLOYLENS_DB` to change its location.

This is a trusted local tool, without user authentication or tenant separation. It binds to loopback by default and blocks unexpected Host headers and cross-site writes. Do not expose it directly on the internet. For a deliberate internal deployment, add authentication, TLS, quotas, retention policies, and an explicit `DEPLOYLENS_ALLOWED_HOSTS` value first.

## Continue in Claude Code

See [CLAUDE.md](CLAUDE.md) for repository conventions and [the development workflow](docs/claude-code-workflow.md) for scoped implementation tasks. The starter was developed with ChatGPT; these files prepare real follow-on development with Claude Code and do not assert that Claude Code was already used.

## Roadmap

- Read-only Kubernetes collection with explicit namespace scope and RBAC.
- Label- and owner-reference-based deployment-to-pod correlation.
- Current versus historical signal classification with capture timestamps.
- Deployment revision comparison and configuration diffs.
- Optional LLM explanations constrained to supplied evidence, with evaluation fixtures.
- Authentication and retention controls for shared installations.

See [the demo guide](docs/demo.md) and [project summary](docs/project-summary.md).

## License

MIT. Built by Ashwini Kumar.
