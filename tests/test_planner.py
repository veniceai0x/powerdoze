import pytest

from app.planner import plan_assessment
from app.scope import ScopeError


def test_hostname_target_produces_scope_dns_and_http_intents():
    specs = plan_assessment("example.com", ["example.com"])
    assert [spec.tool for spec in specs] == ["scope_review", "dns_lookup", "http_probe", "header_check"]


def test_url_target_produces_scope_and_http_intents():
    specs = plan_assessment("https://example.com/health", ["example.com"])
    assert [spec.tool for spec in specs] == ["scope_review", "http_probe", "header_check"]
    assert specs[1].input["url"] == "https://example.com/health"


def test_openapi_target_adds_openapi_review():
    specs = plan_assessment("https://example.com/openapi.yaml", ["example.com"])
    assert "openapi_review" in [spec.tool for spec in specs]


def test_graphql_target_adds_introspection():
    specs = plan_assessment("https://example.com/graphql", ["example.com"])
    assert "graphql_introspection" in [spec.tool for spec in specs]


def test_planner_denies_target_outside_scope():
    with pytest.raises(ScopeError):
        plan_assessment("example.net", ["example.com"])
