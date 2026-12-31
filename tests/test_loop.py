import json
from dataclasses import replace

from app.models import AssessmentCreate
from app.orchestrator import Orchestrator


def test_agentic_loop_pauses_for_follow_up_approval(monkeypatch, orchestrator, assessment_data):
    responses = [
        [
            {"tool": "dns_lookup", "input": {"hostname": "example.com"}, "label": "DNS"},
            {"tool": "http_probe", "input": {"url": "https://example.com"}, "label": "HTTP"},
        ],
        [
            {"tool": "http_probe", "input": {"url": "https://example.com/follow-up"}, "label": "Follow up"},
        ],
        [],
    ]

    def fake_chat(messages, settings):
        return json.dumps(responses.pop(0))

    monkeypatch.setattr("app.agent.chat", fake_chat)
    settings = replace(orchestrator.settings, llm_url="http://llm.test")
    orchestrator = Orchestrator(orchestrator.db, settings, executor=orchestrator.executor)
    assessment_id = orchestrator.create_assessment(
        AssessmentCreate(**{**assessment_data, "planner_mode": "agentic"})
    )
    detail = orchestrator.get_assessment(assessment_id)
    scope_intent = detail.intents[0]
    orchestrator.decide_intent(assessment_id, scope_intent.id, "approved", "operator")
    for intent in detail.intents[1:]:
        orchestrator.decide_intent(assessment_id, intent.id, "rejected", "operator")
    orchestrator.start_assessment(assessment_id)
    orchestrator.run_assessment(assessment_id)

    paused = orchestrator.get_assessment(assessment_id)
    assert paused.status == "pending_approval"
    assert paused.loop_round == 1
    assert len(paused.intents) == 4
    follow_up = paused.intents[-1]
    assert follow_up.approval_status == "pending"

    orchestrator.decide_intent(assessment_id, follow_up.id, "approved", "operator")
    orchestrator.start_assessment(assessment_id)
    orchestrator.run_assessment(assessment_id)
    final = orchestrator.get_assessment(assessment_id)
    assert final.status == "completed"
    assert final.loop_round == 1
