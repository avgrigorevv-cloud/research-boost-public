import json
import re
from pathlib import Path

import pytest

import rb.cli as cli
from rb.adapters.base import AdapterUnavailable
from tests.fakes import FakeAdapter

FIX = Path(__file__).parent / "fixtures"
SHOP = str(FIX / "shop.html")
PERSONA = str(FIX / "persona.md")


def args(tmp_path, *extra, target=SHOP, model="codex"):
    return ["run", "--target", target, "--persona", PERSONA, "--goal", "g",
            "--model", model, "--out", str(tmp_path), *extra]


def test_cli_unknown_model_exits_2(tmp_path):
    with pytest.raises(SystemExit) as e:
        cli.main(args(tmp_path, model="nope"))
    assert e.value.code == 2


def test_cli_missing_binary_exits_before_run(tmp_path, monkeypatch, capsys):
    class Missing(FakeAdapter):
        def check(self):
            raise AdapterUnavailable("codex not found on PATH")

    class Sentinel:
        def __init__(self, *a, **k):
            raise AssertionError("browser must not start")

    monkeypatch.setattr(cli, "make_adapter", lambda name, cli_model=None: Missing([]))
    monkeypatch.setattr(cli, "HtmlEye", Sentinel)
    code = cli.main(args(tmp_path))
    assert code != 0
    assert "codex" in capsys.readouterr().err


def test_mode_detection():
    assert cli.detect_mode("https://www.figma.com/proto/abc") == "figma"
    assert cli.detect_mode("tests/fixtures/shop.html") == "html"


def test_cli_end_to_end_with_fake(tmp_path, monkeypatch, capsys):
    r = lambda a, t=None: json.dumps({"action": a, "target": t, "text": None,
                                      "comment": "ok", "note_type": "good"})
    fake = FakeAdapter([r("click", "c1"), r("stop")])
    monkeypatch.setattr(cli, "make_adapter", lambda name, cli_model=None: fake)
    assert cli.main(args(tmp_path)) == 0
    dirs = list(tmp_path.iterdir())
    assert len(dirs) == 1
    assert (dirs[0] / "report.html").exists() and (dirs[0] / "run.json").exists()
    out = capsys.readouterr().out
    assert "report.html" in out
    assert re.findall(r"^\[progress\] step (\d+)/(\d+)$", out, re.M) == [("1", "15"), ("2", "15")]


def test_cli_figma_target_uses_figma_eye(tmp_path, monkeypatch):
    r = lambda a: json.dumps({"action": a, "target": None, "text": None,
                              "comment": "ok", "note_type": "good"})
    built = []

    class FakeFigmaEye(cli.HtmlEye):
        def __init__(self, *a, **k):
            built.append(k)
            super().__init__()

        def start(self, target):
            super().start(SHOP)

    class Sentinel:
        def __init__(self, *a, **k):
            raise AssertionError("HtmlEye must not be used for figma")

    monkeypatch.setattr(cli, "make_adapter", lambda name, cli_model=None: FakeAdapter([r("stop")]))
    monkeypatch.setattr(cli, "FigmaEye", FakeFigmaEye)
    monkeypatch.setattr(cli, "HtmlEye", Sentinel)
    assert cli.main(args(tmp_path, target="https://www.figma.com/proto/x")) == 0
    assert len(built) == 1
    run_json = json.loads(next(tmp_path.iterdir()).joinpath("run.json").read_text(encoding="utf-8"))
    assert run_json["mode"] == "figma"


def test_cli_figma_missing_binary_exits_before_browser(tmp_path, monkeypatch, capsys):
    class Missing(FakeAdapter):
        def check(self):
            raise AdapterUnavailable("claude not found on PATH")

    class Sentinel:
        def __init__(self, *a, **k):
            raise AssertionError("browser must not start")

    monkeypatch.setattr(cli, "make_adapter", lambda name, cli_model=None: Missing([]))
    monkeypatch.setattr(cli, "FigmaEye", Sentinel)
    monkeypatch.setattr(cli, "HtmlEye", Sentinel)
    code = cli.main(args(tmp_path, target="https://www.figma.com/proto/x", model="claude"))
    assert code == 1
    assert "claude" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_cli_figma_missing_persona_returns_2_before_browser(tmp_path, monkeypatch):
    class Sentinel:
        def __init__(self, *a, **k):
            raise AssertionError("browser must not start")

    monkeypatch.setattr(cli, "make_adapter", lambda name, cli_model=None: FakeAdapter([]))
    monkeypatch.setattr(cli, "FigmaEye", Sentinel)
    a = args(tmp_path, target="https://www.figma.com/proto/x")
    a[a.index("--persona") + 1] = str(tmp_path / "nope.md")
    assert cli.main(a) == 2


def test_cli_crash_saves_partial_run(tmp_path, monkeypatch, capsys):
    r = lambda a, t=None: json.dumps({"action": a, "target": t, "text": None,
                                      "comment": "ok", "note_type": "good"})

    class Boom(FakeAdapter):
        def ask(self, *a):
            if self.calls:
                raise RuntimeError("boom")
            return super().ask(*a)

    monkeypatch.setattr(cli, "make_adapter", lambda name, cli_model=None: Boom([r("scroll")]))
    assert cli.main(args(tmp_path)) == 1
    d = next(tmp_path.iterdir())
    assert (d / "run.json").exists() and (d / "report.html").exists()
    assert "boom" in capsys.readouterr().err
    assert "неожиданной ошибки" in (d / "report.html").read_text(encoding="utf-8")


def test_cli_missing_persona_returns_2_without_folder(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "make_adapter", lambda name, cli_model=None: FakeAdapter([]))
    a = args(tmp_path)
    a[a.index("--persona") + 1] = str(tmp_path / "nope.md")
    assert cli.main(a) == 2
    assert "nope.md" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_cli_missing_local_target_returns_2_without_folder(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "make_adapter", lambda name, cli_model=None: FakeAdapter([]))
    assert cli.main(args(tmp_path, target=str(tmp_path / "missing.html"))) == 2
    assert "missing.html" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_cli_interrupted_run_saves_report_and_exits_130(tmp_path, monkeypatch, capsys):
    class Interrupting(FakeAdapter):
        def ask(self, prompt, image, schema):
            raise KeyboardInterrupt

    monkeypatch.setattr(cli, "make_adapter", lambda name, cli_model=None: Interrupting([]))
    assert cli.main(args(tmp_path)) == 130
    d = next(tmp_path.iterdir())
    assert (d / "report.html").exists() and (d / "run.json").exists()
    assert "report.html" in capsys.readouterr().out


def _audit_args(**kw):
    import argparse
    base = dict(repeat=None, thorough=False, quick=False)
    base.update(kw)
    return argparse.Namespace(**base)


def test_choose_repeat_explicit_flags_never_ask():
    from rb.cli import choose_repeat

    def boom(_):
        raise AssertionError("must not ask")

    assert choose_repeat(_audit_args(repeat=2), ask=boom, interactive=True) == 2
    assert choose_repeat(_audit_args(thorough=True), ask=boom, interactive=True) == 3
    assert choose_repeat(_audit_args(quick=True), ask=boom, interactive=True) == 1


def test_choose_repeat_asks_a_person_and_reads_the_answer():
    from rb.cli import choose_repeat, THOROUGH_QUESTION
    asked = []

    def yes(q):
        asked.append(q)
        return " Да "

    assert choose_repeat(_audit_args(), ask=yes, interactive=True) == 3
    assert asked == [THOROUGH_QUESTION]
    assert "втрое" in THOROUGH_QUESTION
    assert choose_repeat(_audit_args(), ask=lambda q: "", interactive=True) == 1
    assert choose_repeat(_audit_args(), ask=lambda q: "n", interactive=True) == 1


def test_choose_repeat_without_a_terminal_is_one_pass_and_does_not_ask():
    from rb.cli import choose_repeat

    def boom(_):
        raise AssertionError("must not ask")

    assert choose_repeat(_audit_args(), ask=boom, interactive=False) == 1


def test_choose_repeat_eof_means_one_pass():
    from rb.cli import choose_repeat

    def eof(_):
        raise EOFError

    assert choose_repeat(_audit_args(), ask=eof, interactive=True) == 1
