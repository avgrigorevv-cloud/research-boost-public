from rb.prompt import build_prompt
from rb.types import Action, Candidate, StepRecord
from pathlib import Path


def step(action, status="ok", comment="hm"):
    return StepRecord(index=0, action=action, comment=comment, note_type="note",
                      screenshot=Path("s.png"), candidate_count=0, status=status)


def test_html_mode_is_default_and_unchanged():
    c = [Candidate("c1", "Купить", "button")]
    assert build_prompt("p", "g", [], c) == build_prompt("p", "g", [], c, mode="html")
    p = build_prompt("p", "g", [], c)
    assert "c1: Купить (button)" in p and "click_text:" in p


def test_figma_mode_asks_for_coordinates_with_viewport_size():
    p = build_prompt("Пациент", "Записаться к врачу", [], [], mode="figma", viewport=(430, 932))
    assert "430" in p and "932" in p
    assert '"x,y"' in p and "center" in p
    assert "no list of elements" in p
    for word in ("scroll:", "back:", "type:", "stop:"):
        assert word in p
    assert "click_text" not in p
    assert "Clickable elements you can see" not in p
    assert "Пациент" in p and "Записаться к врачу" in p
    assert "http" not in p and "figma" not in p.lower()


def test_figma_mode_ignores_candidates_and_shows_click_history():
    hist = [step(Action("click", text="215,430"), status="no_reaction", comment="не нажалось")]
    p = build_prompt("p", "g", hist, [Candidate("c1", "Layer", "layer")], mode="figma",
                     viewport=(430, 932))
    assert "c1" not in p
    assert 'click "215,430" (the screen did not change)' in p


def test_figma_mode_json_example_uses_coordinates():
    p = build_prompt("p", "g", [], [], mode="figma", viewport=(430, 932))
    assert '"action": "click", "target": null, "text": "' in p


def _err_prompt(error):
    s = step(Action("click", target="c1"), status="error")
    s.error = error
    return build_prompt("p", "g", [s], [])


def test_error_https_url_is_hidden_from_prompt():
    p = _err_prompt("Page.goto: net::ERR_NAME_NOT_RESOLVED at https://www.figma.com/proto/abc?x=1")
    assert "figma.com" not in p and "https://" not in p
    assert "<адрес>" in p
    assert "Page.goto: net::ERR_NAME_NOT_RESOLVED at" in p


def test_error_file_url_is_hidden_from_prompt():
    p = _err_prompt("Page.goto: net::ERR_FILE_NOT_FOUND at file:///Users/me/proto.html")
    assert "/Users/me" not in p and "file://" not in p
    assert "<адрес>" in p and "ERR_FILE_NOT_FOUND" in p
