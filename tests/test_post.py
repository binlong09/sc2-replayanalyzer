import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from sc2ra.post import PostError, post_report


class _Handler(BaseHTTPRequestHandler):
    received: list[dict] = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        _Handler.received.append({
            "path": self.path,
            "auth": self.headers.get("Authorization"),
            "json": json.loads(body),
        })
        if self.path == "/reject":
            self.send_response(401)
            self.end_headers()
            self.wfile.write(b'{"error":"bad token"}')
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok": true, "id": "abc"}')

    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def server():
    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_post_success_with_token(server):
    res = post_report(f"{server}/api/ingest", {"replay_hash": "x", "n": 1}, token="s3cret")
    assert res == {"ok": True, "id": "abc"}
    last = _Handler.received[-1]
    assert last["auth"] == "Bearer s3cret"
    assert last["json"]["replay_hash"] == "x"


def test_post_http_error_raises(server):
    with pytest.raises(PostError, match="401"):
        post_report(f"{server}/reject", {})


def test_post_unreachable_raises():
    with pytest.raises(PostError, match="cannot reach"):
        post_report("http://127.0.0.1:9/api/ingest", {}, timeout_s=2)
