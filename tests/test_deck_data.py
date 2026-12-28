import importlib.util
import json
import struct
import zlib
from pathlib import Path

import pytest

from rb.audit.store import save_audit
from rb.audit.types import AuditRun, Box, Finding, Screen, ScreenAudit
from rb.report import save_run
from rb.types import Action, Run, StepRecord

_spec = importlib.util.spec_from_file_location(
    "build_deck", Path(__file__).resolve().parent.parent / "scripts" / "build_deck.py")
bd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bd)


def _png(w, h, extra=b""):
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    chunk = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))
    return b"\x89PNG\r\n\x1a\n" + chunk + extra


def _img(d, name, w=10, h=10, extra=b""):
    p = d / name
    p.write_bytes(_png(w, h, extra))
    return p


def _mk_run(d, shots):
    d.mkdir(parents=True, exist_ok=True)
    run = Run(model="m4", cli_version="1", mode="html", persona="p", goal="g", target="t", started="now")
    for i, (name, action) in enumerate(shots):
        run.steps.append(StepRecord(index=i, action=action, comment=f"c{i}", note_type="note",
                                    screenshot=d / name, candidate_count=0, status="ok"))
    save_run(run, d)


def _mk_audit(d, model, screens):
    d.mkdir(parents=True, exist_ok=True)
    run = AuditRun(model=model, cli_model=None, cli_version="1", source="s",
                   catalog_version="v", started="now")
    for i, (name, findings) in enumerate(screens):
        run.screens.append(ScreenAudit(Screen(f"s{i + 1}", f"экран {i + 1}", d / name), findings, "ok"))
    save_audit(run, d)


def _f(klass, box=None):
    return Finding("H1", 3, klass, "проблема", "правка", box)


@pytest.fixture
def runs(tmp_path):
    _mk_run(tmp_path / "r4", [])
    a = tmp_path / "a"
    a.mkdir()
    _img(a, "1.png", extra=b"a")
    _img(a, "2.png", 20, 10)
    _mk_audit(a, "ma", [("1.png", [_f("critical", Box(1, 2, 3, 4)), _f("minor"), _f("minor")]),
                        ("2.png", [])])
    b = tmp_path / "b"
    b.mkdir()
    _img(b, "x.png", extra=b"a")
    _mk_audit(b, "mb", [("x.png", [_f("debt")])])
    return tmp_path


def test_loads_run4_steps_with_comments_and_images(runs):
    r4 = runs / "r4"
    _img(r4, "s0.png", extra=b"r0")
    _img(r4, "s1.png", extra=b"r1")
    _mk_run(r4, [("s0.png", Action("click", text="215,430")), ("s1.png", Action("type", text="привет"))])
    data = bd.load_deck_data(runs, "r4", "a", "b")
    steps = data["run4"]["steps"]
    assert data["run4"]["model"] == "m4"
    assert [s["comment"] for s in steps] == ["c0", "c1"]
    assert steps[0]["action_text"] == "Нажимает в отмеченную точку" and "привет" in steps[1]["action_text"]
    assert data["images"][steps[0]["image"]].startswith("data:image/png;base64,")
    assert steps[0]["image"] != steps[1]["image"]


def test_audit_totals_match_findings(runs):
    data = bd.load_deck_data(runs, "r4", "a", "b")
    a, b = data["audits"]
    assert (a["total"], a["by_class"]) == (3, {"critical": 1, "debt": 0, "minor": 2})
    assert (b["total"], b["by_class"]) == (1, {"critical": 0, "debt": 1, "minor": 0})
    assert a["screens"][0]["findings"][0]["box"] == {"x": 1, "y": 2, "w": 3, "h": 4}
    assert a["screens"][0]["findings"][1]["box"] is None
    assert a["screens"][0]["size"] == [10, 10]


def test_rules_has_20_with_titles(runs):
    data = bd.load_deck_data(runs, "r4", "a", "b")
    assert len(data["rules"]) == 20
    assert all(r["title"] and r["id"] for r in data["rules"])
    assert set(data["rules"][0]) == {"id", "title", "description", "look_for", "related"}
    assert data["catalog_version"]


def test_js_safe_json_escapes_script_end_and_line_separators():
    src = {"t": "a</script><!-- b & c \u2028 d \u2029 > é"}
    out = bd.js_safe_json(src)
    assert "</script" not in out and "<!--" not in out
    assert "\u2028" not in out and "\u2029" not in out
    assert json.loads(out) == src
    assert "é" in out


def test_missing_runs_dir_raises_deck_data_error_in_russian(tmp_path):
    with pytest.raises(bd.DeckDataError, match="runs"):
        bd.load_deck_data(tmp_path / "runs", "r4", "a", "b")
    with pytest.raises(bd.DeckDataError) as e:
        bd.load_deck_data(tmp_path, "r4", "a", "b")
    assert "r4" in str(e.value) and str(tmp_path) not in str(e.value)


def test_audit_dir_without_json_raises(runs):
    (runs / "a" / "audit.json").unlink()
    with pytest.raises(bd.DeckDataError, match="audit.json"):
        bd.load_deck_data(runs, "r4", "a", "b")


def test_image_uri_unknown_suffix_raises(tmp_path):
    p = tmp_path / "x.gif"
    p.write_bytes(b"GIF")
    with pytest.raises(bd.DeckDataError, match="x.gif"):
        bd.image_uri(p)
    with pytest.raises(bd.DeckDataError, match="nope.png"):
        bd.image_uri(tmp_path / "nope.png")
    assert bd.image_uri(_img(tmp_path, "ok.png")).startswith("data:image/png;base64,")
    j = tmp_path / "p.JPEG"
    j.write_bytes(b"\xff\xd8x")
    assert bd.image_uri(j).startswith("data:image/jpeg;base64,")


def test_screens_without_findings_kept(runs):
    data = bd.load_deck_data(runs, "r4", "a", "b")
    assert data["audits"][0]["screens"][1]["findings"] == []
    assert len(data["audits"][0]["screens"]) == 2


def test_image_limit_caps_total_images_at_8(runs):
    a = runs / "a"
    shots = []
    for i in range(10):
        _img(a, f"m{i}.png", extra=bytes([i]))
        shots.append((f"m{i}.png", []))
    _mk_audit(a, "ma", shots)
    r4 = runs / "r4"
    _img(r4, "s.png", extra=b"zz")
    _mk_run(r4, [("s.png", Action("scroll"))])
    data = bd.load_deck_data(runs, "r4", "a", "b")
    assert len(data["images"]) == 8
    assert [s["image"] for s in data["audits"][0]["screens"]] == list(range(8)) + [None, None]
    assert data["run4"]["steps"][0]["image"] is None


def test_same_image_in_run4_and_audit_appears_once(runs):
    r4 = runs / "r4"
    _img(r4, "same.png", extra=b"a")  # same bytes as audit a 1.png
    _mk_run(r4, [("same.png", Action("stop"))])
    data = bd.load_deck_data(runs, "r4", "a", "b")
    assert len(data["images"]) == 2
    assert data["run4"]["steps"][0]["image"] == data["audits"][0]["screens"][0]["image"] == 0
    assert data["audits"][1]["screens"][0]["image"] == 0


def test_step_tap_point_only_for_clicks_on_the_picture(runs):
    r4 = runs / "r4"
    for i in range(4):
        _img(r4, f"t{i}.png", extra=b"t%d" % i)
    _mk_run(r4, [("t0.png", Action("click", text="215, 430")), ("t1.png", Action("click", target="c1", text="1,2")),
                 ("t2.png", Action("click_text", text="3,4")), ("t3.png", Action("scroll"))])
    taps = [s["tap"] for s in bd.load_deck_data(runs, "r4", "a", "b")["run4"]["steps"]]
    assert taps == [[215, 430], None, None, None]


def test_click_on_a_point_shows_no_raw_coordinates(runs):
    import re
    r4 = runs / "r4"
    _img(r4, "c0.png", extra=b"c0")
    _img(r4, "c1.png", extra=b"c1")
    _mk_run(r4, [("c0.png", Action("click", text="141,360")), ("c1.png", Action("click", text="Войти"))])
    steps = bd.load_deck_data(runs, "r4", "a", "b")["run4"]["steps"]
    assert steps[0]["action_text"] == "Нажимает в отмеченную точку"
    assert not re.search(r"\d\s*,\s*\d", steps[0]["action_text"])
    assert steps[1]["action_text"] == "Нажимает на Войти"  # a click on a text keeps its wording


def _mk_labelled_audit(d, model, labels, names):
    d.mkdir(parents=True, exist_ok=True)
    run = AuditRun(model=model, cli_model=None, cli_version="1", source="s", catalog_version="v", started="now")
    for i, (label, name) in enumerate(zip(labels, names)):
        run.screens.append(ScreenAudit(Screen(f"s{i + 1}", label, d / name), [], "ok"))
    save_audit(run, d)


@pytest.mark.parametrize("labels", [["шаг 0", "шаг 1", "шаг 2"], ["шаг 1", "шаг 2", "шаг 3"]])
def test_step_labels_are_one_based(runs, labels):
    for i in range(3):
        _img(runs / "a", f"q{i}.png", extra=b"q%d" % i)
    _mk_labelled_audit(runs / "a", "ma", labels, [f"q{i}.png" for i in range(3)])
    data = bd.load_deck_data(runs, "r4", "a", "b")  # r4 has no steps: the labels decide
    assert [s["label"] for s in data["audits"][0]["screens"]] == ["шаг 1", "шаг 2", "шаг 3"]


def test_step_label_follows_the_run4_step_of_the_same_image(runs):
    r4 = runs / "r4"
    names = [f"st{i}.png" for i in range(3)]
    for i, n in enumerate(names):
        _img(r4, n, extra=b"same%d" % i)
    _mk_run(r4, [(n, Action("scroll")) for n in names])
    a = runs / "a"
    for i in range(3):
        _img(a, f"au{i}.png", extra=b"same%d" % i)  # same bytes as the run4 steps
    # labels that disagree with the step order: the image decides
    _mk_labelled_audit(a, "ma", ["Шаг 5", "шаг 0", "главный"], ["au2.png", "au0.png", "au1.png"])
    data = bd.load_deck_data(runs, "r4", "a", "b")
    assert [s["label"] for s in data["audits"][0]["screens"]] == ["Шаг 3", "шаг 1", "главный"]


def test_screens_carry_status_including_error(runs):
    d = runs / "c"
    d.mkdir()
    _img(d, "1.png")
    _img(d, "2.png", extra=b"e")
    run = AuditRun(model="mc", cli_model=None, cli_version="1", source="s", catalog_version="v", started="now")
    run.screens.append(ScreenAudit(Screen("s1", "ok", d / "1.png"), [_f("debt")], "ok"))
    run.screens.append(ScreenAudit(Screen("s2", "bad", d / "2.png"), [], "error", "timeout"))
    save_audit(run, d)
    data = bd.load_deck_data(runs, "r4", "a", "c")
    assert [s["status"] for s in data["audits"][0]["screens"]] == ["ok", "ok"]
    assert [s["status"] for s in data["audits"][1]["screens"]] == ["ok", "error"]
