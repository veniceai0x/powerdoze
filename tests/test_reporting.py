import pytest

from app.models import AssessmentCreate, FindingCreate
from app.orchestrator import OrchestratorError


def test_client_report_includes_authorization_and_remediation(orchestrator, assessment_data):
    assessment_data.update(
        {
            "client_name": "Acme Corp",
            "authorization_reference": "SOW-123",
            "valid_from": "2026-01-01T00:00:00Z",
            "valid_to": "2026-12-31T23:59:59Z",
        }
    )
    assessment_id = orchestrator.create_assessment(AssessmentCreate(**assessment_data))
    detail = orchestrator.get_assessment(assessment_id)
    assert detail.client_name == "Acme Corp"
    assert detail.authorization_reference == "SOW-123"
    scope_intent = detail.intents[0]
    approved = orchestrator.decide_intent(assessment_id, scope_intent.id, "approved", "operator")
    assert approved.intents[0].approver == "operator"
    assert approved.intents[0].decided_at is not None
    finding = orchestrator.add_finding(
        assessment_id,
        FindingCreate(
            title="Exposed debug endpoint",
            severity="high",
            description="The approved probe exposed a debug endpoint with sensitive configuration.",
            remediation="Remove the debug endpoint and restrict access to authorized administrators.",
            intent_id=scope_intent.id,
        ),
    )
    assert finding.status == "open"
    assert len(orchestrator.list_findings(assessment_id)) == 1
    report = orchestrator.get_report(assessment_id)
    assert report.client_name == "Acme Corp"
    assert "Acme Corp" in report.markdown
    assert "SOW-123" in report.markdown
    assert "Exposed debug endpoint" in report.markdown
    assert "Remove the debug endpoint" in report.markdown
    assert "high" in report.markdown


def test_finding_requires_intent_from_same_assessment(orchestrator, assessment_data):
    first_id = orchestrator.create_assessment(AssessmentCreate(**assessment_data))
    second_data = {**assessment_data, "goal": "A second authorized assessment"}
    second_id = orchestrator.create_assessment(AssessmentCreate(**second_data))
    first_intent = orchestrator.get_assessment(first_id).intents[0]
    with pytest.raises(OrchestratorError):
        orchestrator.add_finding(
            second_id,
            FindingCreate(
                title="Cross assessment finding",
                severity="low",
                description="This finding must not link to another assessment intent.",
                remediation="Keep finding and intent identifiers within one assessment.",
                intent_id=first_intent.id,
            ),
        )


def test_assessment_validity_dates_are_validated(assessment_data):
    assessment_data["valid_from"] = "2026-12-31T00:00:00Z"
    assessment_data["valid_to"] = "2026-01-01T00:00:00Z"
    with pytest.raises(ValueError):
        AssessmentCreate(**assessment_data)
