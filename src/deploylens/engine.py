"""Deterministic diagnostics: observed signals and hypotheses are kept separate."""

import json
import re
from datetime import UTC, datetime
from uuid import uuid4

from deploylens.models import Evidence, Finding, Incident, IncidentRequest, TimelineEntry
from deploylens.parser import Resource, mapping, objects, parse_files
from deploylens.redact import excerpt, redact

RULES = {
    "oom": (
        "Container terminated: out of memory",
        "critical",
        "Kubernetes recorded an OOMKilled termination.",
        "The container exceeded a memory constraint. A low limit, workload growth, or a memory "
        "leak may explain it; the export alone cannot identify which.",
        [
            "Compare memory usage with the container limit and node memory pressure.",
            "Review recent changes and inspect heap or process memory before adjusting limits.",
        ],
    ),
    "image": (
        "Container image could not be pulled",
        "critical",
        "The container is waiting with an image-pull failure.",
        "The image reference, registry access, credentials, or network connectivity may be wrong.",
        [
            "Verify the image repository, tag or digest exists.",
            "Check registry reachability and imagePullSecrets in the pod's namespace.",
        ],
    ),
    "crash": (
        "Container is in restart backoff",
        "critical",
        "Kubernetes recorded CrashLoopBackOff for this container.",
        "The process repeatedly exits or is killed. Backoff is a symptom; the underlying cause "
        "requires termination details, previous logs, or probe events.",
        [
            "Inspect the last termination exit code and previous container logs.",
            "Review startup configuration, dependencies, and liveness/startup probe events.",
        ],
    ),
    "config": (
        "Container configuration prevented startup",
        "critical",
        "Kubernetes recorded CreateContainerConfigError or CreateContainerError.",
        "A referenced configuration object, key, mount, or runtime setting may be unavailable "
        "or invalid. Check the event message to narrow the cause.",
        [
            "Check referenced Secret and ConfigMap names and keys without exporting their values.",
            "Inspect pod events and volume definitions for the exact startup error.",
        ],
    ),
    "probe": (
        "Container health probe failed",
        "warning",
        "A Kubernetes event explicitly reports a failed health probe.",
        "The application may be unavailable, slow, or using a different endpoint. Readiness "
        "failures affect traffic eligibility; liveness/startup failures can trigger restarts.",
        [
            "Check the probe type, path, port, timeout, and startup delay.",
            "Compare the event time with application startup and dependency availability.",
        ],
    ),
    "scheduling": (
        "Pod could not be scheduled",
        "critical",
        "The scheduler emitted a FailedScheduling event.",
        "The scheduler could not place the pod. Resource capacity, affinity, taints, or storage "
        "constraints may explain it; inspect the event's specific reason.",
        [
            "Read the scheduler message and compare requests against allocatable capacity.",
            "Check node selectors, affinity, taints/tolerations, and PVC binding.",
        ],
    ),
    "volume": (
        "Volume could not be attached or mounted",
        "critical",
        "Kubernetes recorded a FailedMount or FailedAttachVolume event.",
        "A volume dependency or attachment failed. The event may identify an unavailable PVC, "
        "a missing referenced object, a driver issue, or an attachment conflict.",
        [
            "Inspect PVC/PV state and the storage-driver events.",
            "Check attachment topology and referenced volume objects before restarting workloads.",
        ],
    ),
}


def timestamp(value) -> datetime | None:
    if isinstance(value, datetime):
        return value.astimezone(UTC) if value.tzinfo else None
    if not isinstance(value, str):
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        # Naive timestamps cannot safely be aligned with Kubernetes UTC timestamps.
        return result.astimezone(UTC) if result.tzinfo else None
    except ValueError:
        return None


def label(data: dict, kind: str | None = None) -> str:
    meta = mapping(data.get("metadata"))
    return redact(
        f"{kind or data.get('kind', 'Resource')}/"
        f"{meta.get('namespace', 'default')}/{meta.get('name', 'unnamed')}"
    )


def evidence(resource: Resource, path: str, value) -> Evidence:
    raw = value if isinstance(value, str) else json.dumps(value, default=str, ensure_ascii=False)
    return Evidence(source=resource.source, location=resource.location + path, excerpt=excerpt(raw))


def analyze(request: IncidentRequest) -> Incident:
    resources, logs, sources, warnings = parse_files(request.files)
    findings: dict[tuple, Finding] = {}
    timeline: list[TimelineEntry] = []
    pod_uids = {}
    for resource in resources:
        if resource.data["kind"] == "Pod":
            meta = mapping(resource.data.get("metadata"))
            pod_uids[(meta.get("namespace", "default"), meta.get("name"))] = meta.get("uid")

    def add(rule, resource_label, proof, container=None):
        key = (rule, resource_label, container)
        if key in findings:
            if proof not in findings[key].evidence:
                findings[key].evidence.append(proof)
            return
        title, severity, observation, hypothesis, checks = RULES[rule]
        findings[key] = Finding(
            rule=rule,
            title=title,
            severity=severity,
            resource=resource_label,
            container=redact(container) if container else None,
            observation=observation,
            hypothesis=hypothesis,
            checks=checks,
            evidence=[proof],
        )

    for resource in resources:
        data = resource.data
        if data["kind"] == "Pod":
            status = mapping(data.get("status"))
            for field in (
                "containerStatuses",
                "initContainerStatuses",
                "ephemeralContainerStatuses",
            ):
                spec_field = {
                    "containerStatuses": "containers",
                    "initContainerStatuses": "initContainers",
                    "ephemeralContainerStatuses": "ephemeralContainers",
                }[field]
                for index, container_status in enumerate(objects(status.get(field))):
                    container = str(container_status.get("name", "unnamed"))
                    base = f".status.{field}[{index}]"
                    state = mapping(container_status.get("state"))
                    last_state = mapping(container_status.get("lastState"))
                    oom = False
                    for state_name, state_value in (("state", state), ("lastState", last_state)):
                        terminated = mapping(state_value.get("terminated"))
                        if not terminated:
                            continue
                        proof = evidence(resource, base + f".{state_name}.terminated", terminated)
                        if terminated.get("reason") == "OOMKilled":
                            oom = True
                            add("oom", label(data), proof, container)
                            for spec_index, spec in enumerate(
                                objects(mapping(data.get("spec")).get(spec_field))
                            ):
                                memory = mapping(mapping(spec.get("resources")).get("limits")).get(
                                    "memory"
                                )
                                if spec.get("name") == container and memory is not None:
                                    add(
                                        "oom",
                                        label(data),
                                        evidence(
                                            resource,
                                            f".spec.{spec_field}[{spec_index}].resources.limits.memory",
                                            str(memory),
                                        ),
                                        container,
                                    )
                        timeline.append(
                            TimelineEntry(
                                timestamp=timestamp(terminated.get("finishedAt")),
                                resource=label(data),
                                summary=redact(
                                    f"{container}: terminated "
                                    f"({terminated.get('reason', 'unknown reason')}, "
                                    f"exit {terminated.get('exitCode', 'unknown')})"
                                ),
                                evidence=proof,
                            )
                        )
                    waiting = mapping(state.get("waiting"))
                    reason = waiting.get("reason")
                    rule = None
                    if reason in ("ImagePullBackOff", "ErrImagePull", "InvalidImageName"):
                        rule = "image"
                    elif reason in ("CreateContainerConfigError", "CreateContainerError"):
                        rule = "config"
                    elif reason == "CrashLoopBackOff" and not oom:
                        rule = "crash"
                    if rule:
                        add(
                            rule,
                            label(data),
                            evidence(resource, base + ".state.waiting", waiting),
                            container,
                        )
        elif data["kind"] == "Event":
            target = mapping(data.get("involvedObject")) or mapping(data.get("regarding"))
            if target.get("kind", "Pod") != "Pod":
                continue
            namespace = target.get(
                "namespace", mapping(data.get("metadata")).get("namespace", "default")
            )
            name = target.get("name", "unnamed")
            # Same name may refer to a deleted pod. Don't correlate different UIDs.
            uid = pod_uids.get((namespace, name))
            if uid and target.get("uid") and uid != target["uid"]:
                warnings.append(f"Skipped an event for an older pod UID: Pod/{namespace}/{name}.")
                continue
            resource_label = redact(f"Pod/{namespace}/{name}")
            reason = str(data.get("reason", "Unknown"))
            message = str(data.get("message", data.get("note", "")))
            proof = evidence(resource, ".message" if "message" in data else ".note", message)
            event_time = (
                data.get("lastTimestamp")
                or mapping(data.get("series")).get("lastObservedTime")
                or data.get("eventTime")
                or data.get("deprecatedLastTimestamp")
                or mapping(data.get("metadata")).get("creationTimestamp")
            )
            timeline.append(
                TimelineEntry(
                    timestamp=timestamp(event_time),
                    resource=resource_label,
                    summary=excerpt(f"{reason}: {message}", 500),
                    evidence=proof,
                )
            )
            if reason == "Unhealthy" and re.search(
                r"\b(?:readiness|liveness|startup) probe failed\b", message, re.I
            ):
                add("probe", resource_label, proof)
            elif reason == "FailedScheduling":
                add("scheduling", resource_label, proof)
            elif reason in ("FailedMount", "FailedAttachVolume"):
                add("volume", resource_label, proof)
        elif data["kind"] == "Deployment":
            for index, condition in enumerate(
                objects(mapping(data.get("status")).get("conditions"))
            ):
                if (
                    condition.get("type") == "Progressing"
                    and condition.get("status") == "False"
                    and condition.get("reason") == "ProgressDeadlineExceeded"
                ):
                    proof = evidence(resource, f".status.conditions[{index}]", condition)
                    findings[("rollout", label(data), None)] = Finding(
                        rule="rollout",
                        title="Deployment exceeded its progress deadline",
                        severity="critical",
                        resource=label(data),
                        observation="The Deployment reports ProgressDeadlineExceeded.",
                        hypothesis="The rollout did not progress within its deadline. Pod-level "
                        "evidence is needed to explain why.",
                        checks=[
                            "Inspect the new ReplicaSet's pods, events, and readiness.",
                            "Compare the deployment's image and configuration "
                            "with the prior revision.",
                        ],
                        evidence=[proof],
                    )
                    timeline.append(
                        TimelineEntry(
                            timestamp=timestamp(
                                condition.get("lastUpdateTime")
                                or condition.get("lastTransitionTime")
                            ),
                            resource=label(data),
                            summary="Rollout progress deadline exceeded",
                            evidence=proof,
                        )
                    )
    for log in logs:
        count = 0
        for number, line in enumerate(log.content.splitlines(), 1):
            if not re.search(
                r"\b(error|warn(?:ing)?|fatal|exception|failed|oomkilled)\b", line, re.I
            ):
                continue
            if count >= 50:
                warnings.append(f"{redact(log.name)}: log timeline limited to 50 matching lines.")
                break
            count += 1
            token = line.split(maxsplit=1)[0] if line.strip() else ""
            proof = Evidence(
                source=redact(log.name), location=f"line {number}", excerpt=excerpt(line)
            )
            timeline.append(
                TimelineEntry(
                    timestamp=timestamp(token),
                    resource="Uncorrelated log",
                    summary=excerpt(line, 500),
                    evidence=proof,
                )
            )
    if logs:
        warnings.append("Log lines are contextual evidence; filenames alone do not identify a pod.")
    ranked = sorted(
        findings.values(),
        key=lambda item: (
            {"critical": 0, "warning": 1, "info": 2}[item.severity],
            item.resource,
            item.rule,
            item.container or "",
        ),
    )
    timeline.sort(
        key=lambda item: (
            item.timestamp is None,
            item.timestamp or datetime.max.replace(tzinfo=UTC),
        )
    )
    if any(entry.timestamp is None for entry in timeline):
        warnings.append(
            "Entries without a valid timezone-aware timestamp appear last; order is unknown."
        )
    if len(timeline) > 500:
        warnings.append("The timeline is limited to the first 500 entries after sorting.")
    summary = (
        f"{len(ranked)} supported failure finding{'s' if len(ranked) != 1 else ''} "
        f"across {len(sources)} source file{'s' if len(sources) != 1 else ''}."
        if ranked
        else "No supported failure signals found. This does not establish cluster health."
    )
    return Incident(
        id=str(uuid4()),
        title=redact(request.title),
        created_at=datetime.now(UTC),
        summary=summary,
        findings=ranked,
        timeline=timeline[:500],
        sources=sources,
        warnings=list(dict.fromkeys(redact(warning) for warning in warnings)),
    )
