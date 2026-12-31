import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.scope import ScopeError
from app.tools import run_tool


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/openapi.yaml":
            body = json.dumps(
                {
                    "openapi": "3.0.1",
                    "info": {"title": "Test API"},
                    "paths": {"/users": {"get": {}}, "/eval": {"post": {}}},
                }
            ).encode()
            self._send(200, body, "application/yaml")
        elif self.path == "/headers":
            self._send(200, b"ok", "text/plain")
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self):
        if self.path == "/graphql":
            length = int(self.headers.get("Content-Length", "0"))
            self.rfile.read(length)
            body = json.dumps(
                {
                    "data": {
                        "__schema": {
                            "queryType": {"name": "Query"},
                            "mutationType": None,
                            "subscriptionType": None,
                            "types": [{"name": "Query", "kind": "OBJECT"}],
                        }
                    }
                }
            ).encode()
            self._send(200, body, "application/json")
        else:
            self._send(404, b"not found", "text/plain")

    def _send(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        del format, args


@pytest.fixture
def bug_lab():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_header_check(settings, bug_lab):
    result = run_tool(
        "header_check",
        {"input": {"url": bug_lab + "/headers"}, "scope": ["127.0.0.1"]},
        settings,
    )
    assert result["status_code"] == 200
    assert "content-security-policy" in result["missing_headers"]


def test_openapi_review(settings, bug_lab):
    result = run_tool(
        "openapi_review",
        {"input": {"url": bug_lab + "/openapi.yaml"}, "scope": ["127.0.0.1"]},
        settings,
    )
    assert result["path_count"] == 2
    assert result["potential_issues"] == ["No security schemes declared"]
    assert result["paths"][0]["methods"] == ["GET"]


def test_graphql_introspection(settings, bug_lab):
    result = run_tool(
        "graphql_introspection",
        {"input": {"url": bug_lab + "/graphql"}, "scope": ["127.0.0.1"]},
        settings,
    )
    assert result["introspection_enabled"] is True
    assert result["query_type"] == "Query"
    assert result["type_count"] == 1


def test_new_tools_enforce_scope(settings):
    with pytest.raises(ScopeError):
        run_tool(
            "openapi_review",
            {"input": {"url": "http://example.com/openapi.yaml"}, "scope": ["127.0.0.1"]},
            settings,
        )
