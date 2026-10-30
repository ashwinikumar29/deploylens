"""Parse bounded JSON/YAML Kubernetes exports without executing their contents."""

import json
from dataclasses import dataclass
from typing import Any

import yaml

from deploylens.models import SourceFile, SourceSummary
from deploylens.redact import redact


class InputError(ValueError):
    pass


@dataclass
class Resource:
    source: str
    location: str
    data: dict


def mapping(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def objects(value: Any) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def bounded_tree(value: Any) -> None:
    stack = [(value, 0)]
    nodes = 0
    while stack:
        node, depth = stack.pop()
        nodes += 1
        if depth > 32 or nodes > 30_000:
            raise InputError("Structured input exceeds the depth or node limit.")
        if isinstance(node, dict):
            if any(not isinstance(key, str) for key in node):
                raise InputError("Structured object keys must be strings.")
            stack.extend((item, depth + 1) for item in node.values())
        elif isinstance(node, list):
            stack.extend((item, depth + 1) for item in node)


def validate_resource(data: dict) -> None:
    """Validate containers we inspect; malformed exports must not produce server errors."""
    for field in ("metadata", "status", "spec", "involvedObject", "regarding"):
        if field in data and not isinstance(data[field], dict):
            raise InputError(f"Resource field '{field}' must be an object.")
    metadata = mapping(data.get("metadata"))
    for field in ("name", "namespace", "uid"):
        if field in metadata and not isinstance(metadata[field], str):
            raise InputError(f"metadata.{field} must be a string.")
    for reference_field in ("involvedObject", "regarding"):
        reference = mapping(data.get(reference_field))
        for field in ("name", "namespace", "uid", "kind"):
            if field in reference and not isinstance(reference[field], str):
                raise InputError(f"{reference_field}.{field} must be a string.")
    status = mapping(data.get("status"))
    for field in ("containerStatuses", "initContainerStatuses", "ephemeralContainerStatuses"):
        if field in status and (
            not isinstance(status[field], list)
            or any(not isinstance(item, dict) for item in status[field])
        ):
            raise InputError(f"status.{field} must be an array of objects.")


def parse_files(files: list[SourceFile]):
    resources: list[Resource] = []
    logs: list[SourceFile] = []
    summaries: list[SourceSummary] = []
    warnings: list[str] = []
    for source in files:
        name = redact(source.name)
        size = len(source.content.encode("utf-8"))
        if source.name.lower().endswith((".log", ".txt")):
            logs.append(SourceFile(name=source.name, content=source.content))
            summaries.append(SourceSummary(name=name, kind="Log", bytes=size))
            continue
        try:
            if source.name.lower().endswith(".json"):
                docs = [json.loads(source.content)]
            else:
                # Disallow anchors, aliases and explicit tags before constructing objects.
                for token in yaml.scan(source.content):
                    if isinstance(token, (yaml.AliasToken, yaml.AnchorToken, yaml.TagToken)):
                        raise InputError(
                            "YAML anchors, aliases, and explicit tags are not supported."
                        )
                docs = list(yaml.safe_load_all(source.content))
        except (ValueError, yaml.YAMLError, RecursionError) as exc:
            if isinstance(exc, InputError):
                raise
            # Parser exceptions may contain input fragments; don't echo them to the client.
            raise InputError(f"Cannot parse '{name}'. Supply valid JSON or plain YAML.") from None
        if len(docs) > 100:
            raise InputError("At most 100 YAML documents are accepted per file.")
        count = 0
        for index, doc in enumerate(docs):
            bounded_tree(doc)
            if doc is None:
                continue
            if not isinstance(doc, dict):
                raise InputError(f"'{name}' must contain Kubernetes objects or Lists.")
            queue = [(doc, f"$doc[{index}]")]
            while queue:
                data, path = queue.pop(0)
                kind = data.get("kind")
                if not isinstance(kind, str):
                    raise InputError(f"Every resource in '{name}' needs a string 'kind'.")
                if kind in ("List", "PodList", "EventList", "DeploymentList"):
                    items = data.get("items")
                    if not isinstance(items, list) or any(not isinstance(i, dict) for i in items):
                        raise InputError("Kubernetes List.items must be an array of objects.")
                    queue.extend((item, f"{path}.items[{i}]") for i, item in enumerate(items))
                    continue
                if kind in ("Secret", "ConfigMap"):
                    raise InputError(
                        "Do not upload Secret or ConfigMap objects; omit their values."
                    )
                if kind not in ("Pod", "Event", "Deployment"):
                    warnings.append(
                        f"{name}: unsupported resource kind '{redact(kind)[:80]}' skipped."
                    )
                    continue
                validate_resource(data)
                resources.append(Resource(name, path, data))
                count += 1
                if len(resources) > 2_000:
                    raise InputError("At most 2,000 resources are accepted per bundle.")
        summaries.append(SourceSummary(name=name, kind="Kubernetes", bytes=size, resources=count))
    if not resources:
        warnings.append("No supported Kubernetes resources were provided; diagnosis is limited.")
    return resources, logs, summaries, warnings
