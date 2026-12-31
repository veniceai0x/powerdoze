import importlib

from fastapi.testclient import TestClient

from app.config import get_settings
from app.db import Database
from app.orchestrator import Orchestrator


def make_client(tmp_path, monkeypatch, fake_executor):
    monkeypatch.setenv("POWERDOZE_DB", str(tmp_path / "api.db"))
    import app.main as main_module

    importlib.reload(main_module)
    settings = get_settings()
    database = Database(settings.database_path)
    database.init()
    main_module.app.state.orchestrator = Orchestrator(database, settings, executor=fake_executor)
    return TestClient(main_module.app)


def test_api_requires_approvals_then_runs_worker(tmp_path, monkeypatch, fake_executor, assessment_data):
    with make_client(tmp_path, monkeypatch, fake_executor) as client:
        created = client.post("/api/assessments", json=assessment_data)
        assert created.status_code == 201
        assessment = created.json()
        assert assessment["status"] == "pending_approval"
        assert len(assessment["intents"]) == 3
        blocked = client.post(f"/api/assessments/{assessment['id']}/start")
        assert blocked.status_code == 409
        scope_intent = assessment["intents"][0]
        approved = client.post(
            f"/api/assessments/{assessment['id']}/intents/{scope_intent['id']}/approval",
            json={"decision": "approved", "approver": "operator"},
        )
        assert approved.status_code == 200
        for intent in assessment["intents"][1:]:
            response = client.post(
                f"/api/assessments/{assessment['id']}/intents/{intent['id']}/approval",
                json={"decision": "rejected", "approver": "operator"},
            )
            assert response.status_code == 200
        started = client.post(f"/api/assessments/{assessment['id']}/start")
        assert started.status_code == 202
        final = client.get(f"/api/assessments/{assessment['id']}").json()
        assert final["status"] == "completed"
        assert len(final["evidence"]) == 1


def test_api_rejects_out_of_scope_assessment(tmp_path, monkeypatch, fake_executor, assessment_data):
    assessment_data["target"] = "outside.example"
    with make_client(tmp_path, monkeypatch, fake_executor) as client:
        response = client.post("/api/assessments", json=assessment_data)
        assert response.status_code == 422
        assert "outside the approved scope" in response.json()["detail"]


def test_health_endpoint(tmp_path, monkeypatch, fake_executor):
    with make_client(tmp_path, monkeypatch, fake_executor) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"


def test_api_findings_and_client_report(tmp_path, monkeypatch, fake_executor, assessment_data):
    assessment_data.update({"client_name": "Acme Corp", "authorization_reference": "SOW-123"})
    with make_client(tmp_path, monkeypatch, fake_executor) as client:
        created = client.post("/api/assessments", json=assessment_data)
        assert created.status_code == 201
        assessment_id = created.json()["id"]
        intent_id = created.json()["intents"][0]["id"]
        finding = client.post(
            f"/api/assessments/{assessment_id}/findings",
            json={
                "title": "Exposed debug endpoint",
                "severity": "high",
                "description": "The approved probe exposed a debug endpoint with sensitive configuration.",
                "remediation": "Remove the debug endpoint and restrict access to authorized administrators.",
                "intent_id": intent_id,
            },
        )
        assert finding.status_code == 201
        assert finding.json()["severity"] == "high"
        listed = client.get(f"/api/assessments/{assessment_id}/findings")
        assert listed.status_code == 200
        assert len(listed.json()) == 1
        report = client.get(f"/api/assessments/{assessment_id}/report")
        assert report.status_code == 200
        assert report.json()["client_name"] == "Acme Corp"
        assert "Exposed debug endpoint" in report.json()["markdown"]
        assert "SOW-123" in report.json()["markdown"]
