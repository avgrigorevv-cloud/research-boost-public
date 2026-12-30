"""rb ui server: security checks, uploads, runs through a fake runner (never a real model)."""

import http.client
import json
import sys
import time
import uuid
from pathlib import Path

import pytest

import rb.cli as cli
from rb.report import save_run
from rb.types import Action, Run, StepRecord
from rb.ui import server as ui
from rb.ui.server import UIServer, explain_failure, model_status
from tests.ui_fake_runner import png_bytes

FAKE = str(Path(__file__).with_name("ui_fake_runner.py"))
RUN_NAME = "2026-12-01_claude_10-00-00"
OK = {"ok": True, "hint": ""}


def make_root(tmp_path: Path) -> Path:
    root = tmp_path / "root"
    run_dir = root / "runs" / RUN_NAME
    run_dir.mkdir(parents=True)
    run = Run(model="claude", cli_version="1", mode="html", persona="p", goal="Записаться к врачу",
              target="t", started="2026-12-01T10:00:00+00:00")
    for i in range(3):
        (run_dir / f"step_0{i}.png").write_bytes(png_bytes(40 + i, 80))
        run.steps.append(StepRecord(index=i, action=Action(type="open"), comment="", note_type="note",
                                    screenshot=run_dir / f"step_0{i}.png", candidate_count=0, status="ok"))
    save_run(run, run_dir)
    (root / "runs" / "not_a_run").mkdir()
    return root


@pytest.fixture
def srv(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_ARGS", str(tmp_path / "args.json"))
    monkeypatch.setenv("FAKE_DELAY", "0.01")
    s = UIServer(make_root(tmp_path), runner=[sys.executable, FAKE], status_fn=lambda m: OK)
    s.start_background()
    s.args_file = tmp_path / "args.json"
    yield s
    s.close()


def request(s, method, path, body=b"", headers=None, host=None, token=True):
    c = http.client.HTTPConnection("127.0.0.1", s.port, timeout=10)
    h = {"Host": host or f"127.0.0.1:{s.port}"}
    h.update(headers or {})
    c.request(method, (f"/{s.token}" if token else "") + path, body=body, headers=h)
    r = c.getresponse()
    data = r.read()
    c.close()
    return r.status, dict(r.getheaders()), data


def post_json(s, path, data, **kw):
    return request(s, "POST", path, json.dumps(data).encode(), {"Content-Type": "application/json"}, **kw)


def multipart(fields: dict, files: list[bytes]):
    b = uuid.uuid4().hex
    out = b""
    for k, v in fields.items():
        out += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    for i, data in enumerate(files):
        out += (f'--{b}\r\nContent-Disposition: form-data; name="files"; filename="../../evil{i}.png"\r\n'
                f"Content-Type: image/png\r\n\r\n").encode() + data + b"\r\n"
    return out + f"--{b}--\r\n".encode(), f"multipart/form-data; boundary={b}"


def upload(s, files, **fields):
    body, ctype = multipart({"source": "screens", "model": "claude", "thorough": "false", **fields}, files)
    return request(s, "POST", "/api/start", body, {"Content-Type": ctype})


def wait_state(s, pred, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        st = json.loads(request(s, "GET", "/api/state")[2])
        if pred(st):
            return st
        time.sleep(0.05)
    raise AssertionError(f"state not reached: {st}")


def finished(st):
    return st["phase"] in ("done", "stopped", "error")


def test_binds_to_localhost_only(srv):
    assert srv.httpd.server_address[0] == "127.0.0.1"
    assert srv.url == f"http://127.0.0.1:{srv.port}/{srv.token}/"
    assert len(srv.token) >= 32


def test_token_is_required_on_every_route(srv):
    for path in ("/", "/api/state", "/api/status", "/report", "/api/screen"):
        assert request(srv, "GET", path, token=False)[0] == 404
        assert request(srv, "GET", "/wrong" + path, token=False)[0] == 404
    assert request(srv, "POST", "/api/start", b"{}", {"Content-Type": "application/json"}, token=False)[0] == 404
    bad = srv.token[:-1] + ("A" if srv.token[-1] != "A" else "B")
    assert request(srv, "GET", f"/{bad}/", token=False)[0] == 404
    code, headers, body = request(srv, "GET", "/")
    assert code == 200 and "Research Boost".encode() in body
    assert "default-src 'none'" in headers["Content-Security-Policy"]
    assert headers["Referrer-Policy"] == "no-referrer"


def test_wrong_host_is_rejected(srv):
    for host in ("evil.example", f"evil.example:{srv.port}", f"127.0.0.1:{srv.port + 1}", f"0.0.0.0:{srv.port}"):
        assert request(srv, "GET", "/", host=host)[0] == 403
    assert request(srv, "GET", "/", host=f"localhost:{srv.port}")[0] == 200


def test_foreign_origin_is_rejected(srv):
    h = {"Content-Type": "application/json", "Origin": "http://evil.example"}
    assert request(srv, "POST", "/api/start", b"{}", h)[0] == 403
    h["Origin"] = f"http://localhost:{srv.port}"  # origin must match the Host it was loaded from
    assert request(srv, "POST", "/api/start", b"{}", h)[0] == 403
    h = {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}
    assert request(srv, "POST", "/api/start", b"{}", h)[0] == 403
    h = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{srv.port}"}
    code, _, body = request(srv, "POST", "/api/start", b"{}", h)
    assert code == 400 and "Выберите" in json.loads(body)["error"]


def test_post_accepts_only_json_or_multipart(srv):
    for ctype in ("text/plain", "application/x-www-form-urlencoded", ""):
        assert request(srv, "POST", "/api/start", b"source=run", {"Content-Type": ctype})[0] == 415


def test_upload_of_real_png_runs_and_cleans_up(srv):
    code, _, body = upload(srv, [png_bytes(30, 60), png_bytes(31, 60)])
    assert code == 200, body
    st = wait_state(srv, finished)
    assert st["phase"] == "done"
    assert st["result"] == {"total": 8, "critical": 2, "debt": 4, "minor": 2, "screens": 2, "errors": 0,
                            "stop_reason": "done", "repeat": 1}
    args = json.loads(srv.args_file.read_text())
    argv = args["argv"]
    assert "--quick" in argv and "--thorough" not in argv
    assert argv[argv.index("--model") + 1] == "claude"
    assert args["files"] == ["экран-01.png", "экран-02.png"]  # generated names, never the client's
    folder = Path(argv[argv.index("--folder") + 1])
    assert not folder.exists() and not folder.parent.exists()


def test_renamed_text_file_is_rejected_by_magic_bytes(srv):
    code, _, body = upload(srv, [png_bytes(), b"just some text, renamed to .png"])
    assert code == 400 and "PNG" in json.loads(body)["error"]
    assert json.loads(request(srv, "GET", "/api/state")[2])["phase"] == "idle"
    code, _, body = upload(srv, [b"\x89PNG\r\n\x1a\n" + b"broken"])
    assert code == 400 and "/" not in json.loads(body)["error"]


def test_upload_limits(srv):
    assert upload(srv, [])[0] == 400
    assert upload(srv, [png_bytes(10, 10)] * 13)[0] == 400
    big = png_bytes(10, 10) + b"\0" * (ui.MAX_FILE_BYTES + 1)
    code, _, body = upload(srv, [big])
    assert code == 400 and "15" in json.loads(body)["error"]
    code, _, _ = request(srv, "POST", "/api/start", b"x", {"Content-Type": "multipart/form-data; boundary=x",
                                                             "Content-Length": str(ui.MAX_BODY + 1)})
    assert code == 413


def test_ready_run_passes_thorough_and_must_be_listed(srv):
    for name in ("../runs", "not_a_run", f"{RUN_NAME}/..", "/etc", "x/y", ""):
        code, _, body = post_json(srv, "/api/start", {"source": "run", "run": name, "model": "claude"})
        assert code == 400, name
    code, _, _ = post_json(srv, "/api/start", {"source": "run", "run": RUN_NAME, "model": "codex", "thorough": True})
    assert code == 200
    st = wait_state(srv, finished)
    assert st["phase"] == "done" and st["passes"] == 3 and st["result"]["repeat"] == 3
    argv = json.loads(srv.args_file.read_text())["argv"]
    assert "--thorough" in argv and "--quick" not in argv
    assert Path(argv[argv.index("--run") + 1]).name == RUN_NAME


def test_figma_link_and_frames_are_validated(srv):
    base = {"source": "figma", "model": "claude"}
    for url, nodes in (("http://www.figma.com/proto/x", "1:2"), ("https://evil.example/figma.com", "1:2"),
                       ("https://www.figma.com/proto/x", "abc"), ("https://www.figma.com/proto/x", ""),
                       ("https://www.figma.com/proto/x", ",".join(f"1:{i}" for i in range(13)))):
        assert post_json(srv, "/api/start", {**base, "url": url, "nodes": nodes})[0] == 400
    url = "https://www.figma.com/proto/KEY/Prototype?node-id=1-2"
    assert post_json(srv, "/api/start", {**base, "url": url, "nodes": "1-2, 3:4"})[0] == 200
    wait_state(srv, finished)
    argv = json.loads(srv.args_file.read_text())["argv"]
    assert argv[argv.index("--figma") + 1] == url and argv[argv.index("--nodes") + 1] == "1:2,3:4"


def test_cli_model_and_model_are_validated(srv):
    base = {"source": "run", "run": RUN_NAME}
    assert post_json(srv, "/api/start", {**base, "model": "gpt"})[0] == 400
    for bad in ("--folder", "-x", "a b", "x" * 80):
        assert post_json(srv, "/api/start", {**base, "model": "claude", "cli_model": bad})[0] == 400
    assert post_json(srv, "/api/start", {**base, "model": "claude", "cli_model": "sonnet"})[0] == 200
    wait_state(srv, finished)
    argv = json.loads(srv.args_file.read_text())["argv"]
    assert argv[argv.index("--cli-model") + 1] == "sonnet"


def test_only_one_run_at_a_time_and_stop_ends_the_subprocess(srv, monkeypatch):
    monkeypatch.setenv("FAKE_HOLD", "2:1")
    assert upload(srv, [png_bytes(20, 20), png_bytes(21, 20)])[0] == 200
    st = wait_state(srv, lambda s: s["screen"] == 2)
    assert st["phase"] == "running" and st["total"] == 2 and st["has_screen"]
    code, headers, img = request(srv, "GET", "/api/screen")
    assert code == 200 and headers["Content-Type"] == "image/png" and img.startswith(b"\x89PNG")
    code, _, body = post_json(srv, "/api/start", {"source": "run", "run": RUN_NAME, "model": "claude"})
    assert code == 409 and "уже идет" in json.loads(body)["error"]
    assert post_json(srv, "/api/stop", {})[0] == 200
    st = wait_state(srv, finished)
    assert st["phase"] == "stopped"
    assert srv.job.proc.poll() is not None
    assert st["result"]["stop_reason"] == "interrupted" and st["result"]["screens"] == 1
    assert post_json(srv, "/api/stop", {})[0] == 400


def test_report_route_serves_only_audit_html_of_finished_run(srv):
    assert request(srv, "GET", "/report")[0] == 404
    upload(srv, [png_bytes(20, 20)])
    wait_state(srv, finished)
    code, headers, body = request(srv, "GET", "/report")
    assert code == 200 and body == (srv.report_dir / "audit.html").read_bytes()
    assert srv.report_dir.parent == srv.runs_dir.resolve()
    assert "script-src" in headers["Content-Security-Policy"] and "connect-src" not in headers["Content-Security-Policy"]
    for path in ("/report/audit.json", "/report/../runs", "/report/s1.png", "/report?f=audit.json",
                 "/audit.json", "/runs/" + RUN_NAME + "/run.json", "/../runs", "/report/"):
        code, _, body = request(srv, "GET", path)
        assert code == 404 or body == (srv.report_dir / "audit.html").read_bytes(), path
        assert b"audit.json" not in body or path == "/report?f=audit.json"


def test_failure_message_hides_stderr_paths_and_prompts(srv, monkeypatch):
    monkeypatch.setenv("FAKE_EXIT", "1")
    upload(srv, [png_bytes(20, 20)])
    st = wait_state(srv, finished)
    assert st["phase"] == "error"
    text = json.dumps(st, ensure_ascii=False)
    assert "/secret" not in text and "prompt" not in text and str(srv.root) not in text
    assert st["message"].startswith("Проверка не удалась")


def test_page_and_state_never_show_absolute_paths(srv):
    page = request(srv, "GET", "/")[2].decode()
    assert str(srv.root) not in page and RUN_NAME not in page  # the page lists no past runs
    assert "not_a_run" not in page
    upload(srv, [png_bytes(20, 20)])
    st = wait_state(srv, finished)
    assert str(srv.root) not in json.dumps(st) and "/tmp" not in json.dumps(st)


def test_server_close_stops_run_and_deletes_uploads(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_HOLD", "1:1")
    monkeypatch.setenv("FAKE_ARGS", str(tmp_path / "args.json"))
    s = UIServer(make_root(tmp_path), runner=[sys.executable, FAKE], status_fn=lambda m: OK)
    s.start_background()
    assert upload(s, [png_bytes(20, 20)])[0] == 200
    wait_state(s, lambda st: st["screen"] == 1)
    tmp = s.job.tmp
    assert tmp.exists()
    s.close()
    assert s.job.proc.poll() is not None
    deadline = time.time() + 5
    while tmp.exists() and time.time() < deadline:
        time.sleep(0.05)
    assert not tmp.exists()


def test_status_route_uses_status_fn(srv):
    srv.status_fn = lambda m: {"ok": m == "claude", "hint": "" if m == "claude" else ui.LOGIN_HINT.get(m, "")}
    body = json.loads(post_json(srv, "/api/status", {})[2])
    assert body["models"]["codex"] == {"ok": False, "hint": "Войдите командой codex login"}
    assert body["models"]["claude"]["ok"] is True


def test_model_status_hints(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert "codex login" in model_status("codex")["hint"]

    class R:
        returncode, stdout, stderr = 1, "Not logged in", ""
    monkeypatch.setattr("shutil.which", lambda name: "/bin/" + name)
    monkeypatch.setattr(ui.subprocess, "run", lambda *a, **k: R())
    assert model_status("codex") == {"ok": False, "hint": "Войдите командой codex login"}
    R.returncode, R.stdout = 0, '{"loggedIn": true}'
    assert model_status("claude") == {"ok": True, "hint": ""}


def test_explain_failure_is_plain_text():
    assert "Установите" in explain_failure(1, "codex not found on PATH")
    assert "Figma" in explain_failure(2, "Ни один кадр Figma не отрисовался")
    assert "/x" not in explain_failure(1, "Traceback /x/y.py")


def test_rb_ui_command_is_parsed():
    a = cli.build_parser().parse_args(["ui", "--no-open"])
    assert a.command == "ui" and a.no_open and a.port == 0


# prototype: rb run, then rb audit of that run
URL = "https://www.figma.com/proto/KEY/Prototype?node-id=1-2"
PERSONA = "Анна, 34 года, премиум-тариф, секретное описание"
PROTO = {"source": "proto", "model": "claude", "url": URL, "persona": PERSONA, "goal": "Записаться к врачу"}


def audit_dirs(s):
    return sorted(d for d in s.runs_dir.iterdir() if "_audit_" in d.name)


def test_prototype_walks_then_audits_the_new_run(srv):
    code, _, body = post_json(srv, "/api/start", {**PROTO, "max_steps": 12})
    assert code == 200, body
    st = wait_state(srv, finished)
    assert st["phase"] == "done" and st["kind"] == "proto" and st["stage"] == 2
    assert st["result"] == {"total": 16, "critical": 4, "debt": 8, "minor": 4, "screens": 4, "errors": 0,
                            "stop_reason": "done", "repeat": 1}
    assert st["walk_steps"] == 4 and st["has_walk"] and st["has_report"]
    run = json.loads(Path(str(srv.args_file) + ".run.json").read_text())
    argv = run["argv"]
    assert argv[0] == "run" and f"--target={URL}" in argv and "--goal=Записаться к врачу" in argv
    assert argv[argv.index("--max-steps") + 1] == "12" and argv[argv.index("--model") + 1] == "claude"
    assert run["persona"].strip() == PERSONA
    assert not Path(run["persona_file"]).exists() and not Path(run["persona_file"]).parent.exists()
    audit = json.loads(srv.args_file.read_text())["argv"]
    assert Path(audit[audit.index("--run") + 1]) == srv.walk_dir and "--quick" in audit
    assert srv.walk_dir.parent == srv.runs_dir.resolve() and srv.walk_dir.name != RUN_NAME
    code, headers, page = request(srv, "GET", "/walk")
    assert code == 200 and page == (srv.walk_dir / "report.html").read_bytes()
    assert "connect-src" not in headers["Content-Security-Policy"]
    assert request(srv, "GET", "/report")[2] == (srv.report_dir / "audit.html").read_bytes()
    for path in ("/walk/run.json", "/walk/../report", "/walk?f=run.json", "/walk/step_00.png"):
        code, _, body = request(srv, "GET", path)
        assert code == 404 or body == (srv.walk_dir / "report.html").read_bytes(), path


def test_prototype_link_is_validated_server_side(srv):
    bad = ["", "file:///etc/passwd", "javascript:alert(1)", "data:text/html,hi", "ftp://example.com/x",
           "https://user:pass@example.com/x", "https://user@example.com/x", "https://example.com/a b",
           "https://example.com/\x00", "https://example.com/\nx", "https://example.com/\tx", "http://",
           "https://example.com:99999/", "https://" + "a" * 2000 + ".com", "example.com", "//example.com/x",
           "https://example.com\\@evil.com/", "https://example.com/app", "http://localhost:3000/app"]
    for url in bad:
        code, _, body = post_json(srv, "/api/start", {**PROTO, "url": url})
        msg = json.loads(body)["error"]
        assert code == 400 and "ссылк" in msg.lower(), url
        assert len(url) < 10 or url not in msg
    assert json.loads(request(srv, "GET", "/api/state")[2])["phase"] == "idle"
    assert not (srv.args_file.parent / "args.json.run.json").exists()
    assert ui.is_figma_url(URL) and not ui.is_figma_url("https://example.com/app")


def test_prototype_persona_goal_and_steps_are_validated(srv):
    cases = [({"persona": ""}, "пользователь"), ({"persona": "   "}, "пользователь"),
             ({"persona": "x" * 4001}, "4000"), ({"persona": "a\x00b"}, "символ"),
             ({"goal": ""}, "цель"), ({"goal": "x" * 301}, "300"), ({"goal": "a\nb"}, "строк"),
             ({"max_steps": 2}, "от 3 до 30"), ({"max_steps": 31}, "от 3 до 30"), ({"max_steps": "abc"}, "от 3"),
             ({"max_steps": True}, "от 3"), ({"max_steps": "15; rm -rf /"}, "от 3"), ({"max_steps": -5}, "от 3")]
    for change, words in cases:
        code, _, body = post_json(srv, "/api/start", {**PROTO, **change})
        msg = json.loads(body)["error"]
        assert code == 400 and words in msg.lower(), (change, msg)
        assert PERSONA not in msg and URL not in msg
    assert post_json(srv, "/api/start", {**PROTO, "persona": "x" * 4000, "goal": "-" * 300, "max_steps": "30"})[0] == 200
    wait_state(srv, finished)
    argv = json.loads(Path(str(srv.args_file) + ".run.json").read_text())["argv"]
    assert "--goal=" + "-" * 300 in argv  # a goal that looks like a flag stays one value


def test_prototype_failure_hides_link_persona_and_stderr(srv, monkeypatch):
    monkeypatch.setenv("FAKE_RUN_EXIT", "1")
    assert post_json(srv, "/api/start", PROTO)[0] == 200
    st = wait_state(srv, finished)
    text = json.dumps(st, ensure_ascii=False)
    assert st["phase"] == "error" and st["message"].startswith("Не удалось пройти прототип")
    for secret in (URL, "KEY", PERSONA, "секретное", "/secret", "persona text", str(srv.root)):
        assert secret not in text
    assert not st["has_walk"] and not audit_dirs(srv)
    run = json.loads(Path(str(srv.args_file) + ".run.json").read_text())
    assert not Path(run["persona_file"]).exists()


def test_walk_without_screens_does_not_start_the_audit(srv, monkeypatch):
    monkeypatch.setenv("FAKE_RUN_STEPS", "0")
    assert post_json(srv, "/api/start", PROTO)[0] == 200
    st = wait_state(srv, finished)
    assert st["phase"] == "error" and st["message"] == ui.ERR_NO_SCREENS and st["stage"] == 1
    assert not audit_dirs(srv) and not srv.args_file.exists()


def test_stop_during_the_walk_keeps_it_and_skips_the_audit(srv, monkeypatch):
    monkeypatch.setenv("FAKE_RUN_HOLD", "2")
    assert post_json(srv, "/api/start", {**PROTO, "max_steps": 15})[0] == 200
    st = wait_state(srv, lambda s: s["step"] == 2)
    assert st["phase"] == "running" and st["stage"] == 1 and st["max_steps"] == 15 and st["has_screen"]
    code, headers, img = request(srv, "GET", "/api/screen")
    assert code == 200 and img.startswith(b"\x89PNG")
    code, _, body = post_json(srv, "/api/start", PROTO)
    assert code == 409 and "уже идет" in json.loads(body)["error"]
    assert post_json(srv, "/api/stop", {})[0] == 200
    st = wait_state(srv, finished)
    assert st["phase"] == "stopped" and st["result"] is None and st["has_walk"] and not st["has_report"]
    assert srv.job.proc.poll() is not None and not audit_dirs(srv)
    assert json.loads((srv.walk_dir / "run.json").read_text())["stop_reason"] == "interrupted"
    assert request(srv, "GET", "/walk")[0] == 200 and request(srv, "GET", "/report")[0] == 404
    assert not Path(json.loads(Path(str(srv.args_file) + ".run.json").read_text())["persona_file"]).exists()


def test_stop_during_the_audit_keeps_both_reports(srv, monkeypatch):
    monkeypatch.setenv("FAKE_HOLD", "2:1")
    assert post_json(srv, "/api/start", PROTO)[0] == 200
    st = wait_state(srv, lambda s: s["stage"] == 2 and s["screen"] == 2)
    assert st["total"] == 4 and st["has_screen"] and st["has_walk"]
    assert request(srv, "GET", "/api/screen")[0] == 200
    assert post_json(srv, "/api/stop", {})[0] == 200
    st = wait_state(srv, finished)
    assert st["phase"] == "stopped" and st["result"]["screens"] == 1 and st["has_walk"] and st["has_report"]
    assert srv.job.proc.poll() is not None


def test_walk_route_serves_only_runs_this_server_made(srv):
    assert request(srv, "GET", "/walk")[0] == 404
    assert post_json(srv, "/api/start", {"source": "run", "run": RUN_NAME, "model": "claude"})[0] == 200
    st = wait_state(srv, finished)
    assert st["phase"] == "done" and not st["has_walk"]
    assert request(srv, "GET", "/walk")[0] == 404  # an old run is audited, its report.html is not served
    (srv.runs_dir / RUN_NAME / "report.html").write_text("old")
    assert request(srv, "GET", "/walk")[0] == 404


def test_subprocesses_never_use_a_shell(srv, monkeypatch):
    seen = []
    real = ui.subprocess.Popen

    def spy(cmd, **kw):
        seen.append((cmd, kw))
        return real(cmd, **kw)
    monkeypatch.setattr(ui.subprocess, "Popen", spy)
    assert post_json(srv, "/api/start", PROTO)[0] == 200
    wait_state(srv, finished)
    assert len(seen) == 2
    for cmd, kw in seen:
        assert isinstance(cmd, list) and not kw.get("shell")
    assert "shell=True" not in Path(ui.__file__).read_text()


def test_audiences_are_listed_with_titles(tmp_path):
    folder = tmp_path / "audiences"
    folder.mkdir()
    (folder / "b.md").write_text("# Аудитория: клиенты сервиса\n\nТекст", encoding="utf-8")
    (folder / "a.md").write_text("\n\nПросто первая строка\nещё", encoding="utf-8")
    (folder / "skip.txt").write_text("x")
    got = ui.list_audiences(folder)
    assert [a["name"] for a in got] == ["a.md", "b.md"]
    assert got[0]["title"] == "Просто первая строка" and got[1]["title"] == "Аудитория: клиенты сервиса"
    assert got[1]["text"].endswith("Текст")
    assert ui.list_audiences(tmp_path / "missing") == []


def test_page_reads_neither_audiences_nor_past_runs(srv):
    (srv.root / "audiences").mkdir()
    (srv.root / "audiences" / "p.md").write_text("# Пенсионеры\n\nописание", encoding="utf-8")
    page = request(srv, "GET", "/")[2].decode()
    assert "Пенсионеры" not in page and "описание" not in page and str(srv.root) not in page
    assert RUN_NAME not in page and "Записаться к врачу" not in page


def test_prototype_can_be_an_uploaded_html_file(srv):
    body, ctype = multipart({"source": "proto", "model": "claude", "thorough": "false", "persona": PERSONA,
                             "goal": "Записаться к врачу", "max_steps": "12"},
                            ["<html><body><button>Далее</button></body></html>".encode()])
    code, _, resp = request(srv, "POST", "/api/start", body, {"Content-Type": ctype})
    assert code == 200, resp
    st = wait_state(srv, finished)
    assert st["phase"] == "done" and st["kind"] == "proto"
    argv = json.loads(Path(str(srv.args_file) + ".run.json").read_text())["argv"]
    target = next(a for a in argv if a.startswith("--target="))[len("--target="):]
    assert target.endswith("prototype.html") and not target.startswith("http")


def test_prototype_upload_rejects_two_files_and_binary_data(srv):
    for files in ([b"<html></html>", b"<html></html>"], [b"\x89PNG\r\n\x1a\n\x00\x00binary"]):
        body, ctype = multipart({"source": "proto", "model": "claude", "thorough": "false", "persona": PERSONA,
                                 "goal": "Цель", "max_steps": "12"}, files)
        code, _, _ = request(srv, "POST", "/api/start", body, {"Content-Type": ctype})
        assert code == 400
