"""rb ui page in Playwright Chromium with a fake runner: no real model is ever called."""

import json
import re
import sys
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from rb.audit.store import load_audit
from rb.ui.server import UIServer, summarize
from tests.test_ui_server import FAKE, OK, RUN_NAME, make_root
from tests.ui_fake_runner import png_bytes

NEED = {"claude": {"ok": False, "hint": "Войдите командой claude auth login"},
        "codex": {"ok": False, "hint": "Войдите командой codex login"}}
STATUS = {"claude": OK, "codex": NEED["codex"]}


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def srv(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_DELAY", "0.01")
    status = dict(STATUS)
    s = UIServer(make_root(tmp_path), runner=[sys.executable, FAKE], status_fn=lambda m: status.get(m, {"ok": False, "hint": ""}))
    s.status = status  # tests change it, then the page asks again
    s.start_background()
    yield s
    s.close()


@pytest.fixture
def pngs(tmp_path):
    out = []
    for i in range(3):
        p = tmp_path / f"shot{i}.png"
        p.write_bytes(png_bytes(120, 260))
        out.append(str(p))
    return out


def open_page(browser, srv, w=1440, h=900):
    ctx = browser.new_context(viewport={"width": w, "height": h}, reduced_motion="reduce")
    page = ctx.new_page()
    page.goto(srv.url)
    expect(page.locator("#cli-wait")).to_be_hidden()
    return page


SIZES = [(1440, 900), (1280, 720), (390, 844)]
URL = "https://www.figma.com/proto/AbCdEfGhIjKlMnOpQrStUv/Prototype?node-id=1000-2000"
AUD = "# Аудитория: клиенты сервиса, премиум-тариф\n\nЛюди 35 до 55 лет, ценят время."
DEFAULT_PERSONA = "Обычный человек, впервые открывает этот сервис с телефона и хочет быстро решить свою задачу без лишних шагов."


def fill_proto(page, goal="Записаться к врачу"):
    page.fill("#link", URL)
    page.fill("#goal", goal)


def test_default_state_is_three_rows_and_a_button(browser, srv):
    page = open_page(browser, srv)
    card = page.locator("#card")
    expect(card.locator(".row:visible")).to_have_count(3)
    expect(card.locator(".row .lbl")).to_have_text(["Что проверяем", "Какая CLI", "Дотошная проверка"])
    expect(card.get_by_role("textbox")).to_have_count(1)
    expect(card.get_by_role("radio")).to_have_count(0)  # only Claude is ready: nothing to choose
    expect(card.get_by_role("switch")).to_have_count(1)
    expect(card.get_by_role("button")).to_have_text(["выбрать файлы", "?", "Запустить проверку"])
    expect(card.get_by_role("combobox")).to_have_count(0)
    expect(page.locator("#link")).to_have_attribute("placeholder", "Вставьте ссылку или перетащите файлы")
    expect(page.locator("#goal")).to_be_hidden()
    expect(page.locator("#go")).to_have_text("Запустить проверку")
    expect(page.locator("#why")).to_have_text("Вставьте ссылку или добавьте скриншоты или HTML файл")
    expect(page.locator("#tg-d")).to_have_text("3 прохода: стабильнее, но втрое дольше и дороже по подписке")
    assert "97%" in page.locator("#thorough").get_attribute("title")
    page.context.close()


def test_help_icon_opens_on_click_and_closes(browser, srv):
    page = open_page(browser, srv)
    tip = page.locator("#qp")
    expect(tip).to_be_hidden()
    page.locator("#q").click()
    expect(tip).to_be_visible()
    expect(tip).to_contain_text("PNG или JPEG")
    page.keyboard.press("Escape")
    expect(tip).to_be_hidden()
    page.locator("#q").click()
    page.locator("#card .hd").click()
    expect(tip).to_be_hidden()
    page.context.close()


def test_page_has_no_letter_yo(browser, srv):
    page = open_page(browser, srv)
    html = page.content()
    assert "\u0451" not in html and "\u0401" not in html  # the letter yo, small and capital
    page.context.close()


@pytest.mark.parametrize("w,h", SIZES)
def test_whole_form_fits_without_scrolling(browser, srv, w, h):
    page = open_page(browser, srv, w, h)

    def fits():
        assert page.evaluate("() => document.documentElement.scrollWidth") <= w
        assert page.evaluate("() => document.documentElement.scrollHeight") <= h
        box = page.locator("#go").bounding_box()
        assert box["y"] >= 0 and box["y"] + box["height"] <= h
        assert box["x"] >= 0 and box["x"] + box["width"] <= w

    fits()
    fill_proto(page)
    expect(page.locator("#goal")).to_be_visible()
    fits()
    page.click("#thorough")
    fits()
    page.context.close()


def test_goal_line_appears_only_for_a_link(browser, srv, pngs):
    page = open_page(browser, srv)
    goal = page.locator("#goal")
    expect(goal).to_be_hidden()
    page.fill("#link", URL)
    expect(goal).to_be_visible()
    expect(goal).to_have_attribute("placeholder", "Цель, например: записаться к врачу")
    expect(page.locator("#kind")).to_have_text("прототип")
    page.fill("#link", "")
    expect(goal).to_be_hidden()
    page.set_input_files("#file", pngs[:1])
    expect(page.locator("#thumbs .th")).to_have_count(1)
    expect(goal).to_be_hidden()
    expect(page.locator("#link")).to_be_hidden()
    page.context.close()


def test_upload_real_png_and_reject_renamed_text(browser, srv, pngs, tmp_path):
    page = open_page(browser, srv)
    page.set_input_files("#file", pngs[:1])
    expect(page.locator("#thumbs .th")).to_have_count(1)
    expect(page.locator("#kind")).to_have_text("1 из 12")
    box = page.locator("#thumbs .th img").bounding_box()
    assert 36 <= box["height"] <= 44
    fake = tmp_path / "notes.png"
    fake.write_text("this is text, not a picture")
    page.set_input_files("#file", [str(fake)])
    expect(page.locator("#zone-note")).to_contain_text("не PNG, не JPEG и не HTML")
    expect(page.locator("#thumbs .th")).to_have_count(1)
    page.click("#thumbs .th .x")
    expect(page.locator("#thumbs .th")).to_have_count(0)
    expect(page.locator("#link")).to_be_visible()
    expect(page.locator("#go")).to_be_disabled()
    page.context.close()


def test_drop_files_onto_the_zone(browser, srv):
    page = open_page(browser, srv)
    png = list(png_bytes(60, 120))
    page.evaluate("""(png) => {
        const dt = new DataTransfer();
        dt.items.add(new File([new Uint8Array(png)], 'a.png', {type: 'image/png'}));
        dt.items.add(new File(['not a picture'], 'b.png', {type: 'image/png'}));
        document.getElementById('zone').dispatchEvent(new DragEvent('drop', {dataTransfer: dt, bubbles: true, cancelable: true}));
    }""", png)
    expect(page.locator("#thumbs .th")).to_have_count(1)
    expect(page.locator("#zone-note")).to_contain_text("«b.png» не PNG, не JPEG и не HTML")
    expect(page.locator("#go")).to_be_enabled()
    page.context.close()


def test_thorough_triples_estimate_and_shows_passes(browser, srv, pngs, monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_HOLD", "2:2")
    monkeypatch.setenv("FAKE_ARGS", str(tmp_path / "args.json"))
    page = open_page(browser, srv)
    page.set_input_files("#file", pngs)
    expect(page.locator("#est")).to_have_text("около 1 минуты")
    page.click("#thorough")
    expect(page.locator("#thorough")).to_have_attribute("aria-checked", "true")
    expect(page.locator("#est")).to_have_text("около 3 минут")
    page.click("#go")
    expect(page.locator("#v-run")).to_be_visible()
    expect(page.locator("#r-big")).to_have_text("Экран 2 из 3")
    expect(page.locator("#r-pass-t")).to_have_text("проход 2 из 3")
    expect(page.locator("#shot")).to_have_attribute("alt", "Экран 2")
    assert "--thorough" in (tmp_path / "args.json").read_text()
    page.click("#stop")
    expect(page.locator("#v-done")).to_be_visible(timeout=15000)
    expect(page.locator("#d-eyebrow")).to_contain_text("остановлена")
    assert srv.job.proc.poll() is not None
    page.context.close()


def test_finished_counters_match_audit_json(browser, srv, pngs):
    page = open_page(browser, srv)
    page.set_input_files("#file", pngs[:2])
    page.click("#go")
    expect(page.locator("#v-done")).to_be_visible(timeout=15000)
    want = summarize(srv.report_dir)
    run = load_audit(srv.report_dir)
    assert want["total"] == sum(len(s.findings) for s in run.screens) == 8
    for k in ("total", "critical", "debt", "minor"):
        expect(page.locator(f"#c-{k}")).to_have_text(str(want[k]))
    with page.context.expect_page() as info:
        page.click("#open")
    report = info.value
    report.wait_for_load_state()
    assert report.url == srv.url + "report"
    expect(report.locator("h1")).to_be_visible()
    report.close()
    page.click("#v-done [data-again]")
    expect(page.locator("#v-setup")).to_be_visible()
    page.context.close()


def test_failure_shows_plain_message(browser, srv, pngs, monkeypatch):
    monkeypatch.setenv("FAKE_EXIT", "1")
    page = open_page(browser, srv)
    page.set_input_files("#file", pngs[:1])
    page.click("#go")
    expect(page.locator("#v-err")).to_be_visible(timeout=15000)
    text = page.locator("#e-msg").inner_text()
    assert text.startswith("Проверка не удалась") and "/" not in text.replace("rb audit", "")
    page.context.close()


@pytest.mark.parametrize("w,h", SIZES)
def test_layout_has_no_horizontal_scroll_with_twelve_files(browser, srv, pngs, w, h):
    page = open_page(browser, srv, w, h)
    page.set_input_files("#file", pngs * 4)
    expect(page.locator("#thumbs .th")).to_have_count(12)
    assert page.evaluate("() => document.documentElement.scrollWidth") <= w
    box = page.locator("#go").bounding_box()
    assert box["y"] >= 0 and box["y"] + box["height"] <= h
    assert box["x"] >= 0 and box["x"] + box["width"] <= w
    page.click("#go")
    expect(page.locator("#v-done")).to_be_visible(timeout=20000)
    assert page.evaluate("() => document.documentElement.scrollWidth") <= w
    box = page.locator("#open").bounding_box()
    assert box["y"] + box["height"] <= h
    page.context.close()


def test_prototype_fields_are_validated(browser, srv):
    page = open_page(browser, srv)
    go, why = page.locator("#go"), page.locator("#why")
    for bad, text in (("file:///etc/passwd", "https://"), ("javascript:alert(1)", "https://"),
                      ("ftp://example.com", "https://"), ("https://user:pw@example.com/", "логин"),
                      ("https://example.com/a b", "неверно"), ("просто текст", "неверно"), ("example.com", "https://")):
        page.fill("#link", bad)
        expect(why).to_contain_text(text)
        expect(why).to_have_class("why err")
        expect(page.locator("#zone")).to_have_class("zone bad")
        expect(go).to_be_disabled()
    page.fill("#link", URL)
    expect(page.locator("#zone")).to_have_class("zone")
    expect(why).to_have_text("Напишите цель")
    page.fill("#goal", "Записаться к врачу")
    expect(go).to_be_enabled()
    expect(page.locator("#est")).to_have_text("до 13 минут")  # 15*30 s + 15*20 s
    expect(page.locator("#est")).to_have_attribute("title", re.compile("Это оценка"))
    page.click("#thorough")
    expect(page.locator("#est")).to_have_text("до 23 минут")  # 15*30 s + 15*3*20 s
    page.context.close()


def test_two_phase_progress_stop_in_the_walk(browser, srv, monkeypatch):
    monkeypatch.setenv("FAKE_RUN_HOLD", "4")
    page = open_page(browser, srv)
    fill_proto(page)
    page.click("#go")
    expect(page.locator("#r-stage-t")).to_have_text("Шаг 1 из 2. Модель проходит прототип")
    expect(page.locator("#r-big")).to_have_text("Шаг пользователя4 из 15")
    expect(page.locator("#r-left")).to_contain_text("до ")
    expect(page.locator("#shot")).to_have_attribute("alt", "Шаг 4")
    page.click("#stop")
    expect(page.locator("#v-err")).to_be_visible(timeout=15000)
    expect(page.locator("#e-title")).to_have_text("Прохождение остановлено")
    expect(page.locator("#e-msg")).to_contain_text("4 шага")
    expect(page.locator("#e-walk")).to_be_visible()
    expect(page.locator("#e-open")).to_be_hidden()
    assert srv.job.proc.poll() is not None and srv.report_dir is None
    page.context.close()


def test_two_phase_progress_stop_in_the_audit(browser, srv, monkeypatch):
    monkeypatch.setenv("FAKE_HOLD", "2:1")
    page = open_page(browser, srv)
    fill_proto(page)
    page.click("#go")
    expect(page.locator("#r-stage-t")).to_have_text("Шаг 2 из 2. Проверка экранов", timeout=15000)
    expect(page.locator("#r-big")).to_have_text("Экран 2 из 4")
    page.click("#stop")
    expect(page.locator("#v-done")).to_be_visible(timeout=15000)
    expect(page.locator("#d-eyebrow")).to_contain_text("остановлена")
    expect(page.locator("#c-total")).to_have_text("4")
    expect(page.locator("#open")).to_be_visible()
    expect(page.locator("#walk")).to_have_count(0)
    page.context.close()


def test_prototype_result_has_one_report_and_exact_counters(browser, srv):
    page = open_page(browser, srv)
    fill_proto(page)
    page.click("#go")
    expect(page.locator("#v-done")).to_be_visible(timeout=20000)
    want = summarize(srv.report_dir)
    assert want["screens"] == 4 and want["total"] == 16
    for k in ("total", "critical", "debt", "minor"):
        expect(page.locator(f"#c-{k}")).to_have_text(str(want[k]))
    expect(page.locator("#d-meta")).to_contain_text("4 шага пользователя")
    expect(page.locator("#open")).to_have_text("Открыть отчет")
    expect(page.locator("#walk")).to_have_count(0)  # the walk stays in runs/, not on screen
    for button, route in (("#open", "report"),):
        with page.context.expect_page() as info:
            page.click(button)
        tab = info.value
        tab.wait_for_load_state()
        assert tab.url == srv.url + route
        expect(tab.locator("body")).not_to_be_empty()
        tab.close()
    page.context.close()


def test_walk_without_screens_shows_a_plain_message(browser, srv, monkeypatch):
    monkeypatch.setenv("FAKE_RUN_STEPS", "0")
    page = open_page(browser, srv)
    fill_proto(page)
    page.click("#go")
    expect(page.locator("#v-err")).to_be_visible(timeout=15000)
    expect(page.locator("#e-msg")).to_contain_text("ни до одного экрана")
    assert not [d for d in srv.runs_dir.iterdir() if "_audit_" in d.name]
    page.context.close()


@pytest.mark.parametrize("w,h", SIZES)
def test_long_link_and_goal_have_no_horizontal_scroll(browser, srv, w, h):
    page = open_page(browser, srv, w, h)
    fill_proto(page, goal="Записаться к стоматологу на ближайшую неделю рядом с работой" * 3)
    page.fill("#link", URL + "&x=" + "a" * 300)
    assert page.evaluate("() => document.documentElement.scrollWidth") <= w
    assert page.evaluate("() => document.documentElement.scrollHeight") <= h
    page.context.close()


def test_no_advanced_section_and_no_audiences(browser, srv, monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_ARGS", str(tmp_path / "args.json"))
    (srv.root / "audiences").mkdir()
    (srv.root / "audiences" / "premium.md").write_text(AUD, encoding="utf-8")
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    page = ctx.new_page()
    urls = []
    page.on("request", lambda req: urls.append(req.url))
    page.goto(srv.url)
    expect(page.locator("#cli-wait")).to_be_hidden()
    assert not [u for u in urls if "audience" in u or "runs" in u]
    html = page.content()
    for text in ("Дополнительно", "премиум", "Кто пользователь", "Закрыть программу", "прошлый прогон", "Кадры Figma"):
        assert text not in html, text
    assert page.locator("details, select, textarea, #more, #persona, #aud, #steps, #fnodes, #clim, #past").count() == 0
    fill_proto(page)
    page.click("#go")
    expect(page.locator("#v-done")).to_be_visible(timeout=20000)
    sent = json.loads((tmp_path / "args.json.run.json").read_text(encoding="utf-8"))
    assert sent["persona"].strip() == DEFAULT_PERSONA
    assert sent["argv"][sent["argv"].index("--max-steps") + 1] == "15"
    assert "--cli-model" not in sent["argv"]
    assert "--cli-model" not in json.loads((tmp_path / "args.json").read_text(encoding="utf-8"))["argv"]
    ctx.close()


def test_one_ready_cli_is_detected_automatically(browser, srv, pngs):
    page = open_page(browser, srv)
    expect(page.locator("#cli-one")).to_be_visible()
    expect(page.locator("#cli-one")).to_contain_text("Claude")
    expect(page.locator("#cli-one")).to_contain_text("определена автоматически")
    expect(page.locator("#cli-seg")).to_be_hidden()
    expect(page.locator("#cli-hints li")).to_have_text(["Codex: войдите командой codex login"])
    page.set_input_files("#file", pngs[:1])
    expect(page.locator("#go")).to_be_enabled()
    page.context.close()


def test_only_codex_ready_is_used(browser, srv, pngs, monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_ARGS", str(tmp_path / "args.json"))
    srv.status.update(claude=NEED["claude"], codex=OK)
    page = open_page(browser, srv)
    expect(page.locator("#cli-one-n")).to_have_text("Codex")
    expect(page.locator("#cli-hints li")).to_have_text(["Claude: войдите командой claude auth login"])
    page.set_input_files("#file", pngs[:1])
    page.click("#go")
    expect(page.locator("#v-done")).to_be_visible(timeout=15000)
    assert "codex" in (tmp_path / "args.json").read_text()
    page.context.close()


def test_both_ready_shows_the_choice(browser, srv, pngs, monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_ARGS", str(tmp_path / "args.json"))
    srv.status.update(claude=OK, codex=OK)
    page = open_page(browser, srv)
    expect(page.locator("#cli-one")).to_be_hidden()
    expect(page.locator("#cli-hints li")).to_have_count(0)
    radios = page.locator("#card").get_by_role("radio")
    expect(radios).to_have_text(["Claude", "Codex"])
    expect(page.locator(".cli[data-model=claude]")).to_have_attribute("aria-checked", "true")
    page.click(".cli[data-model=codex]")
    expect(page.locator(".cli[data-model=codex]")).to_have_attribute("aria-checked", "true")
    page.set_input_files("#file", pngs[:1])
    page.click("#go")
    expect(page.locator("#v-done")).to_be_visible(timeout=15000)
    assert "codex" in (tmp_path / "args.json").read_text()
    page.context.close()


def test_none_ready_blocks_start_and_redetects_on_focus(browser, srv, pngs):
    srv.status.update(NEED)
    page = open_page(browser, srv)
    expect(page.locator("#cli-one")).to_be_hidden()
    expect(page.locator("#cli-seg")).to_be_hidden()
    expect(page.locator("#cli-hints li")).to_have_text(
        ["Claude: войдите командой claude auth login", "Codex: войдите командой codex login"])
    page.set_input_files("#file", pngs[:1])
    expect(page.locator("#go")).to_be_disabled()
    expect(page.locator("#why")).to_have_text("Нет готовой CLI, подсказка выше")
    srv.status.update(codex=OK)  # the person logged in, then came back to the window
    page.evaluate("() => window.dispatchEvent(new Event('focus'))")
    expect(page.locator("#cli-one-n")).to_have_text("Codex")
    expect(page.locator("#go")).to_be_enabled()
    page.context.close()


def test_antigravity_appears_only_when_ready(browser, srv):
    srv.status["codex"] = OK
    srv.status["agy"] = OK
    page = open_page(browser, srv)
    expect(page.locator("#cli-seg").get_by_role("radio")).to_have_text(["Claude", "Codex", "Antigravity"])
    page.context.close()
    srv.status["agy"] = {"ok": False, "hint": ""}
    srv.statuses(refresh=True)  # the server caches the status between page loads
    page = open_page(browser, srv)
    expect(page.locator("#cli-seg").get_by_role("radio")).to_have_text(["Claude", "Codex"])
    expect(page.locator("#cli-hints li")).to_have_count(0)
    page.context.close()


def test_report_served_by_ui_can_save_answers(browser, srv):
    page = open_page(browser, srv)
    fill_proto(page)
    page.click("#go")
    expect(page.locator("#v-done")).to_be_visible(timeout=20000)
    with page.context.expect_page() as info:
        page.click("#open")
    tab = info.value
    tab.wait_for_load_state()
    tab.locator(".fb-disagree").first.click()
    tab.locator(".fb-comment").first.fill("не согласен")
    with tab.expect_download() as d:
        tab.click("#fb-save")
    data = json.loads(Path(d.value.path()).read_text(encoding="utf-8"))
    assert data["answers"][0]["verdict"] == "disagree" and data["answers"][0]["comment"] == "не согласен"
    page.context.close()


def test_html_file_becomes_a_prototype_chip_and_asks_for_a_goal(browser, srv, tmp_path):
    page = open_page(browser, srv)
    f = tmp_path / "proto.html"
    f.write_text("<html><body>hi</body></html>", encoding="utf-8")
    page.set_input_files("#file", str(f))
    expect(page.locator(".chip")).to_contain_text("proto.html")
    expect(page.locator("#goal")).to_be_visible()
    expect(page.locator("#kind")).to_have_text("HTML файл")
    expect(page.locator("#go")).to_be_disabled()
    page.fill("#goal", "Записаться к врачу")
    expect(page.locator("#go")).to_be_enabled()
    page.locator(".chip .x").click()
    expect(page.locator(".chip")).to_have_count(0)
    expect(page.locator("#link")).to_be_visible()
