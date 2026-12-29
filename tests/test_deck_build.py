import json
import os
import re
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from rb.audit.types import Box, Finding
from rb.types import Action
from tests.test_deck_data import _img, _mk_audit, _mk_run, bd

# Pixel layout of the deck depends on the installed fonts (the CI Linux image has other metrics),
# so these geometry checks run on a developer machine only.
local_layout = pytest.mark.skipif(bool(os.environ.get("CI")), reason="layout depends on installed fonts")

EVIL = "</script><img src=x onerror=\"window.__pwned=1\"> \u2028 строка\nдва"


@pytest.fixture
def runs(tmp_path):
    r4 = tmp_path / "r4"
    r4.mkdir()
    _img(r4, "s0.png", 430, 932, extra=b"r0")
    _mk_run(r4, [("s0.png", Action("click", text="Войти"))])
    a = tmp_path / "a"
    a.mkdir()
    _img(a, "1.png", 430, 932, extra=b"a1")
    _mk_audit(a, "claude", [("1.png", [
        Finding("N6", 4, "debt", EVIL, "правка", Box(300, 730, 50, 50)),
        Finding("N8", 5, "critical", "контраст", "правка", Box(70, 230, 280, 70)),
        Finding("Y2", 2, "minor", "мелко", "правка", Box(80, 760, 200, 12)),
        Finding("N1", 2, "minor", "без рамки", "правка", None)])])
    b = tmp_path / "b"
    b.mkdir()
    _img(b, "x.png", 430, 932, extra=b"b1")
    _mk_audit(b, "codex", [("x.png", [Finding("N1", 3, "debt", "п", "п", None)])])
    return tmp_path


@pytest.fixture
def deck(runs):
    return bd.build_deck(runs, "r4", "a", "b", runs / "out" / "deck.html")


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def _open(browser, path, w=1440, h=900, **ctx):
    context = browser.new_context(viewport={"width": w, "height": h}, **ctx)
    page = context.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.route(re.compile(r"^https?://"), lambda route: route.abort())  # offline: fonts fall back
    page.goto(path.as_uri())
    page.wait_for_function("window.deck !== undefined")
    return page


def _active(page):
    return page.get_attribute("#deck", "data-active")


def test_has_exactly_5_slides(deck):
    html = deck.read_text(encoding="utf-8")
    assert re.findall(r'<section class="slide" data-slide="(\d)"', html) == ["1", "2", "3", "4", "5"]


def test_no_external_scripts_or_images(deck):
    html = deck.read_text(encoding="utf-8")
    assert "<script src" not in html
    assert not re.search(r"<img[^>]+src=[\"']?https?:", html)
    hosts = {h for h in re.findall(r"https?://([^/\"'\s)>]+)", html) if h != "www.w3.org"}  # svg namespace
    assert hosts == {"fonts.googleapis.com", "fonts.gstatic.com"}


def test_data_embedded_once_and_script_safe(deck, browser):
    html = deck.read_text(encoding="utf-8")
    assert html.count('id="deck-data"') == 1
    assert html.count("</script") == html.count("<script")
    assert "\u2028" not in html and "__DECK_DATA__" not in html
    data = json.loads(re.search(r'id="deck-data">(.*?)</script>', html, re.S).group(1))
    assert len(data["images"]) == 3 and all(html.count(u) == 1 for u in data["images"])
    page = _open(browser, deck)
    assert page.evaluate("JSON.parse(document.getElementById('deck-data').textContent)"
                         ".audits[0].screens[0].findings.some(f => f.problem === %s)" % json.dumps(EVIL))
    assert page.evaluate("window.__pwned") is None
    assert page.errors == []


def test_keyboard_arrows_change_slide(deck, browser):
    page = _open(browser, deck)
    assert _active(page) == "1"
    page.keyboard.press("ArrowRight")
    assert _active(page) == "2"
    page.keyboard.press("PageDown")
    page.keyboard.press("Space")
    assert _active(page) == "4"
    page.keyboard.press("ArrowLeft")
    assert _active(page) == "3"
    page.keyboard.press("End")
    page.keyboard.press("ArrowRight")
    assert _active(page) == "5"
    assert page.evaluate("document.querySelectorAll('.slide.is-active').length") == 1


def test_wheel_one_step_per_gesture(deck, browser):
    page = _open(browser, deck)
    page.mouse.move(700, 450)
    for _ in range(40):  # a trackpad flick: many small events in a row
        page.mouse.wheel(0, 30)
        page.wait_for_timeout(8)
    assert _active(page) == "2"
    page.wait_for_timeout(1000)
    page.mouse.wheel(0, 30)
    page.wait_for_timeout(50)
    assert _active(page) == "3"
    page.wait_for_timeout(1000)
    page.mouse.wheel(0, -30)
    page.wait_for_timeout(50)
    assert _active(page) == "2"


def test_dots_and_overview_esc(deck, browser):
    page = _open(browser, deck)
    dots = page.locator("#dots button")
    assert dots.count() == 5
    dots.nth(3).click()
    assert _active(page) == "4"
    assert dots.nth(3).get_attribute("aria-current") == "true"
    page.keyboard.press("Escape")
    assert "overview" in page.get_attribute("#deck", "class")
    page.wait_for_timeout(900)
    boxes = [page.locator(f'.slide[data-slide="{i}"]').bounding_box() for i in range(1, 6)]
    assert all(b["width"] < 700 and b["x"] >= 0 and b["x"] + b["width"] <= 1440 for b in boxes)
    page.locator('.slide[data-slide="2"]').click()
    assert "overview" not in (page.get_attribute("#deck", "class") or "")
    assert _active(page) == "2"
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    assert "overview" not in (page.get_attribute("#deck", "class") or "")
    assert page.errors == []


@local_layout
@pytest.mark.parametrize("w,h", [(390, 844), (1280, 720), (1440, 900), (1920, 1080)])
def test_no_horizontal_scroll_at_390_and_1920(deck, browser, w, h):
    page = _open(browser, deck, w, h)
    for n in (1, 2):
        page.evaluate(f"deck.go({n})")
        page.wait_for_timeout(1300)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator(f'.slide[data-slide="{n}"]').evaluate(
            "s => s.scrollWidth <= s.clientWidth && s.scrollHeight <= s.clientHeight")
    page.locator(".slide[data-slide='2'] .step").nth(1).click()  # the longest detail
    page.wait_for_timeout(800)
    assert page.locator('.slide[data-slide="2"]').evaluate("s => s.scrollHeight <= s.clientHeight")
    panel = page.locator("#s2-panel").bounding_box()
    assert panel["y"] + panel["height"] <= page.locator("#dots").bounding_box()["y"]
    page.evaluate("deck.go(1)")
    page.wait_for_timeout(1600)
    b = page.locator("#s1-phone").bounding_box()
    assert b["x"] >= 0 and b["y"] >= 0 and b["x"] + b["width"] <= w and b["y"] + b["height"] <= h
    assert b["height"] > h * 0.4


def test_slide1_shows_phone_with_boxes_appearing(deck, browser):
    page = _open(browser, deck)
    assert page.locator("#s1-phone img").count() == 1
    assert page.locator("#s1-phone .box.on").count() < 3  # they appear one by one
    page.wait_for_function("document.querySelectorAll('#s1-phone .box.on').length === 3", timeout=5000)
    # numbered like the report: critical first, then debt, then minor by score
    assert page.locator("#s1-phone .box span").all_text_contents() == ["1", "2", "3"]
    assert page.locator("#s1-phone .box").first.get_attribute("class").startswith("box k-critical")
    color = page.locator("#s1-phone .box").first.evaluate("e => getComputedStyle(e).borderTopColor")
    assert color == "rgb(225, 25, 66)"
    assert page.locator("#s1-phone .box").first.evaluate("e => getComputedStyle(e).borderTopWidth") == "3px"
    assert page.locator("#s1-caps .cap.on").count() == 3
    assert "4" in page.locator("#s1-meta").inner_text()  # findings count comes from data
    assert page.errors == []


def test_slide2_click_opens_detail_about_api_keys_and_read_only(deck, browser):
    page = _open(browser, deck)
    page.keyboard.press("ArrowRight")
    steps = page.locator(".slide[data-slide='2'] .step")
    assert steps.count() == 3
    assert steps.all_inner_texts()[2].startswith("03")
    panel = page.locator("#s2-panel")
    assert "on" not in panel.get_attribute("class")
    page.wait_for_timeout(900)
    steps.nth(1).click()
    assert steps.nth(1).get_attribute("aria-expanded") == "true"
    page.wait_for_timeout(800)
    assert panel.evaluate("e => getComputedStyle(e).opacity") == "1"
    text = panel.inner_text()
    assert "ключи API не нужны" in text and "официальная программа модели" in text
    assert ("Claude может только открыть снимок экрана, Codex работает в режиме только чтения. "
            "Это ограничение, полной защитой оно не проверено.") in text
    assert "Только чтение, без гарантий" in text and "Режим только чтение" not in text
    assert "ничего не меняет" not in text.lower()
    texts = {1: text}
    for i in (0, 2):
        steps.nth(i).click()
        page.wait_for_timeout(100)
        texts[i] = panel.inner_text()
    assert ("Модель получает снимок экрана. Для страниц HTML ей еще передаются надписи на кнопках. "
            "Адрес и код страницы она не получает.") in texts[0]
    assert "названия кнопок" not in texts[0]
    lead = page.locator(".slide[data-slide='2'] .lead").inner_text()
    assert lead == "Три шага. Программа модели запускается на вашем компьютере, а снимок экрана уходит модели вендора."
    assert "только картинку" not in texts[0]
    assert ("Отчет и снимки хранятся у вас на компьютере. "
            "Снимок экрана отправляется модели через ее официальную программу.") in texts[2]
    whole = page.locator(".slide[data-slide='2']").inner_text() + "".join(texts.values())
    assert "остается у вас" not in whole.lower() and "все происходит" not in whole.lower()
    assert "\u0451" not in whole.lower() and "\u2014" not in whole


def test_only_transform_and_opacity_are_animated(deck):
    html = deck.read_text(encoding="utf-8")
    css = re.search(r"<style>(.*?)</style>", html, re.S).group(1)
    # visibility is a discrete switch delayed until the fade ends, not an animation
    allowed = {"opacity", "transform", "visibility", "none"}
    found = []
    for m in re.finditer(r"transition(?:-property)?\s*:\s*([^;}]+)", css):
        for item in m.group(1).split(","):
            prop = item.replace("!important", "").split()[0]
            found.append(prop)
            assert prop in allowed, f"transition of {prop}: {m.group(0)}"
    assert "opacity" in found and "transform" in found
    for body in re.findall(r"@keyframes\s+[\w-]+\s*\{((?:[^{}]*\{[^{}]*\})*)\s*\}", css):
        for prop in re.findall(r"([\w-]+)\s*:", body):
            assert prop in {"opacity", "transform"}, f"keyframes animate {prop}"


def test_step_cards_fade_in_with_reveal(deck, browser):
    page = _open(browser, deck)
    step = page.locator(".slide[data-slide='2'] .step").first
    props = step.evaluate("e => getComputedStyle(e).transitionProperty")
    assert set(p.strip() for p in props.split(",")) == {"opacity", "transform"}
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(250)
    assert float(step.evaluate("e => getComputedStyle(e).opacity")) < 1  # still fading, not snapped
    page.wait_for_timeout(2000)
    assert step.evaluate("e => getComputedStyle(e).opacity") == "1"


def test_reduced_motion_disables_animation(deck, browser):
    page = _open(browser, deck, reduced_motion="reduce")
    assert page.locator("#s1-phone .box.on").count() == 3  # no waiting
    dur = page.locator('.slide[data-slide="1"]').evaluate("e => getComputedStyle(e).transitionDuration")
    assert set(dur.replace(" ", "").split(",")) == {"0s"}
    page.keyboard.press("ArrowRight")
    s2 = page.locator('.slide[data-slide="2"]')
    assert s2.evaluate("e => getComputedStyle(e).opacity") == "1"
    assert page.locator(".slide[data-slide='2'] .h2").evaluate("e => getComputedStyle(e).opacity") == "1"


def test_missing_image_and_size_render_placeholder(runs, tmp_path, browser):
    data = bd.load_deck_data(runs, "r4", "a", "b")
    data["audits"][0]["screens"][0]["image"] = None
    data["audits"][0]["screens"][0]["size"] = None
    out = tmp_path / "none.html"
    out.write_text(bd.render_deck(data), encoding="utf-8")
    page = _open(browser, out)
    assert page.locator("#s1-phone .empty").count() == 1
    assert page.locator("#s1-phone .box").count() == 0
    data["audits"][0]["screens"] = []
    out.write_text(bd.render_deck(data), encoding="utf-8")
    page = _open(browser, out)
    assert page.locator("#s1-phone .empty").count() == 1
    page.keyboard.press("ArrowRight")
    assert _active(page) == "2" and page.errors == []


def test_cli_missing_runs_exits_2_in_russian(tmp_path, capsys):
    assert bd.main(["--runs", str(tmp_path / "nope"), "--out", str(tmp_path / "d.html")]) == 2
    assert "Не найдена папка" in capsys.readouterr().err
    assert not (tmp_path / "d.html").exists()


# ---------- slides 3 and 4 ----------

import base64
import struct
import zlib


def _real_png(w, h, rgb):
    """A small PNG that a browser can decode (the fixture PNGs above are headers only)."""
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _uri(w, h, rgb):
    return "data:image/png;base64," + base64.b64encode(_real_png(w, h, rgb)).decode()


def _fd(rid, score, klass, problem, box=(4, 4, 20, 10)):
    return {"rule_id": rid, "score": score, "klass": klass, "problem": problem, "fix": "совет " + problem,
            "box": dict(zip("xywh", box)) if box else None}


def _audit_dict(model, cli_model, screens):
    by_class = {"critical": 0, "debt": 0, "minor": 0}
    for s in screens:
        for f in s["findings"]:
            by_class[f["klass"]] = by_class.get(f["klass"], 0) + 1
    return {"model": model, "cli_model": cli_model, "total": sum(by_class.values()),
            "by_class": by_class, "screens": screens}


def _deck_data():
    # screen 1 of audit A: 7 findings in a shuffled order; report order gives p1..p7
    s1 = [_fd("N3", 3, "debt", "p4"), _fd("N1", 3, "critical", "p2"), _fd("Y2", 1, "minor", "p7"),
          _fd("N8", 5, "critical", "p1", box=None), _fd("N6", 2, "debt", "p5"), _fd("Y9", 4, "debt", "p3"),
          _fd("N5", 2, "minor", "p6")]
    a = _audit_dict("claude", None, [
        {"label": "главный", "image": 0, "size": [43, 93], "findings": s1},
        {"label": "пустой", "image": 1, "size": [43, 93], "findings": []},
        {"label": "без размера", "image": 2, "size": None,
         "findings": [_fd("ZZ", 2, "weird", "странный класс"), _fd("N2", 4, "debt", "p-size-none")]},
        {"label": "без картинки", "image": None, "size": None, "findings": [_fd("N4", 3, "minor", "p-no-image")]},
    ])
    b = _audit_dict("codex", "gpt-test", [
        {"label": "главный", "image": 0, "size": [43, 93],
         "findings": [_fd("N7", 2, "minor", "codex-1"), _fd("N9", 3, "debt", "codex-2")]},
    ])
    return {
        "images": [_uri(43, 93, (40, 90, 220)), _uri(43, 93, (220, 90, 40)), _uri(60, 80, (40, 200, 90))],
        "run4": {"model": "claude", "steps": [
            {"index": 0, "comment": "первый шаг, все понятно", "action_text": "Нажимает на 10,20",
             "note_type": "good", "tap": [10, 20], "image": 0},
            {"index": 1, "comment": "второй шаг", "action_text": "Прокручивает страницу",
             "note_type": "warning", "tap": None, "image": 1},
            {"index": 2, "comment": "третий шаг", "action_text": "Заканчивает сценарий",
             "note_type": "note", "tap": None, "image": 2},
        ]},
        "audits": [a, b],
        "rules": [{"id": r.id, "title": r.title, "description": r.description, "look_for": r.look_for,
                   "related": r.related} for r in bd.load_catalog()],
        "catalog_version": "v",
    }


@pytest.fixture
def rich(tmp_path):
    data = _deck_data()
    out = tmp_path / "rich.html"
    out.write_text(bd.render_deck(data), encoding="utf-8")
    return out, data


def _phone_img(page, sel):
    return page.locator(f"{sel} .layer.on").last.get_attribute("data-img")


def _nums(page):
    return page.locator("#s4-list .fnd .num").all_text_contents()


def test_slide3_stepper_changes_phone_and_comment(rich, browser):
    out, data = rich
    steps = data["run4"]["steps"]
    page = _open(browser, out)
    page.evaluate("deck.go(3)")
    assert page.locator("#s3-film .thumb").count() == len(steps)

    def state():
        return (_phone_img(page, "#s3-phone"), page.locator("#s3-q").text_content(),
                page.locator("#s3-act").text_content(), page.locator("#s3-note").text_content())

    def expect(k):
        s = steps[k]
        label = {"good": "Хорошо", "warning": "Замечание", "note": "Заметка"}[s["note_type"]]
        assert state() == (str(s["image"]), s["comment"], s["action_text"], label)
        assert page.locator("#s3-count").text_content().startswith(f"Шаг 0{k + 1} / 0{len(steps)}")
        assert page.locator("#s3-film .thumb").nth(k).get_attribute("aria-current") == "true"
        assert page.locator("#s3-range").input_value() == str(k + 1)

    expect(0)
    assert page.locator("#s3-phone .layer.on .tap").count() == 1  # the point the model pressed
    assert page.locator("#s3-prev").is_disabled()
    page.locator("#s3-next").click()
    expect(1)
    assert page.locator("#s3-phone .layer.on .tap").count() == 0
    page.locator("#s3-film .thumb").nth(2).click()
    expect(2)
    assert page.locator("#s3-next").is_disabled()
    page.locator("#s3-range").fill("1")  # the slider
    expect(0)
    assert page.locator("#s3-prev").is_disabled()  # at the start
    assert page.errors == []


def test_slide3_keyboard_steps_first_then_leaves_slide(rich, browser):
    out, data = rich
    n = len(data["run4"]["steps"])
    page = _open(browser, out)
    page.evaluate("deck.go(3)")
    assert "шаги" in page.locator(".keys").text_content()
    for k in range(1, n):
        page.keyboard.press("ArrowRight")
        assert _active(page) == "3"
        assert page.locator("#s3-q").text_content() == data["run4"]["steps"][k]["comment"]
    page.keyboard.press("ArrowRight")  # no steps left: the next slide
    assert _active(page) == "4"
    assert "шаги" not in page.locator(".keys").text_content()
    page.keyboard.press("ArrowLeft")
    assert _active(page) == "3"
    page.keyboard.press("ArrowLeft")  # back one step, still on the slide
    assert _active(page) == "3"
    assert page.locator("#s3-q").text_content() == data["run4"]["steps"][n - 2]["comment"]
    page.keyboard.press("ArrowDown")  # down always goes to the next slide
    assert _active(page) == "4"
    page.evaluate("deck.go(3)")
    page.locator("#s3-range").focus()  # the focused slider does not step twice
    page.keyboard.press("ArrowRight")
    assert page.locator("#s3-range").input_value() == str(n)


def test_slide3_handles_step_without_image(rich, tmp_path, browser):
    _, data = rich
    data["run4"]["steps"][1]["image"] = None
    data["run4"]["steps"][1]["comment"] = ""
    out = tmp_path / "noimg.html"
    out.write_text(bd.render_deck(data), encoding="utf-8")
    page = _open(browser, out)
    page.evaluate("deck.go(3)")
    page.locator("#s3-next").click()
    assert page.locator("#s3-phone .layer.on .empty").text_content() == "Снимок шага недоступен"
    assert page.locator("#s3-phone .layer.on img").count() == 0
    assert page.locator("#s3-film .thumb").nth(1).locator(".tph").count() == 1
    assert page.locator("#s3-q").text_content() == "Модель не оставила комментарий"
    page.locator("#s3-next").click()
    assert _phone_img(page, "#s3-phone") == "2"
    data["run4"]["steps"] = []
    out.write_text(bd.render_deck(data), encoding="utf-8")
    page = _open(browser, out)
    page.evaluate("deck.go(3)")
    assert page.locator("#s3-film .thumb").count() == 0
    assert page.locator("#s3-q").text_content() == "В прогоне нет шагов"
    page.keyboard.press("ArrowRight")
    assert _active(page) == "4" and page.errors == []


def _counters(page):
    return (page.locator("#s4-cnts .cnt-total b").text_content(),
            [page.locator(f"#s4-cnts .cnt.k-{k} b").text_content() for k in ("critical", "debt", "minor")])


def _expected_counters(a):
    return (str(a["total"]), [str(a["by_class"][k]) for k in ("critical", "debt", "minor")])


def test_slide4_counter_label_counts_only_checked_screens(rich, tmp_path, browser):
    _, data = rich
    ss = data["audits"][0]["screens"]
    assert len(ss) >= 2
    ss[-1].update(status="error", findings=[])
    out = tmp_path / "e.html"
    out.write_text(bd.render_deck(data), encoding="utf-8")
    page = _open(browser, out, reduced_motion="reduce")
    page.evaluate("deck.go(4)")
    n = len(ss) - 1
    assert f" на {n} " in page.locator("#s4-cnts .cnt-total span").text_content()
    page.locator("#s4-shots button").last.click()
    assert page.locator("#s4-list .c4-none").text_content() == "Модель не смогла проверить этот экран"
    assert page.errors == []


def test_slide4_model_toggle_switches_findings_and_counters(rich, browser):
    out, data = rich
    a, b = data["audits"]
    page = _open(browser, out, reduced_motion="reduce")
    page.evaluate("deck.go(4)")
    models = page.locator("#s4-models button")
    assert models.all_text_contents() == ["Claude", "Codexgpt-test"]
    assert _counters(page) == _expected_counters(a)
    assert page.locator("#s4-shots .shot").count() == len(a["screens"])
    assert page.locator("#s4-fstat").text_content() == f"По фильтру: {a['total']} из {a['total']}"
    models.nth(1).click()
    assert models.nth(1).get_attribute("aria-pressed") == "true"
    assert _counters(page) == _expected_counters(b)
    assert page.locator("#s4-shots .shot").count() == len(b["screens"])
    assert page.locator("#s4-list .prob").all_text_contents() == ["codex-2", "codex-1"]  # debt before minor
    assert page.locator("#s4-fstat").text_content() == f"По фильтру: {b['total']} из {b['total']}"
    models.nth(0).click()
    assert _counters(page) == _expected_counters(a)
    assert page.locator("#s4-list .prob").all_text_contents() == ["p1", "p2", "p3"]


def test_slide4_class_filter_hides_other_classes(rich, browser):
    out, data = rich
    a = data["audits"][0]
    page = _open(browser, out, reduced_motion="reduce")
    page.evaluate("deck.go(4)")
    page.locator("#s4-kf .kf.k-debt").click()
    page.locator("#s4-kf .kf.k-minor").click()
    assert page.locator("#s4-kf .kf.k-debt").get_attribute("aria-pressed") == "false"
    assert page.locator("#s4-list .badge").all_text_contents() == ["Критичная", "Критичная"]
    assert _nums(page) == ["1", "2"]  # numbers stay as in the report
    assert page.locator("#s4-part").is_hidden()  # two findings: one card
    assert page.locator("#s4-phone .layer.on .box").count() == 1  # p1 has no box
    assert page.locator("#s4-phone .layer.on .box").first.get_attribute("class").startswith("box k-critical")
    n = sum(f["klass"] == "critical" for s in a["screens"] for f in s["findings"])
    assert page.locator("#s4-fstat").text_content() == f"По фильтру: {n} из {a['total']}"
    assert _counters(page) == _expected_counters(a)  # counters count all findings, not the filtered ones
    page.locator("#s4-shots .shot").nth(2).click()  # unknown class and debt only: nothing passes
    assert page.locator("#s4-list .c4-none").text_content() == "Нет находок по фильтру"
    page.locator("#s4-shots .shot").nth(1).click()
    assert page.locator("#s4-list .c4-none").text_content() == "Находок нет"


def test_slide4_score_filter(rich, browser):
    out, data = rich
    a = data["audits"][0]
    page = _open(browser, out, reduced_motion="reduce")
    page.evaluate("deck.go(4)")
    page.locator("#s4-sf .sf").nth(3).click()  # not lower than 4
    assert page.locator("#s4-sf .sf").nth(3).get_attribute("aria-pressed") == "true"
    assert page.locator("#s4-list .sc").all_text_contents() == ["5 из 5", "4 из 5"]
    assert _nums(page) == ["1", "3"]
    n = sum(f["score"] >= 4 for s in a["screens"] for f in s["findings"])
    assert page.locator("#s4-fstat").text_content() == f"По фильтру: {n} из {a['total']}"
    seen = []
    for _ in range(len(a["screens"])):  # walk every card: no score below 4 anywhere
        seen += page.locator("#s4-list .sc").all_text_contents()
        if page.locator("#s4-next").is_disabled():
            break
        page.locator("#s4-next").click()
    assert seen == ["5 из 5", "4 из 5", "4 из 5"]
    page.locator("#s4-sf .sf").nth(0).click()
    assert page.locator("#s4-fstat").text_content() == f"По фильтру: {a['total']} из {a['total']}"


def test_slide4_max_3_findings_per_card_with_part_label(rich, browser):
    out, data = rich
    page = _open(browser, out, reduced_motion="reduce")
    page.evaluate("deck.go(4)")
    assert page.locator("#s4-where").text_content() == "Экран 1 из 4"
    assert page.locator("#s4-label").text_content() == "главный"
    parts = []
    for _ in range(3):
        parts.append((page.locator("#s4-part").text_content(), _nums(page),
                      page.locator("#s4-list .prob").all_text_contents(),
                      page.locator("#s4-phone .layer.on .box span").all_text_contents()))
        page.locator("#s4-next").click()
    assert parts == [
        ("часть 1 из 3", ["1", "2", "3"], ["p1", "p2", "p3"], ["2", "3"]),  # p1 has no box
        ("часть 2 из 3", ["4", "5", "6"], ["p4", "p5", "p6"], ["4", "5", "6"]),
        ("часть 3 из 3", ["7"], ["p7"], ["7"]),
    ]
    assert page.locator("#s4-list .fnd").count() <= 3
    assert page.locator("#s4-where").text_content() == "Экран 2 из 4"  # past the last part: next screen
    page.locator("#s4-prev").click()
    assert page.locator("#s4-part").text_content() == "часть 3 из 3"
    page.locator("#s4-shots .shot").nth(0).click()
    first = page.locator("#s4-list .fnd").first
    assert first.locator(".nobox").count() == 1  # a finding without a box is listed, but not boxed
    assert first.locator(".meter i.on").count() == 5 and first.locator(".meter i").count() == 5
    assert page.locator("#s4-list .fnd").nth(1).locator(".meter i.on").count() == 3


def test_slide4_edge_screens_unknown_class_size_and_image_none(rich, browser):
    out, data = rich
    page = _open(browser, out, reduced_motion="reduce")
    page.evaluate("deck.go(4)")
    page.locator("#s4-shots .shot").nth(2).click()  # size None, image present
    assert page.locator("#s4-list .prob").all_text_contents() == ["p-size-none", "странный класс"]
    odd = page.locator("#s4-list .fnd").nth(1)
    assert "k-other" in odd.get_attribute("class") and odd.locator(".badge").text_content() == "weird"
    assert odd.locator(".badge").evaluate("e => getComputedStyle(e).color") == "rgb(142, 154, 173)"
    assert page.locator("#s4-phone .layer.on img").count() == 1
    assert page.locator("#s4-phone .layer.on .box").count() == 0  # like the report: no size, no boxes
    page.wait_for_function("(() => { const p = document.getElementById('s4-phone');"
                           " return Math.abs(p.offsetWidth / p.offsetHeight - 60 / 80) < 0.03; })()")
    page.locator("#s4-shots .shot").nth(3).click()  # no image
    assert page.locator("#s4-phone .layer.on .empty").count() == 1
    assert page.locator("#s4-list .prob").all_text_contents() == ["p-no-image"]
    assert page.errors == []


def test_slide4_rule_tooltip_shows_catalog_text(rich, browser):
    out, data = rich
    rules = {r["id"]: r for r in data["rules"]}
    page = _open(browser, out, reduced_motion="reduce")
    page.evaluate("deck.go(4)")
    tip = page.locator("#s4-tip")
    assert "on" not in tip.get_attribute("class")
    chip = page.locator("#s4-list .rule").first
    assert chip.text_content() == "N8 · " + rules["N8"]["title"]
    chip.hover()
    assert "on" in tip.get_attribute("class")
    assert tip.locator("b").text_content() == rules["N8"]["title"]
    assert tip.locator("p").text_content() == rules["N8"]["description"]
    box = tip.bounding_box()
    assert box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["width"] <= 1440 and box["y"] + box["height"] <= 900
    page.mouse.move(5, 5)
    assert "on" not in tip.get_attribute("class")
    page.locator("#s4-list .rule").nth(1).focus()  # keyboard users get the same text
    assert "on" in tip.get_attribute("class")
    assert tip.locator("p").text_content() == rules["N1"]["description"]
    page.locator("#s4-shots .shot").nth(2).click()
    page.locator("#s4-list .rule").nth(1).hover()  # ZZ is not in the catalog
    assert tip.locator("p").text_content() == "Этого правила нет в каталоге"


def test_slide4_counters_animate_to_values_and_final_text_exact(rich, browser):
    out, data = rich
    a = data["audits"][0]
    page = _open(browser, out)
    page.evaluate("deck.go(4)")
    page.wait_for_timeout(120)
    mid = int(page.locator("#s4-cnts .cnt-total b").text_content())
    assert 0 <= mid < a["total"]  # still counting up
    page.wait_for_timeout(1800)
    assert _counters(page) == _expected_counters(a)
    page2 = _open(browser, out, reduced_motion="reduce")
    page2.evaluate("deck.go(4)")
    assert _counters(page2) == _expected_counters(a)  # at once


def test_model_text_inserted_as_text_not_html(rich, tmp_path, browser):
    _, data = rich
    evil = '<img src=x onerror="window.__pwned=1">'
    data["audits"][0]["screens"][0]["findings"][3].update(problem=evil, fix=evil, rule_id=evil)
    data["audits"][0]["screens"][0]["label"] = evil
    data["run4"]["steps"][0].update(comment=evil, action_text=evil, note_type=evil)
    out = tmp_path / "evil.html"
    out.write_text(bd.render_deck(data), encoding="utf-8")
    page = _open(browser, out)
    page.evaluate("deck.go(3)")
    assert page.locator("#s3-q").text_content() == evil
    assert page.locator(".slide[data-slide='3'] .remark img").count() == 0
    page.evaluate("deck.go(4)")
    assert page.locator("#s4-list .prob").first.text_content() == evil
    page.locator("#s4-list .rule").first.hover()
    assert page.locator("#s4-card img").count() == 0 and page.locator("#s4-tip img").count() == 0
    assert page.evaluate("window.__pwned") is None
    assert page.errors == []


# ---------- engine ----------

def test_overview_exit_calls_leave_of_previous_slide(deck, browser):
    page = _open(browser, deck)
    page.wait_for_function("document.querySelectorAll('#s1-phone .box.on').length === 3", timeout=5000)
    page.keyboard.press("Escape")
    page.locator('.slide[data-slide="3"]').click()
    assert _active(page) == "3"
    # slide 1 hides its boxes 700 ms after leave
    page.wait_for_function("document.querySelectorAll('#s1-phone .box.on').length === 0", timeout=5000)


def test_ctrl_wheel_passes_through_for_zoom(deck, browser):
    page = _open(browser, deck)
    res = page.evaluate("""() => {
        const a = new WheelEvent('wheel', {deltaY: 60, ctrlKey: true, bubbles: true, cancelable: true});
        document.body.dispatchEvent(a);
        const b = new WheelEvent('wheel', {deltaY: 60, bubbles: true, cancelable: true});
        const before = document.getElementById('deck').dataset.active;
        document.body.dispatchEvent(b);
        return [a.defaultPrevented, before, b.defaultPrevented];
    }""")
    assert res == [False, "1", True]
    assert _active(page) == "2"  # the plain wheel still moves one slide


def test_slide1_size_none_uses_natural_size(runs, tmp_path, browser):
    data = bd.load_deck_data(runs, "r4", "a", "b")
    data["images"][data["audits"][0]["screens"][0]["image"]] = _uri(60, 80, (40, 90, 220))
    data["audits"][0]["screens"][0]["size"] = None
    out = tmp_path / "nat.html"
    out.write_text(bd.render_deck(data), encoding="utf-8")
    page = _open(browser, out)
    page.wait_for_function("(() => { const p = document.getElementById('s1-phone');"
                           " return Math.abs(p.offsetWidth / p.offsetHeight - 0.75) < 0.03; })()")
    assert page.locator("#s1-phone .box").count() == 0


def _wait_reveal(page):
    """Wait until every reveal element on the active slide has moved into place."""
    page.wait_for_function("[...document.querySelectorAll('.slide.is-active .rv')]"
                           ".every(e => getComputedStyle(e).transform === 'none')", timeout=8000)
    page.wait_for_timeout(100)  # one more resize hook round


FIT_SIZES = [(390, 844), (375, 667), (414, 736), (768, 1024), (800, 900), (900, 700), (1024, 600),
             (1280, 720), (1366, 640), (1440, 780), (1440, 800), (1512, 860), (1440, 900), (1920, 1080)]


@pytest.mark.parametrize("w,h", FIT_SIZES)
def test_slides_3_and_4_fit_without_scroll(rich, browser, w, h):
    out, _ = rich
    page = _open(browser, out, w, h)
    for n, ph in ((3, "#s3-phone"), (4, "#s4-phone")):
        page.evaluate(f"deck.go({n})")
        _wait_reveal(page)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator(f'.slide[data-slide="{n}"]').evaluate(
            "s => s.scrollWidth <= s.clientWidth && s.scrollHeight <= s.clientHeight")
        b = page.locator(ph).bounding_box()
        assert b["x"] >= 0 and b["y"] >= 0 and b["x"] + b["width"] <= w and b["y"] + b["height"] <= h
        dots = page.locator("#dots").bounding_box()["y"]
        ctrls = "#s3-next, #s3-range, #s3-film" if n == 3 else "#s4-card, #s4-sf, #s4-kf, #s4-models"
        for c in page.locator(ctrls).all():
            cb = c.bounding_box()
            assert cb["x"] >= 0 and cb["x"] + cb["width"] <= w and cb["y"] + cb["height"] <= dots + 1, c
        if n == 3:
            film = page.locator("#s3-film").bounding_box()
            assert film["y"] + film["height"] <= dots, (film, dots)
        else:
            assert page.locator("#s4-list").evaluate("e => e.clientHeight") >= 120
    assert page.errors == []


def test_slide3_and_slide4_name_the_same_screenshot_the_same_step(tmp_path, browser):
    r4 = tmp_path / "r4"
    r4.mkdir()
    names = [f"s{i}.png" for i in range(3)]
    for i, n in enumerate(names):
        _img(r4, n, 430, 932, extra=b"img%d" % i)
    _mk_run(r4, [(n, Action("click", text="10,20")) for n in names])
    a = tmp_path / "a"
    a.mkdir()
    from rb.audit.types import AuditRun, Screen, ScreenAudit
    from rb.audit.store import save_audit
    run = AuditRun(model="claude", cli_model=None, cli_version="1", source="s", catalog_version="v", started="now")
    for i in range(3):  # an old audit, numbered from 0
        _img(a, f"x{i}.png", 430, 932, extra=b"img%d" % i)
        run.screens.append(ScreenAudit(Screen(f"s{i}", f"шаг {i}", a / f"x{i}.png"), [], "ok"))
    save_audit(run, a)
    b = tmp_path / "b"
    b.mkdir()
    _img(b, "y.png", 430, 932, extra=b"other")
    _mk_audit(b, "codex", [("y.png", [])])
    out = bd.build_deck(tmp_path, "r4", "a", "b", tmp_path / "d.html")
    page = _open(browser, out, reduced_motion="reduce")
    page.evaluate("deck.go(3)")
    page.locator("#s3-film .thumb").nth(1).click()
    s3 = page.locator("#s3-count").text_content()
    assert s3.startswith("Шаг 02")
    assert page.locator("#s3-act").text_content() == "Нажимает в отмеченную точку"
    assert not re.search(r"\d\s*,\s*\d", page.locator("#s3-act").text_content())
    img3 = _phone_img(page, "#s3-phone")
    page.evaluate("deck.go(4)")
    page.locator("#s4-shots .shot").nth(1).click()
    assert _phone_img(page, "#s4-phone") == img3  # the same screenshot
    assert page.locator("#s4-label").text_content() == "шаг 2"


def test_slide4_tab_to_chip_in_scrolled_list_keeps_tooltip(rich, tmp_path, browser):
    _, data = rich
    for k, f in enumerate(data["audits"][0]["screens"][0]["findings"]):
        f["problem"] = f["problem"] + " " + "длинное описание проблемы " * 12
    out = tmp_path / "long.html"
    out.write_text(bd.render_deck(data), encoding="utf-8")
    page = _open(browser, out, 390, 844, reduced_motion="reduce")
    page.evaluate("deck.go(4)")
    lst = page.locator("#s4-list")
    assert lst.evaluate("e => e.scrollHeight > e.clientHeight")
    lst.evaluate("e => { e.scrollTop = e.scrollHeight; }")
    page.wait_for_timeout(100)
    page.locator("#s4-next").focus()
    page.keyboard.press("Tab")  # the first chip, scrolled out of view above
    assert page.evaluate("document.activeElement.classList.contains('rule')")
    page.wait_for_timeout(300)
    assert lst.evaluate("e => e.scrollTop") < 50  # the list scrolled back to the chip
    assert "on" in page.locator("#s4-tip").get_attribute("class")
    assert page.locator("#s4-tip b").text_content() == {r["id"]: r for r in data["rules"]}["N8"]["title"]
    page.locator("#s4-next").focus()  # focus leaves: the tooltip hides
    assert "on" not in page.locator("#s4-tip").get_attribute("class")


S5_LIMITS = {
    "figma": "Кадры Figma перечисляются вручную в параметре --nodes. Автоматического поиска кадров пока нет.",
    "splash": "Кадр с переходом по таймеру, например заставку, снять нельзя: пока программа ждет отрисовки, "
              "прототип уходит на следующий экран.",
    "terms": "Условия вендоров неоднозначны. Это серая зона, не юридическая консультация. "
             "Прочитайте условия вендоров перед раздачей команде. "
             "Каждый работает под своей подпиской и не передает доступ другим.",
}
S5_COMMANDS = [
    'git clone "<адрес репозитория>" research-boost && cd research-boost',
    "python3 -m venv .venv && .venv/bin/pip install -e .",
    '.venv/bin/rb audit --folder "путь/к/скриншотам" --model claude',
]


def test_slide5_limit_cards_open_with_exact_text(rich, browser):
    out, data = rich
    page = _open(browser, out)
    page.evaluate("deck.go(5)")
    page.wait_for_timeout(1200)
    cards = page.locator("#s5-limits .lim")
    assert cards.count() == 4
    for key, text in S5_LIMITS.items():
        page.locator(f'#s5-limits .lim[data-key="{key}"]').click()
        assert page.locator(f'#s5-limits .lim[data-key="{key}"]').get_attribute("aria-expanded") == "true"
        assert page.locator("#s5-detail").text_content() == text
    a, b = data["audits"]
    page.locator('#s5-limits .lim[data-key="models"]').focus()  # focus opens too
    assert page.locator("#s5-detail").text_content() == (
        f"На одних и тех же экранах Claude дал {a['total']} находок, Codex {b['total']}. "
        "Находки это мнение модели, их стоит проверить.")
    assert page.errors == []


def test_slide5_models_totals_follow_data(rich, tmp_path, browser):
    _, data = rich
    data["audits"][0]["total"] = 41
    data["audits"][1]["total"] = 3
    out = tmp_path / "t.html"
    out.write_text(bd.render_deck(data), encoding="utf-8")
    page = _open(browser, out)
    page.evaluate("deck.go(5)")
    page.locator('#s5-limits .lim[data-key="models"]').click()
    assert "Claude дал 41 находку, Codex 3." in page.locator("#s5-detail").text_content()


def test_slide5_no_vendor_permission_claims(rich, browser):
    out, _ = rich
    page = _open(browser, out)
    page.evaluate("deck.go(5)")
    texts = [page.locator('.slide[data-slide="5"]').inner_text()]
    for c in page.locator("#s5-limits .lim").all():
        c.click()
        texts.append(page.locator("#s5-detail").text_content())
    whole = " ".join(texts).lower()
    for w in ("разреш", "запрещ", "позволя", "легальн", "законн"):
        assert w not in whole, w
    assert "ё" not in whole and "—" not in whole
    assert "каждый работает под своей подпиской и не передает доступ другим." in whole


def test_slide5_roadmap_has_4_planned_cards(rich, browser):
    out, _ = rich
    page = _open(browser, out)
    page.evaluate("deck.go(5)")
    cards = page.locator("#s5-road .road")
    assert cards.count() == 4
    for c in cards.all():
        assert c.locator(".chip").text_content() == "в планах"
    names = " | ".join(cards.locator("b").all_text_contents())
    for w in ("Gemini", "№1", "№3", "целевой аудитории", "Figma"):
        assert w in names, w
    assert not re.search(r"20\d\d|квартал|месяц", page.locator("#s5-road").inner_text())
    subs = cards.locator(".sub").all_text_contents()
    assert "brain-out" not in " ".join(subs)
    assert subs[1] == "№1 создает прототип, №3 третий агент из исходной презентации. В первую версию не входят."
    assert subs[2] == "Описание аудитории добавляется в запрос к модели"


def test_slide5_playwright_note_is_not_a_command(rich, browser):
    out, _ = rich
    page = _open(browser, out)
    page.evaluate("deck.go(5)")
    assert page.locator("#s5-cmds code").count() == 3
    note = page.locator("#s5-note").inner_text()
    assert ".venv/bin/playwright install chromium" in note and "Figma" in note
    assert "Нужен установленный и авторизованный claude или codex." in note


def test_slide5_copy_button_copies_three_commands(rich, browser):
    out, _ = rich
    page = _open(browser, out)
    page.evaluate("""() => { window.__clip = null;
      Object.defineProperty(navigator, 'clipboard', {configurable: true,
        value: {writeText: t => { window.__clip = t; return Promise.resolve(); }}}); }""")
    page.evaluate("deck.go(5)")
    page.wait_for_timeout(1200)
    assert page.locator("#s5-cmds code").all_text_contents() == S5_COMMANDS
    btn = page.locator("#s5-copy")
    assert btn.text_content() == "Копировать"
    btn.click()
    page.wait_for_function("window.__clip !== null")
    clip = page.evaluate("window.__clip")
    assert clip == " && ".join(S5_COMMANDS) and "\n" not in clip
    assert clip.startswith('git clone "<адрес репозитория>" research-boost && cd research-boost && python3')
    assert btn.text_content() == "Скопировано"
    page.wait_for_function("document.getElementById('s5-copy').textContent === 'Копировать'", timeout=5000)


def test_slide5_copy_falls_back_to_selecting_text(rich, browser):
    out, _ = rich
    page = _open(browser, out)
    page.evaluate("Object.defineProperty(navigator, 'clipboard', {configurable: true, value: undefined})")
    page.evaluate("deck.go(5)")
    page.locator("#s5-copy").click()
    assert page.evaluate("getSelection().toString()").strip().split("\n") == S5_COMMANDS
    assert page.errors == []


@local_layout
@pytest.mark.parametrize("w,h", FIT_SIZES)
def test_slide5_fits_or_scrolls_to_every_control(rich, browser, w, h):
    out, _ = rich
    page = _open(browser, out, w, h)
    page.evaluate("deck.go(5)")
    _wait_reveal(page)
    page.locator('#s5-limits .lim[data-key="splash"]').click()  # the longest detail
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator('.slide[data-slide="5"]').evaluate(
        "s => s.scrollWidth <= s.clientWidth && s.scrollHeight <= s.clientHeight")
    head = page.locator(".s5-head").bounding_box()
    assert head["y"] >= 0  # safe center: the top is never cut off
    fits = page.locator("#s5").evaluate("e => e.scrollHeight <= e.clientHeight + 1")
    if w >= 390 and h >= 600 and (w > 900 or h >= 844):
        assert fits  # laptops, tablets and ordinary phones need no scrolling
    dots = page.locator("#dots").bounding_box()["y"]
    for c in page.locator("#s5-limits .lim, #s5-copy, #s5-cmds, #s5-note, #s5-detail, #s5-road").all():
        c.scroll_into_view_if_needed()
        cb = c.bounding_box()
        assert cb["x"] >= 0 and cb["x"] + cb["width"] <= w, c
        assert cb["y"] >= 0 and cb["y"] + cb["height"] <= dots + 1, (c, cb, dots)
    want = "" if fits else "x"  # a slide that scrolls takes only sideways swipes
    page.wait_for_function(f"(document.getElementById('s5').dataset.swipe || '') === '{want}'", timeout=5000)


def test_footer_hint_matches_each_slide(rich, browser):
    out, _ = rich
    page = _open(browser, out, reduced_motion="reduce")
    for n in range(1, 6):
        page.evaluate(f"deck.go({n})")
        hint = page.locator(".keys").text_content()
        assert "Esc обзор" in hint, (n, hint)
        if n == 3:
            assert "шаги" in hint and "слайды" not in hint
        else:
            assert hint == "← → слайды · Esc обзор", (n, hint)


def test_real_build_is_small_and_has_at_most_8_images(tmp_path):
    runs = Path(__file__).resolve().parent.parent / "runs"
    if not all((runs / n).is_dir() for n in (bd.DEFAULT_RUN4, bd.DEFAULT_AUDIT_A, bd.DEFAULT_AUDIT_B)):
        pytest.skip("no real runs in runs/")
    out = bd.build_deck(runs, bd.DEFAULT_RUN4, bd.DEFAULT_AUDIT_A, bd.DEFAULT_AUDIT_B, tmp_path / "deck.html")
    html = out.read_text(encoding="utf-8")
    assert out.stat().st_size < 6 * 1024 * 1024
    assert len(re.findall(r'"data:image/(?:png|jpeg|webp|gif)', html)) <= 8


def test_slide1_text_block_has_no_button_styling(deck, browser):
    page = _open(browser, deck)
    bg = page.locator(".s1 .copy").evaluate("e => [getComputedStyle(e).backgroundColor, getComputedStyle(e).borderTopStyle]")
    assert bg == ["rgba(0, 0, 0, 0)", "none"]
