import json
import stat
from pathlib import Path

import pytest

from rb.adapters.agy import AgyAdapter, build_command, extract_answer
from rb.adapters.base import AdapterError, AdapterUnavailable
from rb.cli import make_adapter

SCHEMA = {"type": "object"}


def fake_agy(tmp_path, monkeypatch, body: str) -> Path:
    """A stand-in `agy` on PATH. The real one is not installed here, so these tests only check our side."""
    b = tmp_path / "bin"
    b.mkdir()
    f = b / "agy"
    f.write_text("#!/usr/bin/env python3\n" + body)
    f.chmod(f.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{b}:/usr/bin:/bin")
    return f


def test_command_has_prompt_json_format_and_absolute_image(tmp_path):
    img = tmp_path / "s.png"
    img.write_bytes(b"x")
    cmd = build_command("Look", img)
    assert cmd[:2] == ["agy", "-p"] and cmd[-2:] == ["--output-format", "json"]
    assert str(img.resolve()) in cmd[2]


def test_factory_returns_agy_adapter():
    assert make_adapter("agy").name == "agy"


def test_missing_binary_is_unavailable(monkeypatch):
    monkeypatch.setenv("PATH", "/nonexistent")
    with pytest.raises(AdapterUnavailable):
        AgyAdapter().check()


@pytest.mark.parametrize("out,want", [
    ('{"response": " hi "}', "hi"),
    ('{"result": "a"}', "a"),
    ("plain text answer\n", "plain text answer"),
])
def test_extract_answer(out, want):
    assert extract_answer(out) == want


def test_extract_answer_error_envelope():
    with pytest.raises(AdapterError):
        extract_answer('{"error": "authentication required"}')


def test_ask_returns_the_answer_from_json_envelope(tmp_path, monkeypatch):
    fake_agy(tmp_path, monkeypatch, 'import json,sys\nprint(json.dumps({"response": json.dumps({"ok": 1})}))\n')
    img = tmp_path / "s.png"
    img.write_bytes(b"x")
    assert json.loads(AgyAdapter().ask("p", img, SCHEMA)) == {"ok": 1}


def test_ask_nonzero_exit_is_an_error_with_stderr(tmp_path, monkeypatch):
    fake_agy(tmp_path, monkeypatch, 'import sys\nsys.stderr.write("authentication required")\nsys.exit(2)\n')
    img = tmp_path / "s.png"
    img.write_bytes(b"x")
    with pytest.raises(AdapterError, match="authentication required"):
        AgyAdapter().ask("p", img, SCHEMA)


def test_ask_empty_answer_is_an_error(tmp_path, monkeypatch):
    fake_agy(tmp_path, monkeypatch, 'print("{}")\n')
    img = tmp_path / "s.png"
    img.write_bytes(b"x")
    with pytest.raises(AdapterError, match="empty"):
        AgyAdapter().ask("p", img, SCHEMA)


def test_ask_timeout_mentions_the_hang_hint(tmp_path, monkeypatch):
    fake_agy(tmp_path, monkeypatch, 'import time\ntime.sleep(5)\n')
    monkeypatch.setattr("rb.adapters.agy.TIMEOUT", 0.3)
    img = tmp_path / "s.png"
    img.write_bytes(b"x")
    with pytest.raises(AdapterError, match="may hang"):
        AgyAdapter().ask("p", img, SCHEMA)
