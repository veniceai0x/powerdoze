from app.models import AssessmentCreate, FindingCreate


def test_graph_links_assets_intents_evidence_and_findings(orchestrator, assessment_data):
    assessment_id = orchestrator.create_assessment(AssessmentCreate(**assessment_data))
    detail = orchestrator.get_assessment(assessment_id)
    graph = orchestrator.get_graph(assessment_id)
    assert any(node["kind"] == "goal" for node in graph["nodes"])
    assert len([node for node in graph["nodes"] if node["kind"] == "intent"]) == 3
    assert any(asset["kind"] == "host" and asset["value"] == "example.com" for asset in graph["assets"])

    scope_intent = detail.intents[0]
    orchestrator.decide_intent(assessment_id, scope_intent.id, "approved", "operator")
    for intent in detail.intents[1:]:
        orchestrator.decide_intent(assessment_id, intent.id, "rejected", "operator")
    orchestrator.start_assessment(assessment_id)
    orchestrator.run_assessment(assessment_id)
    orchestrator.add_finding(
        assessment_id,
        FindingCreate(
            title="Test finding",
            severity="low",
            description="A test finding linked to the assessment graph.",
            remediation="Review the linked evidence and remediate the issue.",
            intent_id=scope_intent.id,
        ),
    )

    graph = orchestrator.get_graph(assessment_id)
    assert any(node["kind"] == "fact" for node in graph["nodes"])
    assert any(node["kind"] == "finding" for node in graph["nodes"])
    assert any(edge["relation"] == "yields" for edge in graph["edges"])
    assert any(edge["relation"] == "proves" for edge in graph["edges"])
    assert graph["anchors"]
