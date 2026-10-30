import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from deploylens.api import create_app
from deploylens.models import IncidentRequest

SAMPLES = Path(__file__).parents[1] / "src" / "deploylens" / "samples"


@pytest.fixture
def sample_request():
    def load(name):
        data = json.loads((SAMPLES / f"{name}.json").read_text())
        return IncidentRequest(title=data["title"], files=data["files"])

    return load


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "test.sqlite3")) as client:
        yield client


def bundle(*resources, title="Test incident"):
    return IncidentRequest(
        title=title,
        files=[
            {
                "name": "resources.json",
                "content": json.dumps(
                    {"kind": "List", "apiVersion": "v1", "items": list(resources)}
                ),
            }
        ],
    )


def pod(reason="CrashLoopBackOff", *, namespace="demo", uid="current-pod", name="api"):
    return {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {"name": name, "namespace": namespace, "uid": uid},
        "status": {
            "containerStatuses": [{"name": "api", "state": {"waiting": {"reason": reason}}}]
        },
    }


def event(reason="Unhealthy", message="Readiness probe failed: connection refused", **target):
    return {
        "apiVersion": "v1",
        "kind": "Event",
        "metadata": {"namespace": "demo"},
        "involvedObject": {"kind": "Pod", "name": "api", "namespace": "demo", **target},
        "reason": reason,
        "message": message,
        "lastTimestamp": "2026-10-28T10:00:00Z",
    }
