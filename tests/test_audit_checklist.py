import json

import pytest

from rb.audit.checklist import CHECKLIST_SCHEMA, build_checklist_prompt, class_for, parse_checklist
from rb.audit.consensus import consensus
from rb.audit.schema import AuditResponseError
from rb.audit.types import Box, Finding
from rb.heuristics.catalog import load_catalog

IDS = [r.id for r in load_catalog()]
SIZE = (400, 800)
P = build_checklist_prompt("шаг 3", (430, 932))


def _v(rid, verdict="ok", score=None, box=None, problem=None):
    return {"rule_id": rid, "verdict": verdict, "score": score, "element": "«Далее»" if verdict == "issue" else None,
            "problem": problem or ("p" if verdict == "issue" else None),
            "fix": "f" if verdict == "issue" else None, "box": box}


def _raw(**issues):
    return json.dumps({"verdicts": [_v(r, **issues[r]) if r in issues else _v(r) for r in IDS]})


def test_prompt_lists_every_rule_in_catalog_order_and_asks_for_all_verdicts():
    for r in load_catalog():
        assert r.id in P and r.title in P and r.look_for in P
    assert ", ".join(IDS) in P and "ровно 20" in P


def test_prompt_has_score_anchors_primary_rules_and_box_convention():
    for n in "12345":
        assert f"\n{n}: " in P
    assert "главному правилу" in P and "Y9" in P
    assert "430x932" in P and "плотно" in P and "шаг 3" in P


def test_prompt_has_no_urls_or_node_ids():
    low = P.lower()
    for bad in ("http", "figma", "node-id"):
        assert bad not in low


def test_parse_keeps_only_issues_in_catalog_order_with_class_from_score():
    raw = _raw(Y2={"verdict": "issue", "score": 5, "box": {"x": 1, "y": 2, "w": 30, "h": 40}},
               N1={"verdict": "issue", "score": 2})
    out = parse_checklist(raw, SIZE)
    assert [f.rule_id for f in out] == ["N1", "Y2"]
    assert out[0] == Finding("N1", 2, "minor", "p", "f", None, "«Далее»")
    assert out[1].klass == "critical" and out[1].box == Box(1, 2, 30, 40)


def test_all_ok_is_an_empty_list():
    assert parse_checklist(_raw(), SIZE) == []


def test_missing_rule_or_unknown_rule_or_issue_without_score_is_rejected():
    data = json.loads(_raw())
    data["verdicts"].pop()
    with pytest.raises(AuditResponseError):
        parse_checklist(json.dumps(data), SIZE)
    data["verdicts"].append(_v("ZZ"))
    with pytest.raises(AuditResponseError):
        parse_checklist(json.dumps(data), SIZE)
    with pytest.raises(AuditResponseError):
        parse_checklist(_raw(N1={"verdict": "issue", "score": None}), SIZE)


def test_box_outside_the_image_is_dropped():
    out = parse_checklist(_raw(N1={"verdict": "issue", "score": 3, "box": {"x": 390, "y": 0, "w": 50, "h": 10}}), SIZE)
    assert out[0].box is None


def test_class_for_score():
    assert [class_for(s) for s in (1, 2, 3, 4, 5)] == ["minor", "minor", "debt", "debt", "critical"]


def test_schema_is_a_json_object_schema():
    assert CHECKLIST_SCHEMA["required"] == ["verdicts"]


def F(rule, score=2, box=None, problem="p"):
    return Finding(rule, score, "minor", problem, "f", None if box is None else Box(*box))


def test_consensus_keeps_rules_reported_by_a_majority():
    runs = [[F("N1"), F("N2")], [F("N1")], [F("N1"), F("Y2")]]
    assert [f.rule_id for f in consensus(runs, IDS)] == ["N1"]


def test_consensus_merges_boxes_score_and_text():
    runs = [[F("N1", 2, (0, 0, 10, 10), "a")], [F("N1", 4, (2, 0, 10, 10), "b")], [F("N1", 3, (1, 0, 10, 10), "c")]]
    (f,) = consensus(runs, IDS, class_for)
    assert f.score == 3 and f.problem == "c" and f.klass == "debt"
    assert f.box == Box(1, 0, 10, 10)


def test_consensus_keeps_the_biggest_box_group_when_boxes_disagree():
    runs = [[F("N1", 2, (0, 0, 10, 10), "a")], [F("N1", 2, (100, 100, 10, 10), "b")],
            [F("N1", 2, (1, 0, 10, 10), "c")]]
    (f,) = consensus(runs, IDS)
    assert f.problem == "a" and f.box == Box(0.5, 0, 10, 10)


def test_consensus_keeps_two_places_of_one_rule_when_both_have_a_majority():
    a, b = (0, 0, 10, 10), (100, 100, 10, 10)
    runs = [[F("N1", box=a), F("N1", box=b)], [F("N1", box=a), F("N1", box=b)], [F("N1", box=a)]]
    assert len(consensus(runs, IDS)) == 2


from rb.audit.checklist import (CHECKLIST2_SCHEMA, MAX_PER_RULE, RULE_TESTS, build_checklist2_prompt,
                                parse_checklist2, tap_px)

P2 = build_checklist2_prompt("шаг 3", (430, 932))


def _raw2(**issues):
    vs = []
    for r in IDS:
        items = issues.get(r, [])
        vs.append({"rule_id": r, "verdict": "issue" if items else "ok",
                   "issues": [{"score": s, "element": "e", "problem": "p", "fix": "f", "box": b} for s, b in items]})
    return json.dumps({"verdicts": vs})


def test_checklist2_prompt_has_a_test_for_every_rule_and_tap_size():
    assert set(RULE_TESTS) == set(IDS)
    assert ", ".join(IDS) in P2 and P2.count("Проверка: issue, если") == 20
    assert "меньше 44 px" in P2 and tap_px(1280) == 24
    low = P2.lower()
    assert "http" not in low and "figma" not in low and "node-id" not in low


def test_checklist2_parse_keeps_several_elements_per_rule_up_to_the_limit():
    out = parse_checklist2(_raw2(Y2=[(2, {"x": 1, "y": 1, "w": 5, "h": 5})] * 5, N1=[(5, None)]), SIZE)
    assert [f.rule_id for f in out] == ["N1"] + ["Y2"] * MAX_PER_RULE
    assert out[0].klass == "critical" and out[1].box == Box(1, 1, 5, 5)
    assert parse_checklist2(_raw2(), SIZE) == []
    assert CHECKLIST2_SCHEMA["required"] == ["verdicts"]


def test_checklist2_missing_rule_is_rejected():
    data = json.loads(_raw2())
    data["verdicts"].pop(0)
    with pytest.raises(AuditResponseError):
        parse_checklist2(json.dumps(data), SIZE)


def test_checklist3_differs_from_checklist2_only_in_box_rule_and_n7():
    from rb.audit.checklist import build_checklist3_prompt
    p3 = build_checklist3_prompt("шаг 3", (430, 932))
    assert "а не всю карточку" in p3 and "а не всю карточку" not in P2
    assert "сортировки; для частого действия" in p3
    assert p3.count("Проверка: issue, если") == 20


def test_checklist4_boxes_the_first_repeated_instance():
    from rb.audit.checklist import build_checklist4_prompt
    p4 = build_checklist4_prompt("шаг 3", (430, 932))
    assert "обведи первый такой элемент сверху" in p4 and "а не всю карточку" in p4


def test_checklist5_narrows_n6_and_y9():
    from rb.audit.checklist import build_checklist5_prompt
    p5 = build_checklist5_prompt("шаг 3", (430, 932))
    assert "относится только к N6" in p5 and "самый заметный по цвету" in p5
    assert p5.count("Проверка: issue, если") == 20
