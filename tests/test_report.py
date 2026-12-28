from pathlib import Path

from rb.report import load_run, render_report, save_run, write_report
from rb.types import Action, Run, StepRecord


def make_step(i, action=None, comment="ok", note="note", status="ok", error=None, shot=None):
    return StepRecord(
        index=i,
        action=action or Action(type="click", target="c3"),
        comment=comment,
        note_type=note,
        screenshot=shot if shot is not None else Path(f"step_{i:02d}.png"),
        candidate_count=7,
        status=status,
        error=error,
    )


def make_run(steps=None, stop_reason="stop", persona="Новичок"):
    return Run(
        model="sonnet-x", cli_version="1.2.3", mode="html", persona=persona,
        goal="Найти тариф", target="http://localhost/proto", started="2026-12-17 10:00",
        steps=steps if steps is not None else [make_step(1)], stop_reason=stop_reason,
    )


def test_report_has_header_fields():
    html = render_report(make_run())
    for s in ("sonnet-x", "1.2.3", "html", "Новичок", "2026-12-17 10:00", "UX-прогон прототипа", "http://localhost/proto"):
        assert s in html
    assert '<meta charset="utf-8">' in html
    assert "<script" not in html


def test_report_summary_counts():
    steps = [make_step(1), make_step(2), make_step(3, status="no_reaction"),
             make_step(4, status="error", error="boom")]
    html = render_report(make_run(steps))
    assert "Шагов: 4 · Успешных: 2 · Без реакции: 1 · С ошибкой: 1" in html


def test_report_note_labels():
    steps = [make_step(1, note="good"), make_step(2, note="warning"), make_step(3, note="note")]
    html = render_report(make_run(steps))
    for label in ("Хорошо", "Замечание", "Заметка"):
        assert label in html


def test_report_escapes_html():
    steps = [make_step(1, comment="<script>x</script>")]
    html = render_report(make_run(steps, persona="<script>x</script>"))
    assert "<script>x</script>" not in html
    assert "&lt;script&gt;x&lt;/script&gt;" in html


def test_report_keeps_cyrillic():
    html = render_report(make_run([make_step(1, comment="Кнопка не видна")]))
    assert "Кнопка не видна" in html
    assert "&#" not in html


def test_run_roundtrip(tmp_path):
    steps = [make_step(1, shot=tmp_path / "step_01.png", comment="Привет"),
             make_step(2, action=Action(type="click_text", text="Далее"), shot=tmp_path / "step_02.png")]
    run = make_run(steps)
    save_run(run, tmp_path)
    assert "Привет" in (tmp_path / "run.json").read_text(encoding="utf-8")
    assert load_run(tmp_path) == run


def test_save_run_outside_path_absolute(tmp_path):
    out = tmp_path / "o"
    out.mkdir()
    run = make_run([make_step(1, shot=tmp_path / "x.png")])
    save_run(run, out)
    assert load_run(out) == run


def test_error_step_shows_error_not_stop():
    steps = [make_step(1, action=Action(type="stop"), status="error", error="Таймаут <b>")]
    html = render_report(make_run(steps))
    assert "Таймаут &lt;b&gt;" in html
    assert "stop" not in html.replace("stop_reason", "")


def test_no_reaction_marker():
    html = render_report(make_run([make_step(1, status="no_reaction")]))
    assert "без реакции" in html


def test_relative_img_src(tmp_path):
    run = make_run([make_step(1, shot=tmp_path / "step_01.png")])
    path = write_report(run, tmp_path)
    assert path == tmp_path / "report.html"
    html = path.read_text(encoding="utf-8")
    assert 'src="step_01.png"' in html
    assert str(tmp_path) not in html


def test_stop_reasons():
    cases = {"stop": "Пользователь закончил сценарий", "max_steps": "Достигнут предел шагов",
             "errors": "Прогон остановлен после трёх ошибок подряд"}
    for reason, text in cases.items():
        assert text in render_report(make_run(stop_reason=reason))


def test_relative_out_dir_src(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    out = Path("runs/x")
    out.mkdir(parents=True)
    run = make_run([make_step(1, shot=out / "step_01.png")])
    save_run(run, out)
    assert '"screenshot": "step_01.png"' in (out / "run.json").read_text(encoding="utf-8")
    html = write_report(load_run(out), out).read_text(encoding="utf-8")
    assert 'src="step_01.png"' in html


def test_subfolder_src(tmp_path):
    (tmp_path / "shots").mkdir()
    run = make_run([make_step(1, shot=tmp_path / "shots" / "step_01.png")])
    html = write_report(run, tmp_path).read_text(encoding="utf-8")
    assert 'src="shots/step_01.png"' in html


def test_action_target_and_src_escaped():
    evil = '"><script>x</script>'
    steps = [make_step(1, action=Action(type="click", target=evil), shot=Path(evil + ".png")),
             make_step(2, action=Action(type="click_text", text=evil))]
    html = render_report(make_run(steps))
    assert "<script>" not in html
    assert "&quot;&gt;&lt;script&gt;" in html


def test_report_eye_error_stop_text():
    assert "страница недоступна для наблюдения" in render_report(make_run(stop_reason="eye_error"))


def test_model_label_and_header(tmp_path):
    import dataclasses
    from rb.report import model_label
    r = dataclasses.replace(make_run(), model="codex", cli_model="gpt-5.6-terra")
    assert model_label(r) == "codex (gpt-5.6-terra)"
    assert "codex (gpt-5.6-terra)" in render_report(r)
    d = dataclasses.replace(r, cli_model=None)
    assert model_label(d) == "codex (по умолчанию)"
    assert "codex (по умолчанию)" in render_report(d)


def test_cli_model_round_trip_and_old_run_json(tmp_path):
    import dataclasses, json
    r = dataclasses.replace(make_run(), cli_model="m1")
    save_run(r, tmp_path)
    assert load_run(tmp_path).cli_model == "m1"
    data = json.loads((tmp_path / "run.json").read_text(encoding="utf-8"))
    del data["cli_model"]
    (tmp_path / "run.json").write_text(json.dumps(data), encoding="utf-8")
    assert load_run(tmp_path).cli_model is None


def test_candidate_count_is_escaped():
    s = make_step(1)
    s.candidate_count = "<b>x</b>"
    html = render_report(make_run([s]))
    assert "<b>x</b>" not in html and "&lt;b&gt;x&lt;/b&gt;" in html


def test_steps_shown_from_one(tmp_path):
    h = render_report(make_run([make_step(0)]))
    assert "Шаг 1" in h and "Шаг 0" not in h


def test_images_embedded_and_fallback(tmp_path):
    (tmp_path / "step_01.png").write_bytes(b"\x89PNG fake")
    run = make_run([make_step(1, shot=tmp_path / "step_01.png"), make_step(2, shot=tmp_path / "gone.png")])
    h = render_report(run, base_dir=tmp_path)
    assert "data:image/png;base64," in h and 'src="gone.png"' in h
    assert str(tmp_path) not in h
