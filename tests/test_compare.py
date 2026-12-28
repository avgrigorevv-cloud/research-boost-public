import dataclasses
from pathlib import Path

import pytest

import rb.cli as cli
from rb.compare import render_comparison
from rb.report import save_run
from tests.test_report import make_run, make_step


def run_of(model, n, **kw):
    r = make_run([make_step(i) for i in range(1, n + 1)], **kw)
    return dataclasses.replace(r, model=model)


def test_comparison_has_column_per_model():
    html = render_comparison([run_of("model-a", 2), run_of("model-b", 2)])
    assert html.count('<th class="col">') == 2
    assert "model-a" in html and "model-b" in html
    assert "Найти тариф" in html and "Новичок" in html and "http://localhost/proto" in html
    assert "<script" not in html


def test_comparison_aligns_steps_by_index():
    html = render_comparison([run_of("a", 3), run_of("b", 5)])
    assert html.count("<tr class=\"row\">") == 5
    assert html.count("нет шага") == 2


def test_comparison_rejects_different_targets():
    a, b = run_of("a", 1), dataclasses.replace(run_of("b", 1), target="http://other")
    with pytest.raises(ValueError) as e:
        render_comparison([a, b])
    assert "http://localhost/proto" in str(e.value) and "http://other" in str(e.value)


def test_comparison_warns_on_different_persona():
    html = render_comparison([run_of("a", 1), run_of("b", 1, persona="Эксперт")])
    assert "Персона или цель различаются, сравнение может быть неточным" in html
    assert "Персона или цель различаются" not in render_comparison([run_of("a", 1), run_of("b", 1)])


def test_comparison_single_run_raises():
    with pytest.raises(ValueError):
        render_comparison([run_of("a", 1)])


def test_comparison_escapes_hostile_text():
    r = make_run([make_step(1, comment="<script>x</script>")], persona="<b>p</b>")
    html = render_comparison([r, run_of("<i>m</i>", 1)])
    assert "<script>x</script>" not in html and "<i>m</i>" not in html
    assert "&lt;script&gt;x&lt;/script&gt;" in html


def test_comparison_image_src_relative_to_base_dir(tmp_path):
    shot = tmp_path / "r1" / "step_01.png"
    r = make_run([make_step(1, shot=shot)])
    html = render_comparison([r, run_of("b", 1)], base_dir=tmp_path)
    assert 'src="r1/step_01.png"' in html


def _save(tmp_path, name, run):
    d = tmp_path / name
    d.mkdir()
    save_run(run, d)
    return str(d)


def test_cli_compare_end_to_end(tmp_path, capsys):
    d1 = _save(tmp_path, "r1", run_of("a", 2))
    d2 = _save(tmp_path, "r2", run_of("b", 3))
    out = tmp_path / "out" / "cmp.html"
    out.parent.mkdir()
    assert cli.main(["compare", d1, d2, "--out", str(out)]) == 0
    assert out.exists() and "b" in out.read_text(encoding="utf-8")
    assert str(out.resolve()) in capsys.readouterr().out


def test_cli_compare_different_targets_returns_2(tmp_path, capsys):
    d1 = _save(tmp_path, "r1", run_of("a", 1))
    d2 = _save(tmp_path, "r2", dataclasses.replace(run_of("b", 1), target="http://other"))
    assert cli.main(["compare", d1, d2, "--out", str(tmp_path / "c.html")]) == 2
    assert "http://other" in capsys.readouterr().err


def test_cli_compare_missing_dir_returns_2(tmp_path, capsys):
    d1 = _save(tmp_path, "r1", run_of("a", 1))
    assert cli.main(["compare", d1, str(tmp_path / "nope"), "--out", str(tmp_path / "c.html")]) == 2
    assert capsys.readouterr().err


def test_comparison_headers_show_cli_model():
    a = dataclasses.replace(run_of("codex", 1), cli_model="gpt-5.6-terra")
    b = run_of("codex", 1)
    html = render_comparison([a, b])
    assert "codex (gpt-5.6-terra)" in html and "codex (по умолчанию)" in html


def _t(target, model="a"):
    return dataclasses.replace(run_of(model, 1), target=target)


@pytest.mark.parametrize("x,y", [
    ("proto.html", "./proto.html"),
    ("/Users/alice/proto.html", "/Users/bob/proto.html"),
    ("https://h.io/p/#top", "https://h.io/p"),
    ("https://h.io/p?x=1#a", "https://h.io/p?x=1/"),
    ("https://www.figma.com/proto/KEY/name?node-id=1-2&scaling=x", "https://www.figma.com/proto/KEY/other?node-id=1-2"),
])
def test_equivalent_targets_compare(x, y):
    render_comparison([_t(x), _t(y, "b")])


@pytest.mark.parametrize("x,y", [
    ("/a/proto.html", "/a/other.html"),
    ("https://h.io/p", "https://h.io/q"),
    ("https://www.figma.com/proto/KEY/n?node-id=1-2", "https://www.figma.com/proto/KEY/n?node-id=3-4"),
])
def test_different_targets_raise_naming_both(x, y):
    with pytest.raises(ValueError) as e:
        render_comparison([_t(x), _t(y, "b")])
    assert x in str(e.value) and y in str(e.value)


def test_comparison_embeds_images_and_falls_back(tmp_path):
    (tmp_path / "a.png").write_bytes(b"\x89PNG fake")
    r = make_run([make_step(1, shot=tmp_path / "a.png")])
    r2 = make_run([make_step(1, shot=tmp_path / "gone.png")])
    h = render_comparison([r, r2], base_dir=tmp_path)
    assert "data:image/png;base64," in h and 'src="gone.png"' in h
    assert str(tmp_path) not in h
