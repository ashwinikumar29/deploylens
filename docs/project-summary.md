# DeployLens — project summary

DeployLens is a Python-based Kubernetes incident investigation tool. The working local prototype analyzes exported pod states, events, deployment conditions, and logs, then produces findings with source evidence, possible explanations, and next checks.

The application includes a FastAPI backend, a browser dashboard, a CLI, SQLite report history, Markdown/JSON export, and six reproducible synthetic scenarios. Its diagnostic rules cover out-of-memory termination, image-pull failures, restart backoff, container configuration errors, failed health probes, scheduling and volume problems, and deployment progress deadlines.

The design prioritizes traceable results: each finding references an input source and location; observations are separated from hypotheses; unknown timestamps and incomplete coverage remain visible. Uploaded files are processed locally, and only derived reports are persisted.

The next planned work is read-only cluster collection, stronger deployment-to-pod correlation, capture-time awareness, and optional evidence-constrained language-model explanations.

Development status: working local MVP with automated scenario, input-boundary, and API tests. Live cluster integration and production validation are not yet implemented. The starter was built with ChatGPT; Claude Code conventions and follow-on tasks are included for future development.
