import json


def test_dashboard_health_and_static_assets(client):
    assert client.get("/healthz").json()["status"] == "ok"
    response = client.get("/")
    assert response.status_code == 200
    assert "Make sense of" in response.text
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert client.get("/static/app.js").status_code == 200


def test_create_reload_export_and_delete(client, sample_request):
    request = sample_request("01-memory")
    response = client.post("/api/incidents", json=request.model_dump())
    assert response.status_code == 201
    incident = response.json()
    incident_id = incident["id"]
    assert client.get(f"/api/incidents/{incident_id}").json() == incident
    assert client.get("/api/incidents").json()[0]["finding_count"] == 2
    markdown = client.get(f"/api/incidents/{incident_id}/report.md")
    assert markdown.status_code == 200
    assert "OOMKilled" in markdown.text
    assert "attachment" in markdown.headers["content-disposition"]
    assert client.get(f"/api/incidents/{incident_id}/report.json").json() == incident
    assert client.delete(f"/api/incidents/{incident_id}").status_code == 204
    assert client.get(f"/api/incidents/{incident_id}").status_code == 404


def test_sample_catalog_and_not_found(client):
    samples = client.get("/api/samples").json()
    assert len(samples) == 6
    for sample in samples:
        assert client.get(f"/api/samples/{sample['id']}").status_code == 200
    assert client.get("/api/samples/unknown").status_code == 404


def test_validation_errors_do_not_echo_raw_inputs(client):
    response = client.post(
        "/api/incidents",
        json={"files": [{"name": "bad.exe", "content": "password=do-not-return-this"}]},
    )
    assert response.status_code == 422
    assert "do-not-return-this" not in response.text
    assert not client.get("/api/incidents").json()


def test_parse_errors_do_not_echo_file_contents(client):
    response = client.post(
        "/api/incidents",
        json={
            "files": [{"name": "bad.json", "content": '{"password":"do-not-return-this", broken'}]
        },
    )
    assert response.status_code == 422
    assert "do-not-return-this" not in response.text


def test_actual_body_size_limit(client):
    response = client.post(
        "/api/incidents", content=b" " * 2_000_001, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 413


def test_cross_origin_writes_blocked(client):
    assert (
        client.post(
            "/api/incidents", json={}, headers={"Origin": "https://external.example"}
        ).status_code
        == 403
    )
    assert (
        client.post("/api/incidents", json={}, headers={"Sec-Fetch-Site": "cross-site"}).status_code
        == 403
    )


def test_host_boundary(client):
    assert client.get("/", headers={"Host": "unexpected.example"}).status_code == 400


def test_redacted_report_persistence(client):
    payload = {
        "title": "Log test",
        "files": [
            {
                "name": "test.log",
                "content": "2026-10-28T10:00:00Z ERROR password=private-value-for-storage",
            }
        ],
    }
    created = client.post("/api/incidents", json=payload).json()
    loaded = client.get(f"/api/incidents/{created['id']}")
    assert "private-value-for-storage" not in loaded.text
    assert "redacted" in loaded.text
    database_bytes = client.app.state.store.path.read_bytes()
    assert b"private-value-for-storage" not in database_bytes


def test_invalid_structured_types_are_client_errors(client):
    content = json.dumps({"kind": "Event", "involvedObject": {"name": ["invalid"]}})
    response = client.post(
        "/api/incidents", json={"files": [{"name": "bad.json", "content": content}]}
    )
    assert response.status_code == 422
