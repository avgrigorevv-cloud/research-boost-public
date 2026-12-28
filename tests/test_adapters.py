import json
import os
import struct
import zlib
from pathlib import Path

import pytest

import subprocess

from rb.adapters import claude as claude_mod
from rb.adapters.base import AdapterError, AdapterUnavailable
from rb.adapters.claude import ClaudeAdapter
from rb.adapters.claude import build_command as claude_build_command
from rb.adapters.codex import CodexAdapter, build_command
from rb.schema import RESPONSE_SCHEMA, parse_response
from tests.fakes import FakeAdapter


def test_build_command_has_image_and_readonly(tmp_path):
    cmd = build_command("hi", tmp_path / "a.png", tmp_path / "s.json")
    assert str(tmp_path / "a.png") in cmd
    assert cmd[cmd.index("-s") + 1] == "read-only"
    assert "--output-schema" in cmd
    disabled = [cmd[i + 1] for i, c in enumerate(cmd) if c == "--disable"]
    assert {"shell_tool", "unified_exec"} <= set(disabled)


def test_check_raises_when_missing(monkeypatch):
    monkeypatch.setenv("PATH", "")
    with pytest.raises(AdapterUnavailable, match="codex"):
        CodexAdapter().check()


def test_fake_adapter_records_and_exhausts():
    f = FakeAdapter(["a"])
    assert f.ask("p", Path("x.png"), {}) == "a"
    assert f.calls == [("p", Path("x.png"), {})]
    with pytest.raises(AssertionError, match="out of responses"):
        f.ask("p", Path("x.png"), {})


def _white_png(path: Path, size: int = 32) -> None:
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d))

    raw = b"".join(b"\x00" + b"\xff\xff\xff" * size for _ in range(size))
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


@pytest.mark.live
def test_live_codex_returns_json(tmp_path):
    img = tmp_path / "white.png"
    _white_png(img)
    a = CodexAdapter(model=os.environ.get("RB_CODEX_MODEL"))
    a.check()
    raw = a.ask(
        "The image shows a small white square. Describe it in the comment "
        "field, use action 'stop', note_type 'note'.",
        img,
        RESPONSE_SCHEMA,
    )
    json.loads(raw)
    assert parse_response(raw).comment


def test_claude_command_allows_only_read(tmp_path):
    img = tmp_path / "a.png"
    work = tmp_path / "work"
    work.mkdir()
    cmd = claude_build_command("hi", img, None, workdir=work, model="opus")
    assert cmd[cmd.index("--tools") + 1] == "Read"
    allowed = cmd[cmd.index("--allowedTools") + 1].split(",")
    assert allowed == [f"Read(/{img.resolve()})"]
    assert "Read" not in allowed
    assert cmd[cmd.index("--permission-mode") + 1] == "dontAsk"
    denied = cmd[cmd.index("--disallowedTools") + 1].split(",")
    assert {"Bash", "Edit", "Write", "WebFetch", "WebSearch"} <= set(denied)
    assert "Read" not in denied
    assert f"Read(/{work.resolve()}/**)" in denied
    assert cmd[cmd.index("--model") + 1] == "opus"
    assert cmd[cmd.index("--setting-sources") + 1] == "project"
    assert "--strict-mcp-config" in cmd and "--mcp-config" not in cmd
    assert "--disable-slash-commands" in cmd
    assert "--no-session-persistence" in cmd
    assert cmd[-2] == "--" and str(img) in cmd[-1]


def test_claude_check_raises_when_missing(monkeypatch):
    monkeypatch.setenv("PATH", "")
    with pytest.raises(AdapterUnavailable, match="claude"):
        ClaudeAdapter().check()


def test_claude_version_checks_first(monkeypatch):
    monkeypatch.setenv("PATH", "")
    with pytest.raises(AdapterUnavailable):
        ClaudeAdapter().version()


def _run_stub(monkeypatch, module, result=None, exc=None):
    seen = {}

    def fake_run(cmd, **kw):
        seen["cwd"] = Path(kw["cwd"])
        seen["env"] = kw.get("env")
        assert kw["stdin"] == subprocess.DEVNULL
        if exc:
            raise exc
        return result

    monkeypatch.setattr(module.subprocess, "run", fake_run)
    return seen


def _cp(code=0, out="", err=""):
    return subprocess.CompletedProcess([], code, out, err)


def test_claude_returns_result_from_envelope(monkeypatch, tmp_path):
    env = json.dumps({"type": "result", "is_error": False, "result": '{"a": 1}\n'})
    seen = _run_stub(monkeypatch, claude_mod, _cp(out=env))
    assert ClaudeAdapter().ask("p", tmp_path / "a.png", {}) == '{"a": 1}'
    assert not seen["cwd"].exists()


def test_claude_nonzero_exit_includes_truncated_stderr(monkeypatch, tmp_path):
    seen = _run_stub(monkeypatch, claude_mod, _cp(code=2, err="boom" + "x" * 5000))
    with pytest.raises(AdapterError, match="boom") as e:
        ClaudeAdapter().ask("p", tmp_path / "a.png", {})
    assert len(str(e.value)) < 2200
    assert not seen["cwd"].exists()


def test_claude_timeout_raises_adapter_error(monkeypatch, tmp_path):
    _run_stub(monkeypatch, claude_mod, exc=subprocess.TimeoutExpired("claude", 180))
    with pytest.raises(AdapterError, match="timed out"):
        ClaudeAdapter().ask("p", tmp_path / "a.png", {})


def test_claude_empty_answer_raises(monkeypatch, tmp_path):
    env = json.dumps({"type": "result", "is_error": False, "result": "  "})
    _run_stub(monkeypatch, claude_mod, _cp(out=env))
    with pytest.raises(AdapterError, match="empty answer"):
        ClaudeAdapter().ask("p", tmp_path / "a.png", {})


def test_claude_non_dict_json_raises(monkeypatch, tmp_path):
    _run_stub(monkeypatch, claude_mod, _cp(out="[1, 2]"))
    with pytest.raises(AdapterError, match="unexpected JSON"):
        ClaudeAdapter().ask("p", tmp_path / "a.png", {})


def test_claude_error_envelope_raises(monkeypatch, tmp_path):
    env = json.dumps({"type": "result", "is_error": True, "result": "Not logged in"})
    _run_stub(monkeypatch, claude_mod, _cp(out=env))
    with pytest.raises(AdapterError, match="Not logged in"):
        ClaudeAdapter().ask("p", tmp_path / "a.png", {})


def test_codex_error_paths(monkeypatch, tmp_path):
    from rb.adapters import codex as codex_mod
    seen = _run_stub(monkeypatch, codex_mod, _cp(code=1, err="boom" + "x" * 5000))
    with pytest.raises(AdapterError, match="boom") as e:
        CodexAdapter().ask("p", tmp_path / "a.png", {})
    assert len(str(e.value)) < 2200
    assert not seen["cwd"].exists()
    _run_stub(monkeypatch, codex_mod, exc=subprocess.TimeoutExpired("codex", 180))
    with pytest.raises(AdapterError, match="timed out"):
        CodexAdapter().ask("p", tmp_path / "a.png", {})
    _run_stub(monkeypatch, codex_mod, _cp(out="  "))
    with pytest.raises(AdapterError, match="empty answer"):
        CodexAdapter().ask("p", tmp_path / "a.png", {})
    monkeypatch.setenv("PATH", "")
    with pytest.raises(AdapterUnavailable):
        CodexAdapter().version()


@pytest.mark.live
def test_live_claude_returns_json(tmp_path):
    img = tmp_path / "white.png"
    _white_png(img)
    a = ClaudeAdapter(model=os.environ.get("RB_CLAUDE_MODEL"))
    a.check()
    raw = a.ask(
        "The image shows a small white square. Describe it in the comment "
        "field, use action 'stop', note_type 'note'.",
        img,
        RESPONSE_SCHEMA,
    )
    json.loads(raw)
    assert parse_response(raw).comment


def test_claude_records_model_seen_from_envelope(monkeypatch, tmp_path):
    env = json.dumps({"type": "result", "is_error": False, "result": "{}",
                      "modelUsage": {"claude-opus-4-x": {"inputTokens": 1}}})
    _run_stub(monkeypatch, claude_mod, _cp(out=env))
    a = ClaudeAdapter()
    a.ask("p", tmp_path / "a.png", {})
    assert a.last_model_seen == "claude-opus-4-x"


def test_claude_login_error_shows_envelope_result(monkeypatch, tmp_path):
    env = json.dumps({"type": "result", "is_error": True, "result": "Not logged in"})
    _run_stub(monkeypatch, claude_mod, _cp(code=1, out=env, err=""))
    with pytest.raises(AdapterError, match="Not logged in"):
        ClaudeAdapter().ask("p", tmp_path / "a.png", {})


def test_claude_nonjson_stdout_shown_when_stderr_empty(monkeypatch, tmp_path):
    _run_stub(monkeypatch, claude_mod, _cp(code=1, out="please login " + "y" * 900, err=""))
    with pytest.raises(AdapterError, match="please login") as e:
        ClaudeAdapter().ask("p", tmp_path / "a.png", {})
    assert len(str(e.value)) < 700


def test_codex_stdout_shown_when_stderr_empty(monkeypatch, tmp_path):
    from rb.adapters import codex as codex_mod
    _run_stub(monkeypatch, codex_mod, _cp(code=1, out="auth required", err=""))
    with pytest.raises(AdapterError, match="auth required"):
        CodexAdapter().ask("p", tmp_path / "a.png", {})
