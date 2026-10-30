# Five-minute demonstration

1. Run `deploylens serve` and open http://127.0.0.1:8000.
2. Select **Out-of-memory restart**. Expect two findings: memory termination on the pod and a rollout progress deadline on the deployment. The snapshot does not establish a causal relationship between those two resources.
3. Expand the OOM finding's evidence. Show the recorded `OOMKilled` termination and the configured `128Mi` memory limit. Explain why these do not prove a memory leak.
4. Select **Timeline**. Show the recorded termination, Kubernetes event, and contextual warning log. Log identity is explicitly uncorrelated.
5. Download Markdown or JSON, then reopen the report from recent investigations.
6. Start a new investigation and select **Readiness probe failure**. Explain the difference between readiness and liveness.
7. Try **No known failure signals**. Show that an empty findings list does not certify cluster health.
8. Extract an example with `python scripts/extract_sample.py 01-memory --output demo-input`. Upload the resulting files for the same workflow with custom input.

## Talking points

- **Problem:** diagnostic evidence is fragmented across Kubernetes resources and application logs.
- **Implementation:** bounded JSON/YAML parsing, validated Python models, deterministic rules, evidence excerpts, a UTC timeline, SQLite persistence, and a FastAPI dashboard/API.
- **Validation:** reproducible synthetic incident bundles plus boundary and API tests; no production performance improvement is claimed.
- **Tradeoff:** rules are inspectable and reproducible but only cover supported patterns. No LLM is required for this release.
- **Next milestone:** read-only namespace-scoped collection, followed by deployment-to-pod correlation and capture-time handling.

## Honest development status

This starter was created with ChatGPT. A `CLAUDE.md` and scoped next tasks are supplied so you can continue the project using Claude Code. Record that usage only after it happens. Demo results are synthetic, not evidence of production adoption.
