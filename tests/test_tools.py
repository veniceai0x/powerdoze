import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.scope import ScopeError
from app.tools import run_tool


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"powerdoze-loopback"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        del format, args


@pytest.fixture
def loopback_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_scope_review_records_authorized_host(settings):
    result = run_tool(
        "scope_review",
        {"input": {"target": "example.com", "host": "example.com"}, "scope": ["example.com"]},
        settings,
    )
    assert result["authorized"] is True
    assert result["host"] == "example.com"


def test_http_probe_reads_loopback_server(settings, loopback_url):
    result = run_tool(
        "http_probe",
        {"input": {"url": loopback_url}, "scope": ["127.0.0.1"]},
        settings,
    )
    assert result["status_code"] == 200
    assert result["body_preview"] == "powerdoze-loopback"


def test_http_probe_denies_out_of_scope_url_before_network(settings):
    with pytest.raises(ScopeError):
        run_tool(
            "http_probe",
            {"input": {"url": "http://example.com/"}, "scope": ["127.0.0.1"]},
            settings,
        )
