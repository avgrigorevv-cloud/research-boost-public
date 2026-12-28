import importlib.util
import json
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "audit_repeat", Path(__file__).resolve().parents[1] / "scripts" / "audit_repeat.py")
ar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ar)


def F(rule, box=None, score=2, klass="minor"):
    b = None if box is None else dict(zip("xywh", box))
    return {"rule_id": rule, "score": score, "klass": klass, "problem": "p", "fix": "f", "box": b}


def _write(tmp_path, name, screens):
    d = tmp_path / name
    d.mkdir()
    data = {"screens": [{"screen": {"id": f"s{i}", "label": "x", "image": "s.png"},
                         "findings": fs, "status": "ok", "error": None} for i, fs in enumerate(screens)]}
    (d / "audit.json").write_text(json.dumps(data), encoding="utf-8")
    return d


def test_iou_identical_disjoint_and_half():
    a = {"x": 0, "y": 0, "w": 10, "h": 10}
    assert ar.iou(a, a) == 1
    assert ar.iou(a, {"x": 20, "y": 0, "w": 10, "h": 10}) == 0
    assert ar.iou(a, {"x": 5, "y": 0, "w": 10, "h": 10}) == pytest.approx(50 / 150)


def test_match_needs_same_rule_and_box_overlap_unless_a_box_is_missing():
    assert ar.matches(F("N1", (0, 0, 10, 10)), F("N1", (0, 0, 10, 10)), use_box=True)
    assert not ar.matches(F("N1", (0, 0, 10, 10)), F("N2", (0, 0, 10, 10)), use_box=True)
    assert not ar.matches(F("N1", (0, 0, 10, 10)), F("N1", (50, 50, 10, 10)), use_box=True)
    assert ar.matches(F("N1", (0, 0, 10, 10)), F("N1", (50, 50, 10, 10)), use_box=False)
    assert ar.matches(F("N1"), F("N1", (50, 50, 10, 10)), use_box=True)


def test_screens_are_aligned_by_index():
    a = [[F("N1")], [F("N2")]]
    b = [[F("N2")], [F("N1")]]
    assert ar.found_share(a, b, use_box=False) == 0
    assert ar.found_share(a, [[F("N1")]], use_box=False) == 0.5  # missing screen counts as empty


def test_pair_stats_over_ordered_pairs():
    a = [[F("N1"), F("N2")]]
    b = [[F("N1")]]
    # a->b: 1/2, b->a: 1/1
    assert ar.pair_stats([a, b], use_box=False) == (0.75, 0.5, 1.0)


def test_serious_counts_only_score_4_plus_with_boxes():
    a = [[F("N1", (0, 0, 10, 10), score=4), F("N2", score=2)]]
    b = [[F("N1", (50, 50, 10, 10), score=2), F("N2", score=2)]]
    assert ar.found_share(a, b, use_box=True, serious=True) == 0
    assert ar.found_share(b, a, use_box=True, serious=True) is None


def test_baseline_union_core_and_preserved():
    base = [[[F("N1"), F("N2")]], [[F("N1")]], [[F("N1"), F("N3")]]]
    union, core = ar.baseline_sets(base)
    assert union == {(0, "N1"), (0, "N2"), (0, "N3")}
    assert core == {(0, "N1")}
    assert ar.preserved([[F("N1"), F("N2"), F("Y1")]], union) == pytest.approx(2 / 3)


def test_summary_and_cli_table(tmp_path, capsys):
    d1 = _write(tmp_path, "a", [[F("N1", (0, 0, 10, 10), klass="debt", score=3)], []])
    d2 = _write(tmp_path, "b", [[F("N1", (0, 0, 10, 10))], [F("Y2")]])
    s = ar.summary([ar.load(d1), ar.load(d2)], [ar.load(d1)])
    assert s["findings"] == [1, 2]
    assert s["classes"] == {"critical": 0, "debt": 1, "minor": 2}
    assert s["rule_only"] == (0.75, 0.5, 1.0)
    assert s["preserved"] == [1.0, 1.0]
    assert s["missing_rules"] == []
    assert ar.main([str(d1), str(d2), "--baseline", str(d1), "--label", "t"]) == 0
    out = capsys.readouterr().out
    assert "== t: 2 runs ==" in out and "rule only" in out and "baseline preserved" in out


def test_cli_needs_two_audits(tmp_path):
    d1 = _write(tmp_path, "a", [[]])
    assert ar.main([str(d1)]) == 2


def test_samples_of_consensus_audits_are_measured_as_single_runs(tmp_path, capsys):
    d = tmp_path / "c"
    d.mkdir()
    data = {"screens": [{"screen": {}, "findings": [F("N1")], "status": "ok", "error": None,
                         "samples": [[F("N1")], [F("N1"), F("Y2")], []]}]}
    (d / "audit.json").write_text(json.dumps(data), encoding="utf-8")
    runs = ar.load_samples(d)
    assert [len(r[0]) for r in runs] == [1, 2, 0]
    assert ar.main([str(d), "--samples", "--baseline", "--label", "s"]) == 0
    assert "== s: 3 runs ==" in capsys.readouterr().out
