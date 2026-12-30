import re
import struct
import zlib
from pathlib import Path

from rb.audit.report import render_audit, write_audit
from rb.audit.types import AuditRun, Box, Finding, Screen, ScreenAudit
from rb.heuristics.catalog import load_catalog

RULES = load_catalog()
R1 = next(r for r in RULES if r.related)
R2 = next(r for r in RULES if r.id != R1.id)


def _png(path: Path, w=400, h=200):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))


def _f(rid=None, score=3, klass="debt", problem="p", fix="f", box=None):
    return Finding(rid or R1.id, score, klass, problem, fix, box)


def _run(tmp_path, findings=(), status="ok", error=None, make_img=True):
    img = tmp_path / "s1.png"
    if make_img:
        _png(img)
    sa = ScreenAudit(Screen("s1", "Главная", img), list(findings), status, error)
    return AuditRun("claude", "opus", "1.2.3", "figma", "2026-12-17.1", "2026-12-17 10:00", [sa])


def test_header_has_model_version_date_source_catalog(tmp_path):
    h = render_audit(_run(tmp_path), tmp_path)
    for s in ("claude (opus)", "1.2.3", "2026-12-17 10:00", "figma", "2026-12-17.1"):
        assert s in h


def test_summary_counts_by_class(tmp_path):
    fs = [_f(klass="critical"), _f(klass="debt"), _f(R2.id, klass="debt")]
    h = render_audit(_run(tmp_path, fs), tmp_path)
    assert "Критичная: 1" in h and "UX-долг: 2" in h and "Незначительная: 0" in h


def test_findings_sorted_by_score_from_5_down(tmp_path):
    fs = [_f(klass="minor", score=1, problem="P1"), _f(klass="debt", score=3, problem="P3"),
          _f(klass="critical", score=5, problem="P5"), _f(klass="debt", score=4, problem="P4"),
          _f(klass="minor", score=2, problem="P2")]
    h = render_audit(_run(tmp_path, fs), tmp_path)
    pos = [h.index(f">{x}<") if f">{x}<" in h else h.index(x) for x in ("P5", "P4", "P3", "P2", "P1")]
    assert pos == sorted(pos)


def test_class_labels_and_colors(tmp_path):
    fs = [_f(klass=k) for k in ("critical", "debt", "minor")]
    h = render_audit(_run(tmp_path, fs), tmp_path)
    for label in ("Критичная", "UX-долг", "Незначительная"):
        assert label in h
    for k in ("critical", "debt", "minor"):
        assert f"k-{k}" in h


def test_box_overlay_uses_percentages_and_class_color(tmp_path):
    h = render_audit(_run(tmp_path, [_f(klass="critical", box=Box(40, 20, 100, 50))]), tmp_path)
    assert "left:10.00%" in h and "top:10.00%" in h and "width:25.00%" in h and "height:25.00%" in h
    assert 'class="box k-critical"' in h
    assert h.count("<script") == 2  # only the report's own feedback data and code


def test_box_css_and_pin(tmp_path):
    h = render_audit(_run(tmp_path, [_f(klass="debt", box=Box(40, 20, 100, 50)),
                                     _f(klass="minor", box=Box(1, 1, 5, 5))]), tmp_path)
    assert "--bc:#e11942" in h and "inset:-6px" in h and "border-radius:50%" in h
    assert 'class="box k-debt" style="left:10.00%;top:10.00%;width:25.00%;height:25.00%"><span>1</span>' in h
    assert 'class="box k-minor el et"' in h and "<span>2</span>" in h


def test_screenshot_is_capped_and_findings_sit_beside_it(tmp_path):
    h = render_audit(_run(tmp_path, [_f(box=Box(1, 1, 2, 2))]), tmp_path)
    assert "max-width:360px" in h and 'style="max-width:360px;aspect-ratio:400 / 200"' in h
    assert "flex-wrap:wrap" in h and 'class="row"' in h and 'class="finds"' in h
    assert "width=device-width,initial-scale=1" in h and "user-scalable" not in h


def test_small_screenshot_not_wider_than_natural_width(tmp_path):
    img = tmp_path / "s1.png"
    run = _run(tmp_path)
    _png(img, 200, 100)
    assert 'style="max-width:200px;aspect-ratio:200 / 100"' in render_audit(run, tmp_path)


def test_finding_without_box_has_no_overlay(tmp_path):
    h = render_audit(_run(tmp_path, [_f()]), tmp_path)
    assert 'class="box' not in h


def test_unreadable_image_skips_overlay(tmp_path):
    h = render_audit(_run(tmp_path, [_f(box=Box(1, 1, 2, 2))], make_img=False), tmp_path)
    assert 'class="box' not in h and "p" in h


def test_zero_findings_screen_says_none_found(tmp_path):
    assert "Находок нет" in render_audit(_run(tmp_path), tmp_path)


def test_error_screen_shows_error_text(tmp_path):
    h = render_audit(_run(tmp_path, status="error", error="сбой <b>x</b>"), tmp_path)
    assert "card err" in h and "сбой &lt;b&gt;x&lt;/b&gt;" in h and "Находок нет" not in h


def test_all_model_text_escaped(tmp_path):
    h = render_audit(_run(tmp_path, [_f(problem="<script>a</script>", fix="<script>b</script>")]), tmp_path)
    h2 = render_audit(_run(tmp_path, status="error", error="<script>c</script>"), tmp_path)
    # the report has two own script tags (feedback data and code); none may come from model text
    assert h.count("<script") == 2 and h2.count("<script") == 2
    assert "<script>a" not in h and "<script>b" not in h and "<script>c" not in h2
    assert "&lt;script&gt;a" in h


def test_cyrillic_kept(tmp_path):
    h = render_audit(_run(tmp_path, [_f(problem="Кнопка мелкая")]), tmp_path)
    assert "Кнопка мелкая" in h and "&#" not in h


def test_rule_codes_are_not_shown_to_the_designer(tmp_path):
    h = render_audit(_run(tmp_path, [_f()]), tmp_path)
    assert "Связано:" not in h and "<code>" not in h.split("<body>")[1] and 'class="rcount"' not in h
    assert 'data-rule="' in h  # kept for the feedback table



def test_scale_is_labelled_5_worst(tmp_path):
    assert "Оценка от 1 до 5, где 5 самое тяжёлое" in render_audit(_run(tmp_path), tmp_path)


def test_unknown_rule_id_does_not_crash(tmp_path):
    h = render_audit(_run(tmp_path, [_f("old.rule")]), tmp_path)
    assert "old.rule" in h


def test_image_src_relative_and_write_audit(tmp_path):
    run = _run(tmp_path, [_f(box=Box(1, 1, 2, 2))])
    p = write_audit(run, tmp_path)
    assert p == tmp_path / "audit.html" and (tmp_path / "audit.json").exists()
    html = p.read_text(encoding="utf-8")
    assert 'src="data:image/png;base64,' in html and 'src="s1.png"' not in html
    assert "/Users/" not in html and str(tmp_path) not in html


def test_html_is_self_contained_when_copied_alone(tmp_path):
    h = render_audit(_run(tmp_path, [_f(box=Box(1, 1, 2, 2))]), tmp_path)
    assert "data:image/png;base64," in h and "aspect-ratio" in h


def test_unreadable_image_falls_back_to_relative_src(tmp_path):
    h = render_audit(_run(tmp_path, make_img=False), tmp_path)
    assert 'src="s1.png"' in h and "data:image" not in h


def test_jpeg_gets_jpeg_mime(tmp_path):
    img = tmp_path / "s1.jpg"
    _png(img)
    run = _run(tmp_path)
    run.screens[0].screen.image = img
    assert "data:image/jpeg;base64," in render_audit(run, tmp_path)


def _seven(tmp_path):
    fs = [_f(score=5 - i % 3, box=Box(1 + i, 1, 5, 5), problem=f"prob{i}") for i in range(7)]
    return render_audit(_run(tmp_path, fs), tmp_path)


def test_seven_findings_split_into_three_cards(tmp_path):
    h = _seven(tmp_path)
    cards = h.split('<div class="card">')[1:]
    assert len(cards) == 3
    assert [c.count('class="finding"') for c in cards] == [3, 3, 1]
    assert [c.count('class="box ') for c in cards] == [3, 3, 1]
    assert "часть 2 из 3" in cards[1] and "часть 3 из 3" in cards[2] and "часть" not in cards[0]
    nums = [int(n) for n in re.findall(r'class="finding"[^>]*><div class="head"><span class="num">(\d+)<', h)]
    assert nums == list(range(1, 8))
    assert "Экран 1 из 1" in cards[0] and "ЭКРАН / ШАГ" not in h


def test_three_findings_single_card_without_part(tmp_path):
    h = render_audit(_run(tmp_path, [_f(), _f(), _f()]), tmp_path)
    assert "часть" not in h


def test_method_line_only_for_checklist_or_repeat():
    from rb.audit.report import render_audit
    from rb.audit.types import AuditRun
    plain = AuditRun("claude", None, "1", "s", "v", "t", stop_reason="done")
    assert "Метод:" not in render_audit(plain)
    run = AuditRun("claude", None, "1", "s", "v", "t", stop_reason="done", prompt_version="checklist-1", repeat=3)
    html = render_audit(run)
    assert "чек-лист" in html and "3 независимых" in html


def test_minor_findings_are_collapsed_and_major_ones_are_not(tmp_path):
    fs = [_f(klass="critical", score=5, problem="PBIG"), _f(klass="minor", score=1, problem="PSMALL")]
    h = render_audit(_run(tmp_path, fs), tmp_path)
    assert 'Незначительные (1)</summary>' in h
    body = h[h.index('class="finds"'):]
    assert body.index("PBIG") < body.index('class="minorbox"') < body.index("PSMALL")


def test_checklist6_tells_the_model_not_to_report_cosmetics():
    from rb.audit.loop import DEFAULT_PROMPT, PROMPTS
    prompt = PROMPTS["checklist-6"][0]("экран", (390, 844))
    assert DEFAULT_PROMPT == "checklist-6"
    assert "Такое не записывай" in prompt and "ставь ok" in prompt


def test_screens_with_heavier_findings_come_first_and_ids_stay_stable(tmp_path):
    run = _run(tmp_path, [_f(score=2, klass="minor", problem="PA")])
    img = tmp_path / "s1.png"
    run.screens += [ScreenAudit(Screen("s2", "Корзина", img), [_f(score=5, klass="critical", problem="PB")], "ok", None),
                    ScreenAudit(Screen("s3", "Оплата", img), [_f(score=3, klass="debt", problem="PC")], "ok", None)]
    h = render_audit(run, tmp_path)
    body = h[h.index('class="finds"'):]
    assert body.index("PB") < body.index("PC") < body.index("PA")
    assert h.index("Экран 1 из 3") < h.index("Экран 2 из 3") < h.index("Экран 3 из 3")
    assert body.index('data-fid="s2-1"') < body.index('data-fid="s3-1"') < body.index('data-fid="s1-1"')
