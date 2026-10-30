"""Portable plain Markdown reports; user text is escaped, never embedded as HTML."""

import re

from deploylens.models import Incident


def text(value: str) -> str:
    value = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\`*_{}\[\]()#+.!|~-])", r"\\\1", value).replace("\n", " ")


def markdown(incident: Incident) -> str:
    lines = [
        f"# {text(incident.title)}",
        "",
        f"Incident: {incident.id}",
        f"Created (UTC): {incident.created_at.isoformat()}",
        f"Engine: {incident.engine_version}",
        "",
        text(incident.summary),
        "",
        "## Findings",
        "",
    ]
    if not incident.findings:
        lines.append("No supported failure signals found; this is not a health certification.")
    for finding in incident.findings:
        lines.extend(
            [
                f"### {text(finding.title)}",
                "",
                f"Severity: {finding.severity} · Resource: {text(finding.resource)}",
                f"Container: {text(finding.container or 'not specified')}",
                "",
                "**Observed:** " + text(finding.observation),
                "",
                "**Possible explanation:** " + text(finding.hypothesis),
                "",
                "**Next checks:**",
                "",
            ]
        )
        lines.extend(f"- {text(check)}" for check in finding.checks)
        lines.extend(["", "**Evidence:**", ""])
        for proof in finding.evidence:
            lines.extend(
                [f"- {text(proof.source)} · {text(proof.location)}", f"  - {text(proof.excerpt)}"]
            )
        lines.append("")
    lines.extend(["## Timeline", ""])
    for event in incident.timeline:
        when = event.timestamp.isoformat() if event.timestamp else "Unknown time"
        lines.append(
            f"- {when} · {text(event.resource)} · {text(event.summary)} "
            f"({text(event.evidence.source)}, {text(event.evidence.location)})"
        )
    lines.extend(["", "## Sources", ""])
    lines.extend(
        f"- {text(source.name)} · {source.kind} · {source.bytes} bytes · "
        f"{source.resources} resources"
        for source in incident.sources
    )
    lines.extend(
        [
            "",
            "## Limitations",
            "",
            "Snapshot analysis describes supplied evidence, which may be historical or incomplete.",
            "Root causes are hypotheses unless directly established by the evidence.",
            "Credential masking is best effort. Review this report before sharing it.",
        ]
    )
    lines.extend(f"- {text(warning)}" for warning in incident.warnings)
    return "\n".join(lines) + "\n"
