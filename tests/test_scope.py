import pytest

from app.scope import Scope, ScopeError, normalize_host, target_host


def test_scope_allows_exact_host_and_denies_sibling():
    scope = Scope(["Example.COM"])
    assert scope.allows("example.com")
    assert scope.allows("EXAMPLE.COM.")
    assert not scope.allows("api.example.com")
    assert not scope.allows("example.net")


def test_wildcard_matches_subdomains_only():
    scope = Scope(["*.example.com"])
    assert scope.allows("api.example.com")
    assert not scope.allows("example.com")
    assert not scope.allows("example.net")


def test_scope_rejects_url_credentials():
    scope = Scope(["example.com"])
    with pytest.raises(ScopeError):
        scope.require_url("https://user:password@example.com/")


def test_target_host_accepts_hostname_and_url():
    assert target_host("Example.com") == "example.com"
    assert target_host("https://api.example.com/path") == "api.example.com"


def test_normalize_host_rejects_invalid_values():
    with pytest.raises(ScopeError):
        normalize_host("bad/host")
