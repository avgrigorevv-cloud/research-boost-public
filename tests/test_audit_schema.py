import json
from pathlib import Path

import pytest

from rb.audit.schema import MAX_FINDINGS, AuditResponseError, parse_audit
from rb.audit.store import load_audit, save_audit
from rb.audit.types import AuditRun, Box, Finding, Screen, ScreenAudit
from rb.heuristics.catalog import rule_ids

RID = sorted(rule_ids())[0]
SIZE = (400, 300)


def _f(**kw):
    d = {"rule_id": RID, "score": 3, "class": "debt", "problem": "p", "fix": "f",
         "box": {"x": 10, "y": 20, "w": 100, "h": 50}}
    d.update(kw)
    return d


def _raw(*findings):
    return json.dumps({"findings": list(findings)})


def test_parse_valid_findings():
    out = parse_audit(_raw(_f(), _f(score=5, **{"class": "critical"}, box=None)), SIZE)
    assert len(out) == 2
    assert out[0] == Finding(RID, 3, "debt", "p", "f", Box(10, 20, 100, 50))
    assert out[1].klass == "critical" and out[1].box is None


def test_parse_empty_list_is_valid():
    assert parse_audit('{"findings": []}', SIZE) == []


def test_unknown_rule_id_rejected():
    with pytest.raises(AuditResponseError):
        parse_audit(_raw(_f(rule_id="nope.nope")), SIZE)


@pytest.mark.parametrize("score", [0, 6])
def test_score_out_of_range_rejected(score):
    with pytest.raises(AuditResponseError):
        parse_audit(_raw(_f(score=score)), SIZE)


@pytest.mark.parametrize("score", [3.5, True, "3"])
def test_score_wrong_type_rejected(score):
    with pytest.raises(AuditResponseError):
        parse_audit(_raw(_f(score=score)), SIZE)


def test_float_score_normalized_to_int():
    f = parse_audit('{"findings": [' + json.dumps(_f()).replace('"score": 3', '"score": 3.0') + "]}", SIZE)[0]
    assert f.score == 3 and isinstance(f.score, int)


@pytest.mark.parametrize("key", ["x", "y", "w", "h"])
@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_box_dropped(key, bad):
    box = {"x": 10, "y": 20, "w": 100, "h": 50}
    box[key] = "@@"
    raw = _raw(_f(box=box)).replace('"@@"', bad)
    out = parse_audit(raw, SIZE)
    assert len(out) == 1 and out[0].box is None


def test_bool_box_number_rejected():
    with pytest.raises(AuditResponseError):
        parse_audit(_raw(_f(box={"x": True, "y": 0, "w": 10, "h": 10})), SIZE)


def test_cyrillic_roundtrip(tmp_path):
    run = AuditRun("codex", None, "1", "s", "v", "t",
                   [ScreenAudit(Screen("a", "Экран", tmp_path / "a.png"),
                                [Finding(RID, 1, "minor", "Проблема ёж", "Исправить", None)], "ok", None)])
    save_audit(run, tmp_path)
    assert load_audit(tmp_path) == run


def test_unknown_class_rejected():
    with pytest.raises(AuditResponseError):
        parse_audit(_raw(_f(**{"class": "huge"})), SIZE)


def test_missing_field_and_non_json_rejected():
    bad = _f()
    del bad["fix"]
    with pytest.raises(AuditResponseError):
        parse_audit(_raw(bad), SIZE)
    with pytest.raises(AuditResponseError):
        parse_audit("no json here", SIZE)


def test_box_key_optional():
    f = _f()
    del f["box"]
    assert parse_audit(_raw(f), SIZE)[0].box is None


@pytest.mark.parametrize("box", [
    {"x": 350, "y": 0, "w": 100, "h": 10},
    {"x": -1, "y": 0, "w": 10, "h": 10},
    {"x": 0, "y": 0, "w": 0, "h": 10},
    {"x": 0, "y": 0, "w": 10, "h": -5},
    {"x": 0, "y": 290, "w": 10, "h": 20},
])
def test_box_outside_image_dropped_but_finding_kept(box):
    out = parse_audit(_raw(_f(box=box)), SIZE)
    assert len(out) == 1 and out[0].box is None


def test_box_on_edge_kept():
    out = parse_audit(_raw(_f(box={"x": 0, "y": 0, "w": 400, "h": 300})), SIZE)
    assert out[0].box == Box(0, 0, 400, 300)


def test_json_inside_prose_extracted():
    raw = "Вот результат:\n" + _raw(_f()) + "\nГотово."
    assert len(parse_audit(raw, SIZE)) == 1


def test_more_than_max_findings_truncated_to_15():
    out = parse_audit(_raw(*[_f(problem=str(i)) for i in range(20)]), SIZE)
    assert MAX_FINDINGS == 15 and len(out) == 15
    assert [f.problem for f in out] == [str(i) for i in range(15)]


def test_store_roundtrip_with_none_box_and_error_screen(tmp_path):
    img = tmp_path / "shots" / "a.png"
    run = AuditRun(
        model="codex", cli_model=None, cli_version="1.0", source="figma:x",
        catalog_version="v1", started="2026-12-17T10:00:00",
        screens=[
            ScreenAudit(Screen("s1", "Главная", img),
                        [Finding(RID, 2, "minor", "p", "f", None),
                         Finding(RID, 4, "debt", "p2", "f2", Box(1, 2, 3, 4))], "ok", None),
            ScreenAudit(Screen("s2", "Ошибка", tmp_path / "b.png"), [], "error", "сбой"),
        ],
        stop_reason="done",
    )
    save_audit(run, tmp_path)
    data = json.loads((tmp_path / "audit.json").read_text(encoding="utf-8"))
    assert data["screens"][0]["screen"]["image"] == "shots/a.png"
    assert load_audit(tmp_path) == run
    assert isinstance(load_audit(tmp_path).screens[0].screen.image, Path)


def test_old_audit_json_without_new_fields_still_loads(tmp_path):
    old = {"model": "claude", "cli_model": None, "cli_version": "1", "source": "s", "catalog_version": "v",
           "started": "t", "stop_reason": "done",
           "screens": [{"screen": {"id": "s1", "label": "x", "image": "s1.png"}, "status": "ok", "error": None,
                        "findings": [{"rule_id": RID, "score": 2, "klass": "minor", "problem": "p", "fix": "f",
                                      "box": None}]}]}
    (tmp_path / "audit.json").write_text(json.dumps(old), encoding="utf-8")
    run = load_audit(tmp_path)
    assert run.prompt_version == "v1" and run.repeat == 1
    assert run.screens[0].findings[0].element is None
