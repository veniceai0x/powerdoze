import pytest

from app.models import AssessmentCreate
from app.orchestrator import Orchestrator, OrchestratorError

from conftest import FakeExecutor


def test_assessment_lifecycle_captures_evidence(orchestrator, assessment_data):
    assessment_id = orchestrator.create_assessment(AssessmentCreate(**assessment_data))
    detail = orchestrator.get_assessment(assessment_id)
    assert detail.status == "pending_approval"
    assert len(detail.intents) == 4
    with pytest.raises(OrchestratorError):
        orchestrator.start_assessment(assessment_id)
    scope_intent = detail.intents[0]
    orchestrator.decide_intent(assessment_id, scope_intent.id, "approved", "operator")
    for intent in detail.intents[1:]:
        orchestrator.decide_intent(assessment_id, intent.id, "rejected", "operator")
    orchestrator.start_assessment(assessment_id)
    orchestrator.run_assessment(assessment_id)
    final = orchestrator.get_assessment(assessment_id)
    assert final.status == "completed"
    assert len(final.evidence) == 1
    assert final.intents[0].status == "completed"
    assert [intent.status for intent in final.intents[1:]] == ["skipped", "skipped", "skipped"]


def test_worker_failure_marks_assessment_failed(db, settings, assessment_data):
    orchestrator = Orchestrator(db, settings, executor=FakeExecutor(fail=True))
    assessment_id = orchestrator.create_assessment(AssessmentCreate(**assessment_data))
    detail = orchestrator.get_assessment(assessment_id)
    for intent in detail.intents:
        decision = "approved" if intent.tool == "scope_review" else "rejected"
        orchestrator.decide_intent(assessment_id, intent.id, decision, "operator")
    orchestrator.start_assessment(assessment_id)
    orchestrator.run_assessment(assessment_id)
    final = orchestrator.get_assessment(assessment_id)
    assert final.status == "failed"
    assert final.intents[0].status == "failed"
    assert "simulated worker failure" in final.intents[0].error


def test_assessment_requires_known_scope(orchestrator, assessment_data):
    assessment_data["target"] = "outside.example"
    with pytest.raises(ValueError):
        orchestrator.create_assessment(AssessmentCreate(**assessment_data))
