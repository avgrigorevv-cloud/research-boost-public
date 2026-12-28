from pathlib import Path

import pytest

import rb.eye.figma as figma
from rb.eye.base import EyeError
from rb.eye.figma import FigmaEye, LayerBox, prepare_url, wait_until_stable
from rb.types import Action

CANVAS = (Path(__file__).parent / "fixtures" / "figma_canvas.html").resolve().as_uri()
BUTTON = "215,430"  # inside the blue button of screen A
BACK = "70,50"  # inside the green back area of screen B
PROTO = (
    "https://www.figma.com/proto/AbCdEfGhIjKlMnOpQrStUv/Prototype?node-id=1001-2007"
    "&viewport=748%2C465%2C0.16&t=dQhssO48mQYMLsOU-1&scaling=scale-down"
    "&content-scaling=fixed&starting-point-node-id=1016%3A2112&page-id=1002%3A2014"
)


@pytest.fixture(autouse=True)
def fast(monkeypatch, request):
    if request.node.get_closest_marker("live"):
        return  # the real prototype needs the real load timeout
    monkeypatch.setattr(figma, "LOAD_INTERVAL_MS", 150)
    monkeypatch.setattr(figma, "LOAD_TIMEOUT_MS", 4000)


@pytest.fixture
def eye():
    e = FigmaEye()
    e.start(CANVAS)
    yield e
    e.close()


def shot_bytes(e, tmp_path, name):
    p = tmp_path / name
    e.observe(p)
    return p.read_bytes()


# --- stabilization helper -------------------------------------------------

def fake_clock(shots):
    shots = list(shots)
    waited = []
    return (lambda: shots.pop(0) if len(shots) > 1 else shots[0]), waited.append, waited


def test_wait_until_stable_returns_when_shots_repeat():
    take, wait, waited = fake_clock([b"a", b"b", b"c", b"c"])
    shot, stable = wait_until_stable(take, wait, interval_ms=100, timeout_ms=5000)
    assert (shot, stable) == (b"c", True)
    assert sum(waited) == 300


def test_wait_until_stable_gives_up_at_timeout():
    counter = iter(range(1000))
    shot, stable = wait_until_stable(lambda: str(next(counter)).encode(), lambda ms: None,
                                     interval_ms=100, timeout_ms=1000)
    assert stable is False and shot == b"10"


def test_wait_until_stable_ignores_shots_not_accepted():
    take, wait, _ = fake_clock([b"x", b"x", b"x", b"long-y", b"long-y"])
    shot, stable = wait_until_stable(take, wait, 100, 5000, accept=lambda b: len(b) > 3)
    assert (shot, stable) == (b"long-y", True)


# --- url ------------------------------------------------------------------

def test_prepare_url_hides_figma_ui_only_for_figma():
    assert prepare_url(PROTO).endswith("&hide-ui=1")
    assert prepare_url(PROTO + "&hide-ui=1").count("hide-ui") == 1
    assert prepare_url(CANVAS) == CANVAS


# --- browser on the local imitation ---------------------------------------

def test_observe_saves_png_and_has_no_candidates(eye, tmp_path):
    obs = eye.observe(tmp_path / "a.png")
    assert (tmp_path / "a.png").stat().st_size > 0
    assert obs.candidates == []
    assert obs.url.startswith("file://")


def test_screenshot_pixels_match_viewport(eye, tmp_path):
    data = shot_bytes(eye, tmp_path, "a.png")
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    assert (width, height) == (430, 932)


def test_coordinate_click_changes_screen_and_back_area_returns(eye, tmp_path):
    a = shot_bytes(eye, tmp_path, "a.png")
    assert eye.act(Action("click", text=BUTTON)) is True
    assert shot_bytes(eye, tmp_path, "b.png") != a
    assert eye.act(Action("click", text=BACK)) is True
    assert shot_bytes(eye, tmp_path, "c.png") == a


def test_float_coordinates_with_spaces_are_accepted(eye):
    assert eye.act(Action("click", text=" 215.5 , 430.2 ")) is True


def test_dead_click_returns_false(eye):
    assert eye.act(Action("click", text="20,900")) is False


@pytest.mark.parametrize("text", ["430,10", "10,932", "-1,10", "10,-5"])
def test_click_outside_viewport_is_error(eye, text):
    with pytest.raises(EyeError, match="outside"):
        eye.act(Action("click", text=text))


@pytest.mark.parametrize("text", [None, "", "c1", "12", "1,2,3", "x,y", "10;20"])
def test_malformed_coordinates_are_error(eye, text):
    with pytest.raises(EyeError, match="x,y"):
        eye.act(Action("click", text=text))


def test_candidate_click_without_labels_is_error(eye):
    with pytest.raises(EyeError, match="candidate clicks need MCP labels"):
        eye.act(Action("click", target="c1"))


def test_click_text_is_error(eye):
    with pytest.raises(EyeError, match="в режиме Figma нет текста для поиска"):
        eye.act(Action("click_text", text="Записаться"))


def test_scroll_wheel_changes_screen(eye):
    assert eye.act(Action("scroll")) is True


def test_type_goes_to_keyboard(eye):
    assert eye.act(Action("type", text="abc")) is True


def test_back_returns_after_click_and_false_without_history(eye, tmp_path):
    a = shot_bytes(eye, tmp_path, "a.png")
    assert eye.act(Action("back")) is False
    eye.act(Action("click", text=BUTTON))
    assert eye.act(Action("back")) is True
    assert shot_bytes(eye, tmp_path, "b.png") == a
    assert eye.act(Action("back")) is False


def test_stop_returns_false_and_open_reloads(eye, tmp_path):
    a = shot_bytes(eye, tmp_path, "a.png")
    assert eye.act(Action("stop")) is False
    eye.act(Action("click", text=BUTTON))
    assert eye.act(Action("open")) is True
    assert shot_bytes(eye, tmp_path, "b.png") == a


def test_start_waits_for_slow_render(tmp_path):
    e = FigmaEye()
    try:
        e.start(CANVAS + "?delay=1200")
        e.act(Action("stop"))
        assert e.drawn(shot_bytes(e, tmp_path, "a.png"))
        assert e.act(Action("click", text=BUTTON)) is True
    finally:
        e.close()


def test_start_dismisses_cookie_banner(tmp_path):
    e = FigmaEye()
    try:
        e.start(CANVAS + "?cookies=1")
        assert e._page.get_by_text("Do not allow cookies").count() == 0
    finally:
        e.close()


def test_start_survives_failed_cookie_click(monkeypatch):
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import Locator

    def broken(self, *a, **k):
        raise PlaywrightError("Locator.click: Timeout 3000ms exceeded")

    monkeypatch.setattr(Locator, "click", broken)
    e = FigmaEye()
    try:
        e.start(CANVAS + "?cookies=1")
        assert e._page.get_by_text("Do not allow cookies").count() == 1
    finally:
        e.close()


def test_start_on_blank_page_is_error():
    e = FigmaEye()
    try:
        with pytest.raises(EyeError, match="не отрисовался"):
            e.start(CANVAS + "?blank=1")
    finally:
        e.close()


def test_layers_provider_gives_named_candidates_but_click_is_refused(tmp_path):
    seen = []

    def provider(node_id):
        seen.append(node_id)
        return [LayerBox("Записаться", 10, 20, 100, 40), LayerBox("Назад", 0, 0, 30, 30)]

    e = FigmaEye(layers_provider=provider)
    try:
        e.start(CANVAS)
        eye_click = e.act(Action("click", text=BUTTON))
        assert eye_click is True
        obs = e.observe(tmp_path / "a.png")
        assert [(c.id, c.label, c.kind) for c in obs.candidates] == [
            ("c1", "Записаться", "layer"), ("c2", "Назад", "layer")]
        assert seen == ["1-2"]
        with pytest.raises(EyeError, match="x,y"):
            e.act(Action("click", target="c1"))
    finally:
        e.close()


def test_observe_playwright_error_becomes_eye_error(eye, tmp_path):
    from playwright.sync_api import Error as PlaywrightError

    def boom(*a, **k):
        raise PlaywrightError("Target closed")
    eye._page.screenshot = boom
    with pytest.raises(EyeError, match="Target closed"):
        eye.observe(tmp_path / "a.png")
    with pytest.raises(EyeError, match="Target closed"):
        eye.act(Action("click", text=BUTTON))


def test_close_without_start_and_twice_is_safe():
    FigmaEye().close()
    e = FigmaEye()
    e.start(CANVAS)
    e.close()
    e.close()


def test_close_survives_browser_close_error():
    e = FigmaEye()
    e.start(CANVAS)

    def boom():
        raise RuntimeError("browser already gone")
    e._browser = type("B", (), {"close": staticmethod(boom)})()
    with pytest.raises(RuntimeError):
        e.close()
    assert e._pw is None and e._browser is None and e._page is None
    e.close()  # a second close is a no-op; pw.stop() above also closed the real browser


@pytest.mark.live
def test_live_figma_prototype_renders(tmp_path):
    e = FigmaEye()
    try:
        e.start(PROTO)
        obs = e.observe(tmp_path / "live.png")
        assert e.drawn(obs.screenshot.read_bytes())
        assert "figma.com" in obs.url
    finally:
        e.close()
