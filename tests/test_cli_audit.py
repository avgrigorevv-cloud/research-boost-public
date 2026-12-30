import json
import struct
import zlib

import pytest

import rb.cli as cli
from rb.adapters.base import AdapterUnavailable
from rb.heuristics.catalog import rule_ids
from tests.fakes import FakeAdapter, checklist_answer

RID = sorted(rule_ids())[0]
GOOD = checklist_answer(RID)


def _png(w=100, h=80):
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    chunk = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))
    return b"\x89PNG\r\n\x1a\n" + chunk


def _folder(tmp_path, n=2):
    d = tmp_path / "shots"
    d.mkdir()
    for i in range(n):
        (d / f"{i}.png").write_bytes(_png(100 + i, 80))
    return d


def _patch(monkeypatch, adapter):
    monkeypatch.setattr(cli, "make_adapter", lambda name, cli_model=None: adapter)


def test_audit_requires_exactly_one_source(tmp_path):
    base = ["audit", "--model", "codex", "--out", str(tmp_path)]
    for extra in ([], ["--run", "a", "--folder", "b"]):
        with pytest.raises(SystemExit) as e:
            cli.main(base + extra)
        assert e.value.code == 2


def test_missing_binary_exits_1_before_reading_screens(tmp_path, monkeypatch, capsys):
    class Missing(FakeAdapter):
        def check(self):
            raise AdapterUnavailable("codex not found on PATH")

    _patch(monkeypatch, Missing([]))
    def boom(*a, **k):
        raise AssertionError("must not be called")

    for name in ("folder_screens", "run_screens", "audit_screens"):
        monkeypatch.setattr(cli, name, boom)
    for flag in ("--folder", "--run"):
        code = cli.main(["audit", flag, str(tmp_path / "nope"), "--model", "codex", "--out", str(tmp_path)])
        assert code == 1
        assert "codex" in capsys.readouterr().err


def test_source_error_exits_2_with_message(tmp_path, monkeypatch, capsys):
    _patch(monkeypatch, FakeAdapter([]))
    code = cli.main(["audit", "--folder", str(tmp_path / "nope"), "--model", "codex", "--out", str(tmp_path)])
    assert code == 2
    assert "nope" in capsys.readouterr().err
    f = tmp_path / "file.txt"
    f.write_text("x")
    assert cli.main(["audit", "--folder", str(f), "--model", "codex", "--out", str(tmp_path)]) == 2


def test_audit_end_to_end_with_fake_adapter(tmp_path, monkeypatch, capsys):
    folder = _folder(tmp_path)
    _patch(monkeypatch, FakeAdapter([GOOD, GOOD]))
    out = tmp_path / "out"
    assert cli.main(["audit", "--folder", str(folder), "--model", "claude", "--out", str(out)]) == 0
    dirs = list(out.iterdir())
    assert len(dirs) == 1 and "_audit_claude_" in dirs[0].name
    assert (dirs[0] / "audit.json").exists() and (dirs[0] / "audit.html").exists()
    printed = capsys.readouterr().out
    assert str(dirs[0] / "audit.html") in printed
    data = json.loads((dirs[0] / "audit.json").read_text(encoding="utf-8"))
    assert data["source"] == "папка shots"


def test_audit_interrupt_saves_partial_and_returns_130(tmp_path, monkeypatch, capsys):
    folder = _folder(tmp_path)

    class Interrupting(FakeAdapter):
        def ask(self, prompt, image, schema):
            raise KeyboardInterrupt

    _patch(monkeypatch, Interrupting([]))
    out = tmp_path / "out"
    assert cli.main(["audit", "--folder", str(folder), "--model", "codex", "--out", str(out)]) == 130
    d = next(out.iterdir())
    assert (d / "audit.json").exists() and (d / "audit.html").exists()
    assert "audit.html" in capsys.readouterr().out


def test_audit_dir_is_self_contained(tmp_path, monkeypatch):
    folder = _folder(tmp_path)
    _patch(monkeypatch, FakeAdapter([GOOD, GOOD]))
    out = tmp_path / "out"
    assert cli.main(["audit", "--folder", str(folder), "--model", "claude", "--out", str(out)]) == 0
    d = next(out.iterdir())
    text = (d / "audit.json").read_text(encoding="utf-8")
    assert '"/' not in text
    assert (d / "s1.png").exists() and (d / "s2.png").exists()
    html = (d / "audit.html").read_text(encoding="utf-8")
    assert html.count('src="data:image/png;base64,') == 2 and 'src="s1.png"' not in html
    assert "/Users/" not in html and str(tmp_path) not in html
    from rb.audit.store import load_audit
    run = load_audit(d)
    assert all(sa.screen.image.is_file() for sa in run.screens)


def test_audit_crash_keeps_finished_screens_and_exits_1(tmp_path, monkeypatch, capsys):
    folder = _folder(tmp_path, 3)

    class Crashing(FakeAdapter):
        def ask(self, prompt, image, schema):
            if len(self.calls) == 1:
                raise RuntimeError("kaboom")
            return super().ask(prompt, image, schema)

    _patch(monkeypatch, Crashing([GOOD]))
    out = tmp_path / "out"
    assert cli.main(["audit", "--folder", str(folder), "--model", "codex", "--out", str(out)]) == 1
    d = next(out.iterdir())
    data = json.loads((d / "audit.json").read_text(encoding="utf-8"))
    assert data["stop_reason"] == "crashed" and len(data["screens"]) == 1
    assert (d / "audit.html").exists() and (d / "s1.png").exists()
    cap = capsys.readouterr()
    assert "kaboom" in cap.err and "audit.html" in cap.out


def _failing_copy(monkeypatch):
    real = cli.shutil.copyfile

    def copy(src, dst, *a, **k):
        if "s2" in str(dst):
            raise OSError("disk full")
        return real(src, dst, *a, **k)

    monkeypatch.setattr(cli.shutil, "copyfile", copy)


def test_copy_failure_on_normal_path_still_writes_report(tmp_path, monkeypatch, capsys):
    folder = _folder(tmp_path)
    _patch(monkeypatch, FakeAdapter([GOOD, GOOD]))
    _failing_copy(monkeypatch)
    out = tmp_path / "out"
    assert cli.main(["audit", "--folder", str(folder), "--model", "codex", "--out", str(out)]) == 0
    d = next(out.iterdir())
    assert (d / "audit.json").exists() and (d / "audit.html").exists()
    assert "s2" in capsys.readouterr().err


def test_copy_failure_on_crash_path_still_saves_partial(tmp_path, monkeypatch, capsys):
    folder = _folder(tmp_path, 3)

    class Crashing(FakeAdapter):
        def ask(self, prompt, image, schema):
            if len(self.calls) == 2:
                raise RuntimeError("kaboom")
            return super().ask(prompt, image, schema)

    _patch(monkeypatch, Crashing([GOOD, GOOD]))
    _failing_copy(monkeypatch)
    out = tmp_path / "out"
    assert cli.main(["audit", "--folder", str(folder), "--model", "codex", "--out", str(out)]) == 1
    d = next(out.iterdir())
    assert (d / "audit.json").exists() and (d / "audit.html").exists()
    assert "s2" in capsys.readouterr().err


def test_prompt_and_repeat_flags_reach_the_audit(tmp_path, monkeypatch):
    folder = _folder(tmp_path, 1)
    _patch(monkeypatch, FakeAdapter([]))
    seen = {}

    def fake_audit(adapter, screens, source, out_dir, prompt_version, repeat, **kw):
        seen.update(prompt_version=prompt_version, repeat=repeat)
        from rb.audit.types import AuditRun
        return AuditRun("fake", None, "0", source, "v", "now", stop_reason="done")

    monkeypatch.setattr(cli, "audit_screens", fake_audit)
    out = tmp_path / "out"
    assert cli.main(["audit", "--folder", str(folder), "--model", "claude", "--out", str(out),
                     "--prompt", "checklist-1", "--repeat", "3"]) == 0
    assert seen == {"prompt_version": "checklist-1", "repeat": 3}
    assert cli.main(["audit", "--folder", str(folder), "--model", "claude", "--out", str(out), "--repeat", "0"]) == 2


def test_audit_prints_progress_lines_for_rb_ui(tmp_path, monkeypatch, capsys):
    folder = _folder(tmp_path)
    _patch(monkeypatch, FakeAdapter([GOOD] * 6))
    assert cli.main(["audit", "--folder", str(folder), "--model", "claude", "--out", str(tmp_path / "o"),
                     "--thorough"]) == 0
    lines = [l for l in capsys.readouterr().out.splitlines() if l.startswith("[progress]")]
    assert lines == [f"[progress] screen {s}/2 pass {p}/3" for s in (1, 2) for p in (1, 2, 3)]


def test_audit_from_an_html_page(tmp_path, monkeypatch):
    page = tmp_path / "proto.html"
    page.write_text("<body><h1>Запись к врачу</h1><button>Далее</button></body>", encoding="utf-8")
    _patch(monkeypatch, FakeAdapter([GOOD]))
    out = tmp_path / "out"
    assert cli.main(["audit", "--html", str(page), "--model", "claude", "--quick", "--out", str(out)]) == 0
    d = next(out.iterdir())
    data = json.loads((d / "audit.json").read_text(encoding="utf-8"))
    assert data["source"] == "HTML: proto.html"
    assert (d / "audit.html").exists() and str(tmp_path) not in (d / "audit.html").read_text(encoding="utf-8")


def test_audit_html_page_that_does_not_open_exits_2(tmp_path, monkeypatch, capsys):
    _patch(monkeypatch, FakeAdapter([]))
    assert cli.main(["audit", "--html", "http://127.0.0.1:9/", "--model", "claude", "--quick", "--out", str(tmp_path)]) == 2
    assert "Не удалось открыть страницу" in capsys.readouterr().err
