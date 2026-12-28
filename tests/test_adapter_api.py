import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from rb.adapters.api import ApiAdapter
from rb.adapters.base import AdapterError, AdapterUnavailable
from rb.cli import make_adapter
from tests.ui_fake_runner import png_bytes

KEY = "sk-test-secret-123"


class Fake:
    """A local OpenAI-compatible server. Records the last request, replies with `reply`."""
    def __init__(self, status=200, reply=None):
        outer = self
        self.status, self.last = status, None
        self.reply = reply if reply is not None else {"choices": [{"message": {"content": '{"ok": 1}'}}]}

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers["Content-Length"])
                outer.last = {"path": self.path, "auth": self.headers.get("Authorization"),
                              "body": json.loads(self.rfile.read(n))}
                out = json.dumps(outer.reply).encode()
                self.send_response(outer.status)
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def log_message(self, *a):
                pass

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_port}/v1"

    def close(self):
        self.srv.shutdown()


@pytest.fixture
def fake():
    f = Fake()
    yield f
    f.close()


@pytest.fixture
def img(tmp_path):
    p = tmp_path / "s.png"
    p.write_bytes(png_bytes(40, 80))
    return p


def env(monkeypatch, base, model="m1", key=KEY):
    monkeypatch.setenv("RB_API_KEY", key)
    monkeypatch.setenv("RB_API_BASE_URL", base)
    monkeypatch.setenv("RB_API_MODEL", model)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


def test_factory_returns_api_adapter():
    assert make_adapter("api").name == "api"


def test_sends_key_model_prompt_and_image_and_returns_text(fake, img, monkeypatch):
    env(monkeypatch, fake.base)
    assert json.loads(ApiAdapter().ask("Look", img, {"type": "object"})) == {"ok": 1}
    r = fake.last
    assert r["path"] == "/v1/chat/completions" and r["auth"] == f"Bearer {KEY}"
    assert r["body"]["model"] == "m1"
    parts = r["body"]["messages"][0]["content"]
    assert "Look" in parts[0]["text"] and "JSON Schema" in parts[0]["text"]
    assert parts[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_cli_model_overrides_env_model(fake, img, monkeypatch):
    env(monkeypatch, fake.base)
    ApiAdapter(model="other").ask("p", img, {})
    assert fake.last["body"]["model"] == "other"


def test_content_as_list_of_parts(img, monkeypatch):
    f = Fake(reply={"choices": [{"message": {"content": [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]}}]})
    try:
        env(monkeypatch, f.base)
        assert ApiAdapter().ask("p", img, {}) == "ab"
    finally:
        f.close()


def test_http_error_is_reported_and_never_leaks_the_key(img, monkeypatch):
    f = Fake(status=401, reply={"error": f"bad key {KEY}"})
    try:
        env(monkeypatch, f.base)
        with pytest.raises(AdapterError) as e:
            ApiAdapter().ask("p", img, {})
        assert "401" in str(e.value) and KEY not in str(e.value)
    finally:
        f.close()


def test_unexpected_answer_shape_is_an_error(img, monkeypatch):
    f = Fake(reply={"nope": 1})
    try:
        env(monkeypatch, f.base)
        with pytest.raises(AdapterError, match="unexpected"):
            ApiAdapter().ask("p", img, {})
    finally:
        f.close()


def test_unavailable_without_key_or_model(monkeypatch):
    for k in ("RB_API_KEY", "OPENAI_API_KEY", "RB_API_MODEL", "RB_API_BASE_URL"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(AdapterUnavailable, match="RB_API_KEY"):
        ApiAdapter().check()
    monkeypatch.setenv("RB_API_KEY", KEY)
    with pytest.raises(AdapterUnavailable, match="MODEL"):
        ApiAdapter().check()


def test_plain_http_to_a_remote_host_is_refused(monkeypatch):
    env(monkeypatch, "http://example.com/v1")
    with pytest.raises(AdapterUnavailable, match="https"):
        ApiAdapter().check()


def test_openai_api_key_is_a_fallback(monkeypatch):
    monkeypatch.delenv("RB_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    monkeypatch.setenv("RB_API_MODEL", "m1")
    monkeypatch.delenv("RB_API_BASE_URL", raising=False)
    ApiAdapter().check()
