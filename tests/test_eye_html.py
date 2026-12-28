from pathlib import Path

import pytest

from rb.eye.base import EyeError
from rb.eye.html import HtmlEye
from rb.types import Action

SHOP = Path(__file__).parent / "fixtures" / "shop.html"


@pytest.fixture
def eye(tmp_path):
    e = HtmlEye()
    e.start(str(SHOP))
    yield e
    e.close()


def test_candidates_list_buttons_and_input(eye, tmp_path):
    obs = eye.observe(tmp_path / "a.png")
    assert (tmp_path / "a.png").stat().st_size > 0
    by_label = {c.label: c for c in obs.candidates}
    assert by_label["Продолжить"].kind == "button"
    assert by_label["Ваше имя"].kind == "input"
    assert [c.id for c in obs.candidates] == ["c1", "c2"]


def test_click_changes_screen(eye, tmp_path):
    obs = eye.observe(tmp_path / "a.png")
    assert eye.act(Action("click", target=obs.candidates[0].id)) is True
    obs2 = eye.observe(tmp_path / "b.png")
    assert [c.label for c in obs2.candidates] == ["Назад"]


def test_dead_click_returns_false(eye):
    assert eye.act(Action("click_text", text="магазин")) is False


def test_back_returns_to_first_screen(eye, tmp_path):
    eye.observe(tmp_path / "a.png")
    eye.act(Action("click", target="c1"))
    assert eye.act(Action("back")) is True
    obs = eye.observe(tmp_path / "b.png")
    assert "Продолжить" in [c.label for c in obs.candidates]


def test_back_without_history_returns_false(eye):
    assert eye.act(Action("back")) is False


def test_type_and_unknown_and_stop(eye, tmp_path):
    eye.observe(tmp_path / "a.png")
    assert eye.act(Action("type", target="c2", text="Иван")) is True
    with pytest.raises(EyeError, match="unknown candidate c99"):
        eye.act(Action("click", target="c99"))
    with pytest.raises(EyeError):
        eye.act(Action("click_text", text="нет такого"))
    assert eye.act(Action("stop")) is False


def test_click_text_and_scroll(eye, tmp_path):
    assert eye.act(Action("click_text", text="продолжить")) is True
    assert eye.act(Action("scroll")) is False


def test_no_candidates_on_empty_page(tmp_path):
    p = tmp_path / "empty.html"
    p.write_text("<html><body></body></html>")
    e = HtmlEye()
    e.start(str(p))
    try:
        assert e.observe(tmp_path / "e.png").candidates == []
    finally:
        e.close()


def test_observe_after_click_that_navigates(tmp_path):
    e = HtmlEye()
    e.start(str(Path(__file__).parent / "fixtures" / "nav1.html"))
    try:
        obs = e.observe(tmp_path / "a.png")
        assert e.act(Action("click", target=obs.candidates[0].id)) is True
        obs2 = e.observe(tmp_path / "b.png")
        assert [c.label for c in obs2.candidates] == ["Готово"]
    finally:
        e.close()


def test_observe_playwright_error_becomes_eye_error(tmp_path):
    from playwright.sync_api import Error as PlaywrightError

    e = HtmlEye()
    e.start(str(SHOP))
    try:
        def boom(*a, **k):
            raise PlaywrightError("Execution context was destroyed")
        e._page.query_selector_all = boom
        with pytest.raises(EyeError):
            e.observe(tmp_path / "a.png")
    finally:
        e.close()


def test_close_without_start_is_safe():
    HtmlEye().close()
