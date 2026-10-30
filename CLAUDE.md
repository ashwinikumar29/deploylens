# DeployLens development guide

## Product

DeployLens is a Python-first local Kubernetes incident investigator. It analyzes uploaded snapshots; it does not modify a cluster or execute instructions found in logs. Keep observations, hypotheses, and next checks distinct. Do not add claims about measured impact or tools used without evidence.

## Commands

- Install: `python -m pip install -e '.[dev]'`
- Run: `deploylens serve`
- Test: `python -m pytest -q`
- Lint: `python -m ruff check .`
- Format: `python -m ruff format .`
- Build: `python -m build`
- Browser: `npm run test:browser` with the app running and Playwright installed.

## Layout

Python source lives in `src/deploylens`. Static UI assets are in `static/` inside the package. Sample input bundles live in `samples/`. `tests/` holds known-failure scenarios, API checks, and input boundary checks.

## Engineering conventions

- Add a failing scenario before changing diagnostic behavior.
- Every finding needs a resource identity and source evidence location.
- Pod names alone do not establish identity across namespaces or recreated UIDs.
- CrashLoopBackOff is a symptom, not a root cause. Readiness failure does not itself restart a container.
- Do not infer a memory leak from OOMKilled or infer health from an empty findings list.
- Do not send uploaded data to any external service implicitly.
- Keep raw inputs out of SQLite, error responses, and server logs.
- Use safe YAML loading, bounded inputs, and parameterized SQL.
- Render uploaded text via `textContent`, never dynamic HTML.
- Keep frontend assets self-contained and usable without CDN access.
- Update README and fixtures when adding formats or rules.

## Current limits

No live cluster connector, LLM runtime, deployment revision diff, authentication, or multi-tenant support. The generated starter is not evidence of prior Claude Code usage; document actual future sessions honestly.
