import json
import struct
import zlib
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from rb.audit.report import write_audit
from rb.audit.types import AuditRun, Finding, Screen, ScreenAudit
from rb.heuristics.catalog import load_catalog

RULES = load_catalog()
R1, R2 = RULES[0], RULES[1]


def _png(path: Path, w=400, h=200):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))


def make_report(tmp_path, problems=("one", "two", "three"), started="2026-12-29 10:00", source="figma"):
    img = tmp_path / "s1.png"
    _png(img)
    fs = [Finding(R1.id if i % 2 == 0 else R2.id, 3, "debt", p, "fix") for i, p in enumerate(problems)]
    sa = ScreenAudit(Screen("s1", "Главная", img), fs, "ok")
    run = AuditRun("claude", "opus", "1.0", source, "2026-12-17.1", started, [sa])
    out = tmp_path / f"out-{abs(hash((started, source)))}"
    out.mkdir()
    return write_audit(run, out)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def open_report(browser, path):
    ctx = browser.new_context(accept_downloads=True)
    page = ctx.new_page()
    page.goto(path.as_uri())
    return page


def test_each_finding_has_id_and_two_buttons(browser, tmp_path):
    page = open_report(browser, make_report(tmp_path))
    fs = page.locator(".finding")
    assert fs.count() == 3
    assert [fs.nth(i).get_attribute("data-fid") for i in range(3)] == ["s1-1", "s1-2", "s1-3"]
    expect(page.locator(".fb-agree")).to_have_count(3)
    expect(page.locator(".fb-disagree")).to_have_count(3)
    page.context.close()


def test_disagree_shows_comment_and_counter_updates(browser, tmp_path):
    page = open_report(browser, make_report(tmp_path))
    expect(page.locator("#fb-count")).to_have_text("Отмечено 0 из 3")
    expect(page.locator(".fb-comment").first).to_be_hidden()
    page.locator(".fb-disagree").first.click()
    expect(page.locator(".fb-comment").first).to_be_visible()
    expect(page.locator("#fb-count")).to_have_text("Отмечено 1 из 3")
    page.locator(".fb-agree").nth(1).click()
    expect(page.locator(".fb-comment").nth(1)).to_be_hidden()
    expect(page.locator("#fb-count")).to_have_text("Отмечено 2 из 3")
    page.context.close()


def test_answers_survive_reload(browser, tmp_path):
    page = open_report(browser, make_report(tmp_path))
    page.locator(".fb-disagree").first.click()
    page.locator(".fb-comment").first.fill("не вижу проблемы")
    page.locator("#fb-name").fill("Аня")
    page.reload()
    expect(page.locator(".fb-comment").first).to_be_visible()
    expect(page.locator(".fb-comment").first).to_have_value("не вижу проблемы")
    expect(page.locator("#fb-name")).to_have_value("Аня")
    expect(page.locator("#fb-count")).to_have_text("Отмечено 1 из 3")
    page.context.close()


def save(page):
    with page.expect_download() as d:
        page.click("#fb-save")
    return d.value


def test_export_json_shape(browser, tmp_path):
    page = open_report(browser, make_report(tmp_path))
    page.locator("#fb-name").fill("Аня")
    page.locator(".fb-disagree").first.click()
    page.locator(".fb-comment").first.fill("спорно")
    page.locator(".fb-agree").nth(1).click()
    dl = save(page)
    assert dl.suggested_filename.startswith("ответы_Аня_") and dl.suggested_filename.endswith(".json")
    data = json.loads(Path(dl.path()).read_text(encoding="utf-8"))
    assert set(data) == {"report", "reviewer", "saved", "answers"}
    assert data["report"] == {"started": "2026-12-29 10:00", "model": "claude (opus)", "source": "figma"}
    assert data["reviewer"] == "Аня"
    a = data["answers"]
    assert [x["id"] for x in a] == ["s1-1", "s1-2", "s1-3"]
    assert set(a[0]) == {"id", "screen", "rule_id", "problem", "verdict", "comment"}
    assert [x["verdict"] for x in a] == ["disagree", "agree", "none"]
    assert a[0]["comment"] == "спорно" and a[1]["comment"] == "" and a[2]["comment"] == ""
    assert a[0]["rule_id"] == R1.id and a[0]["problem"] == "one"
    page.context.close()


def test_agree_after_disagree_exports_empty_comment(browser, tmp_path):
    page = open_report(browser, make_report(tmp_path))
    page.locator(".fb-disagree").first.click()
    page.locator(".fb-comment").first.fill("текст")
    page.locator(".fb-agree").first.click()
    data = json.loads(Path(save(page).path()).read_text(encoding="utf-8"))
    assert data["answers"][0]["verdict"] == "agree" and data["answers"][0]["comment"] == ""
    page.context.close()


def test_special_characters_do_not_break_export(browser, tmp_path):
    page = open_report(browser, make_report(tmp_path, problems=('a<b & "c" </script>',)))
    page.locator(".fb-disagree").first.click()
    page.locator(".fb-comment").first.fill('x<y "q" \\ \n')
    data = json.loads(Path(save(page).path()).read_text(encoding="utf-8"))
    assert data["answers"][0]["problem"] == 'a<b & "c" </script>'
    assert data["answers"][0]["comment"] == 'x<y "q" \\ \n'
    page.context.close()


def test_two_reports_do_not_share_storage(browser, tmp_path):
    a = make_report(tmp_path, started="2026-12-29 10:00")
    b = make_report(tmp_path, started="2026-12-29 11:00")
    page = open_report(browser, a)
    page.locator(".fb-disagree").first.click()
    page.goto(b.as_uri())
    expect(page.locator("#fb-count")).to_have_text("Отмечено 0 из 3")
    page.context.close()


def test_keyboard_marks_the_current_finding(browser, tmp_path):
    page = open_report(browser, make_report(tmp_path))
    page.keyboard.press("j")
    expect(page.locator(".finding.cur")).to_have_attribute("data-fid", "s1-1")
    page.keyboard.press("a")
    page.keyboard.press("j")
    page.keyboard.press("d")
    page.keyboard.press("k")
    expect(page.locator(".finding.cur")).to_have_attribute("data-fid", "s1-1")
    expect(page.locator(".fb-agree").first).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".fb-disagree").nth(1)).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#fb-count")).to_have_text("Отмечено 2 из 3")
    page.context.close()


def test_typing_in_the_name_field_does_not_trigger_shortcuts(browser, tmp_path):
    page = open_report(browser, make_report(tmp_path))
    page.locator("#fb-name").fill("jad")
    expect(page.locator(".finding.cur")).to_have_count(0)
    expect(page.locator("#fb-count")).to_have_text("Отмечено 0 из 3")
    page.context.close()
