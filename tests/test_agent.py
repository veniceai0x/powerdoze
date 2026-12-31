import json
from dataclasses import replace

import pytest

from app.agent import AgentError, chat, plan_with_agent, review_assessment
from app.models import AssessmentCreate
from app.orchestrator import Orchestrator, OrchestratorError


def test_plan_with_agent_validates_and_prepends_scope_review(monkeypatch, settings, assessment_data):
    monkeypatch.setattr(
        "app.agent.chat",
        lambda messages, settings: json.dumps(
            [
                {"tool": "dns_lookup", "input": {"hostname": "example.com"}, "label": "DNS"},
                {"tool": "http_probe", "input": {"url": "https://example.com"}, "label": "HTTP"},
            ]
        ),
    )
    specs = plan_with_agent(AssessmentCreate(**assessment_data), settings)
    assert [spec.tool for spec in specs] == ["scope_review", "dns_lookup", "http_probe"]
    assert specs[0].input["host"] == "example.com"


def test_plan_with_agent_rejects_unsupported_tool(monkeypatch, settings, assessment_data):
    monkeypatch.setattr(
        "app.agent.chat",
        lambda messages, settings: json.dumps(
            [{"tool": "shell", "input": {"command": "id"}, "label": "Command"}]
        ),
    )
    with pytest.raises(AgentError):
        plan_with_agent(AssessmentCreate(**assessment_data), settings)


def test_orchestrator_agentic_fallback(monkeypatch, orchestrator, assessment_data):
    settings = replace(orchestrator.settings, llm_url="http://llm.test")
    orchestrator = Orchestrator(orchestrator.db, settings, executor=orchestrator.executor)

    def fail(messages, settings):
        raise AgentError("model unavailable")

    monkeypatch.setattr("app.agent.chat", fail)
    assessment_id = orchestrator.create_assessment(
        AssessmentCreate(**{**assessment_data, "planner_mode": "agentic"})
    )
    detail = orchestrator.get_assessment(assessment_id)
    assert any("deterministic fallback" in event.message for event in detail.events)


def test_explicit_agentic_requires_llm(orchestrator, assessment_data):
    with pytest.raises(OrchestratorError):
        orchestrator.create_assessment(AssessmentCreate(**{**assessment_data, "planner_mode": "agentic"}))


def test_report_includes_agentic_review(monkeypatch, orchestrator, assessment_data):
    settings = replace(orchestrator.settings, llm_url="http://llm.test")
    orchestrator = Orchestrator(orchestrator.db, settings, executor=orchestrator.executor)
    assessment_id = orchestrator.create_assessment(
        AssessmentCreate(**{**assessment_data, "planner_mode": "deterministic"})
    )
    monkeypatch.setattr(
        "app.agent.chat",
        lambda messages, settings: json.dumps(
            {"summary": "Evidence is consistent", "recommendations": ["Retest after remediation"]}
        ),
    )
    detail = orchestrator.get_assessment(assessment_id)
    summary = review_assessment(detail, [], settings)
    assert "Evidence is consistent" in summary
    report = orchestrator.get_report(assessment_id)
    assert report.agent_summary is not None
    assert "Agentic review" in report.markdown
    assert "Retest after remediation" in report.markdown


def test_ollama_chat_needs_no_api_key(monkeypatch, settings):
    captured = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"message": {"content": "local summary"}}

    class Client:
        def __init__(self, *args, **kwargs):
            del args, kwargs

        def __enter__(self):
            return self

        def __exit__(self, *args):
            del args

        def post(self, url, json, headers):
            captured["url"] = url
            captured["json"] = json
            captured["headers"] = headers
            return Response()

    monkeypatch.setattr("app.agent.httpx.Client", Client)
    local_settings = replace(
        settings,
        llm_provider="ollama",
        llm_url="http://127.0.0.1:11434/api/chat",
        llm_api_key="",
    )
    result = chat([{"role": "user", "content": "hello"}], local_settings)
    assert result == "local summary"
    assert captured["json"]["stream"] is False
    assert "Authorization" not in captured["headers"]
