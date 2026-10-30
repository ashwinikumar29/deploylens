# Continue development using Claude Code

Start in the repository directory. Ask Claude Code to read `CLAUDE.md`, run the test suite, and inspect the existing scenarios before making changes. Review each proposed change and its tests.

## Task 1: capture time and historical signals

Suggested prompt:

> Add an optional capture timestamp to incident requests. Mark termination and event evidence as historical when it predates a configurable window. Preserve the original timestamps and never label an absent signal as healthy. Start with a failing scenario covering a recovered pod with an old OOMKilled lastState, then implement the smallest compatible change and run the checks in CLAUDE.md.

## Task 2: read-only cluster collector

Suggested prompt:

> Add a Python CLI command to collect Pods, Events, and Deployments using the official Kubernetes client. Require an explicit context and namespace. Never collect Secret or ConfigMap values, never run mutating operations, and produce the existing input bundle format. Add mocked permission-denied and collection-failure tests. Keep snapshot analysis available without installing the optional Kubernetes dependency.

## Task 3: resource relationship correlation

Suggested prompt:

> Correlate deployments to pods using owner references and ReplicaSets, rather than names alone. Introduce an explicit representation of supported relationships with evidence locations. Add scenarios for overlapping selectors, different namespaces, and recreated resources. Do not infer that a deployment timeout is caused by an unrelated failing pod.

## Record actual work

For each real session, keep the task, reviewed changes, failures discovered, and checks run in your development notes. Avoid adding claims that a tool was used merely because this guide mentions it.
