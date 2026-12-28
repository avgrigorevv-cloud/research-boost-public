from rb.audit.prompt import build_audit_prompt
from rb.heuristics.catalog import load_catalog

P = build_audit_prompt("шаг 3", (1280, 720))


def test_prompt_lists_all_20_rule_ids_and_titles():
    rules = load_catalog()
    assert len(rules) == 20
    for r in rules:
        assert r.id in P and r.title in P and r.look_for in P and r.description in P


def test_prompt_defines_scale_1_to_5_with_5_worst():
    assert "от 1 до 5" in P and "5 " in P and "самая серьёзная" in P


def test_prompt_defines_three_classes_in_russian():
    for k in ("critical", "debt", "minor", "Критичная", "UX-долг", "Незначительная"):
        assert k in P
    assert '"class"' in P


def test_prompt_has_image_size_and_box_instruction():
    assert "1280x720" in P and "box" in P and "пикселях" in P and "шаг 3" in P


def test_prompt_requires_json_only_and_limits_findings_to_15():
    assert "только JSON" in P and "не более 15" in P and "findings" in P


def test_prompt_has_no_urls_or_node_ids():
    low = P.lower()
    for bad in ("http", "figma", "node-id"):
        assert bad not in low


def test_prompt_says_empty_list_is_ok():
    assert "пустой список" in P


def test_label_is_flattened_and_cut():
    p = build_audit_prompt("a\nb  " + "x" * 200, (10, 10))
    label = p.split("скриншот экрана: ")[1].split(". Размер")[0]
    assert label == "a b " + "x" * 76
