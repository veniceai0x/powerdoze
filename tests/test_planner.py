import pytest

from app.planner import plan_assessment
from app.scope import ScopeError


def test_hostname_target_produces_scope_dns_and_http_intents():
    specs = plan_assessment("example.com", ["example.com"])
    assert [spec.tool for spec in specs] == ["scope_review", "dns_lookup", "http_probe"]


def test_url_target_produces_scope_and_http_intents():
    specs = plan_assessment("https://example.com/health", ["example.com"])
    assert [spec.tool for spec in specs] == ["scope_review", "http_probe"]
    assert specs[1].input["url"] == "https://example.com/health"


def test_planner_denies_target_outside_scope():
    with pytest.raises(ScopeError):
        plan_assessment("example.net", ["example.com"])
