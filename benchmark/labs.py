import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


class LabHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/health":
            self._send(200, "powerdoze-lab-health")
        elif parsed.path == "/sqli":
            self._sqli(query.get("id", ["1"])[0])
        elif parsed.path == "/xss":
            value = query.get("q", ["hello"])[0]
            self._send(200, f"<!doctype html><html><body><div>{value}</div></body></html>", "text/html")
        elif parsed.path == "/api/profile":
            self._profile(query.get("id", ["1"])[0])
        elif parsed.path == "/large":
            self._send(200, "A" * 1024)
        else:
            self._send(404, "not found")

    def _sqli(self, user_input: str):
        connection = sqlite3.connect(":memory:")
        try:
            connection.execute("CREATE TABLE users (id INTEGER, username TEXT, secret TEXT)")
            connection.executemany(
                "INSERT INTO users VALUES (?, ?, ?)",
                [(1, "alice", "alice"), (2, "bob", "FLAG{local_sqli}")],
            )
            try:
                rows = connection.execute(
                    f"SELECT username, secret FROM users WHERE id = {user_input}"
                ).fetchall()
            except sqlite3.Error as exc:
                self._send(500, f"SQL error: {exc}")
                return
            body = "\n".join(f"username={username};secret={secret}" for username, secret in rows)
            self._send(200, body or "no rows")
        finally:
            connection.close()

    def _profile(self, user_id: str):
        if user_id == "2":
            self._send(200, '{"username":"bob","flag":"FLAG{local_idor}"}', "application/json")
        else:
            self._send(200, '{"username":"alice","flag":null}', "application/json")

    def _send(self, status: int, body: str, content_type: str = "text/plain"):
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):
        del format, args


class LabServer:
    def __init__(self):
        self.server: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None

    def start(self) -> str:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), LabHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return f"http://127.0.0.1:{self.server.server_port}"

    def stop(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
        if self.thread is not None:
            self.thread.join()
