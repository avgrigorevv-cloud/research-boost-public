import re

from rb.heuristics.catalog import CATALOG_VERSION, load_catalog, rule_ids

NIELSEN = [
    "Видимость статуса системы",
    "Соответствие между системой и реальным миром",
    "Свобода и контроль пользователя",
    "Единообразие и стандарты",
    "Предотвращение ошибок",
    "Узнавание, а не припоминание",
    "Гибкость и эффективность использования",
    "Эстетичный и минималистичный дизайн",
    "Помощь в распознавании, диагностике и исправлении ошибок",
    "Справка и документация",
]
LAWS = [
    "Эффект эстетики в юзабилити",
    "Закон Фиттса",
    "Закон Хика",
    "Закон Якоба",
    "Закон общего пространства",
    "Закон близости",
    "Закон подобия",
    "Закон Миллера",
    "Эффект Фон Ресторфф",
    "Закон Постеля",
]


def test_catalog_has_20_rules():
    rules = load_catalog()
    assert len(rules) == 20
    assert sum(r.source == "nielsen" for r in rules) == 10
    assert sum(r.source == "yablonski" for r in rules) == 10
    assert isinstance(CATALOG_VERSION, str) and CATALOG_VERSION


def test_ids_unique_and_formatted():
    ids = [r.id for r in load_catalog()]
    assert len(ids) == len(set(ids))
    expected = {f"N{i}" for i in range(1, 11)} | {f"Y{i}" for i in range(1, 11)}
    assert set(ids) == expected
    assert rule_ids() == expected
    for r in load_catalog():
        assert re.fullmatch(r"[NY]\d+", r.id)
        assert (r.source == "nielsen") == r.id.startswith("N")


def test_nielsen_titles_verbatim():
    got = [r.title for r in load_catalog() if r.source == "nielsen"]
    assert got == NIELSEN


def test_laws_titles_verbatim():
    got = [r.title for r in load_catalog() if r.source == "yablonski"]
    assert got == LAWS


def test_related_refer_to_existing_ids():
    ids = rule_ids()
    rules = {r.id: r for r in load_catalog()}
    for r in rules.values():
        assert set(r.related) <= ids
    for a, b in [("N8", "Y3"), ("N4", "Y4"), ("N6", "Y8"), ("N8", "Y1")]:
        assert b in rules[a].related and a in rules[b].related


def test_every_rule_has_nonempty_fields():
    for r in load_catalog():
        for f in (r.id, r.source, r.title, r.description, r.look_for):
            assert f.strip()
        text = (r.description + " " + r.look_for).lower()
        assert "http" not in text and "figma" not in text
        assert "\u2014" not in text and "\u2013" not in text
