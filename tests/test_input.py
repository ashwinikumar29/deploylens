import json

import pytest
from pydantic import ValidationError

from deploylens.engine import analyze
from deploylens.models import IncidentRequest, SourceFile
from deploylens.parser import InputError
from deploylens.redact import redact

from .conftest import bundle, event


@pytest.mark.parametrize("name", ["../pods.json", "/etc/passwd", "secret.exe", "a\\b.json"])
def test_filename_validation(name):
    with pytest.raises(ValidationError):
        SourceFile(name=name, content="{}")


def test_size_is_in_utf8_bytes():
    with pytest.raises(ValidationError):
        SourceFile(name="pods.log", content="न" * 70_000)


def test_duplicate_files_are_rejected():
    with pytest.raises(ValidationError):
        IncidentRequest(files=[{"name": "pods.json", "content": "{}"}] * 2)


def test_bundle_size_limit():
    with pytest.raises(ValidationError):
        IncidentRequest(files=[{"name": f"{i}.log", "content": "x" * 180_000} for i in range(6)])


@pytest.mark.parametrize(
    "content",
    [
        "kind: Pod\nmetadata: &a {name: test}\nstatus: *a",
        "!!python/object/apply:os.system ['echo unsafe']",
        "kind: Pod\nmetadata: [not-an-object]",
        "kind: Pod\nstatus:\n  containerStatuses: not-a-list",
        "- list-without-kind",
        "kind: List\nitems: [2]",
    ],
)
def test_malformed_or_unsafe_yaml_is_rejected(content):
    with pytest.raises(InputError):
        analyze(IncidentRequest(files=[{"name": "bad.yaml", "content": content}]))


@pytest.mark.parametrize("kind", ["Secret", "ConfigMap"])
def test_sensitive_resources_rejected(kind):
    with pytest.raises(InputError, match="Do not upload"):
        analyze(bundle({"kind": kind, "data": {"password": "private"}}))


def test_malformed_event_reference_returns_input_error():
    with pytest.raises(InputError):
        analyze(bundle(event(namespace=["invalid"])))


def test_deep_structures_are_rejected():
    value = {"kind": "Pod"}
    for _ in range(40):
        value = {"nested": value}
    with pytest.raises(InputError):
        analyze(IncidentRequest(files=[{"name": "deep.json", "content": json.dumps(value)}]))


def test_unknown_kinds_report_incomplete_coverage():
    report = analyze(bundle({"kind": "Service", "metadata": {"name": "web"}}))
    assert not report.findings
    assert any("unsupported resource kind" in warning for warning in report.warnings)


@pytest.mark.parametrize(
    ("value", "secret"),
    [
        ('password="my private password"', "my private password"),
        ("Authorization: Bearer eyExampleToken123", "eyExampleToken123"),
        ('{"api_key":"private-key"}', "private-key"),
        ("postgres://demo:private-password@localhost/db", "private-password"),
        ("AWS id AKIAABCDEFGHIJKLMNOP", "AKIAABCDEFGHIJKLMNOP"),
        (
            "-----BEGIN PRIVATE KEY-----\nprivate-material\n-----END PRIVATE KEY-----",
            "private-material",
        ),
    ],
)
def test_common_credentials_are_masked(value, secret):
    assert secret not in redact(value)
    assert "redacted" in redact(value)
