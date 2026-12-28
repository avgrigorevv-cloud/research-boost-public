import json
import re

import pytest

from rb.audit.compare import render_audit_comparison
from rb.audit.report import write_audit
from rb.audit.types import AuditRun, Finding, Screen, ScreenAudit
from rb.cli import main
from rb.heuristics.catalog import load_catalog
from tests.test_audit_report import _png

RULES = load_catalog()
R1, R2 = RULES[0].id, RULES[1].id


def _f(rid=R1, score=3, klass="debt", problem="p", fix="f"):
    return Finding(rid, score, klass, problem, fix)


def _run(tmp_path, name, screens, model="claude", source="folder:x", cat="1"):
    d = tmp_path / name
    d.mkdir()
    sas = []
    for label, fs in screens:
        img = d / f"s{len(sas)}.png"
        _png(img)
        sas.append(ScreenAudit(Screen(label, label, img), fs, "ok", None))
    return AuditRun(model, None, "1.0", source, cat, "2026-12-17 10:00", sas)


def test_matrix_rules_by_model_counts(tmp_path):
    a = _run(tmp_path, "a", [("S", [_f(R1), _f(R1), _f(R2)])])
    b = _run(tmp_path, "b", [("S", [_f(R1)])], model="codex")
    h = render_audit_comparison([a, b], tmp_path)
    assert re.search(rf"{R1}.*?<td class=\"n\">2</td><td class=\"n\">1</td>", h)
    assert re.search(rf"{R2}.*?<td class=\"n\">1</td><td class=\"n\">0</td>", h)
    assert "claude" in h and "codex" in h


def test_screens_aligned_by_screen_label(tmp_path):
    a = _run(tmp_path, "a", [("One", [_f()]), ("Two", [_f(problem="onlyA")])])
    b = _run(tmp_path, "b", [("One", [_f(problem="bprob")])], model="codex")
    h = render_audit_comparison([a, b], tmp_path)
    assert "onlyA" in h and "bprob" in h and "нет экрана" in h
    assert h.count('alt="One"') == 1


def test_different_catalog_versions_show_warning(tmp_path):
    a = _run(tmp_path, "a", [("S", [])])
    b = _run(tmp_path, "b", [("S", [])], cat="2")
    assert "Версии каталога" in render_audit_comparison([a, b])
    assert "Версии каталога эвристик" not in render_audit_comparison([a, a])


def test_different_sources_raise_value_error(tmp_path):
    a = _run(tmp_path, "a", [("S", [])], source="A")
    b = _run(tmp_path, "b", [("S", [])], source="B")
    with pytest.raises(ValueError, match="«A» и «B»"):
        render_audit_comparison([a, b])


def test_single_run_raises(tmp_path):
    with pytest.raises(ValueError):
        render_audit_comparison([_run(tmp_path, "a", [])])


def test_escaping_in_comparison(tmp_path):
    a = _run(tmp_path, "a", [("<i>L</i>", [_f(problem="<script>x</script>", fix="<b>f</b>", rid="<u>")])])
    b = _run(tmp_path, "b", [("<i>L</i>", [])], model="codex")
    h = render_audit_comparison([a, b])
    assert "<script>" not in h and "<b>f</b>" not in h and "<u>" not in h and "<i>L" not in h


def test_screenshot_embedded_as_data_uri(tmp_path):
    a = _run(tmp_path, "a", [("S", [])])
    b = _run(tmp_path, "b", [("S", [])], model="codex")
    h = render_audit_comparison([a, b])
    assert h.count("data:image/png;base64,") == 1
    assert str(tmp_path) not in h


def test_unreadable_image_does_not_crash(tmp_path):
    a = _run(tmp_path, "a", [("S", [_f()])])
    b = _run(tmp_path, "b", [("S", [])], model="codex")
    a.screens[0].screen.image.unlink()
    b.screens[0].screen.image.unlink()
    h = render_audit_comparison([a, b])
    assert "<img" not in h and "S" in h


def test_cli_exit_2_on_bad_dir(tmp_path, capsys):
    out = tmp_path / "o" / "c.html"
    assert main(["audit-compare", str(tmp_path / "no"), str(tmp_path / "no2"), "--out", str(out)]) == 2
    assert capsys.readouterr().err
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "audit.json").write_text("{oops")
    assert main(["audit-compare", str(bad), str(bad), "--out", str(out)]) == 2


def test_cli_success_writes_file(tmp_path, capsys):
    a = _run(tmp_path, "a", [("S", [_f()])])
    b = _run(tmp_path, "b", [("S", [])], model="codex")
    write_audit(a, tmp_path / "a")
    write_audit(b, tmp_path / "b")
    out = tmp_path / "new" / "c.html"
    assert main(["audit-compare", str(tmp_path / "a"), str(tmp_path / "b"), "--out", str(out)]) == 0
    assert out.is_file() and str(out.resolve()) in capsys.readouterr().out
