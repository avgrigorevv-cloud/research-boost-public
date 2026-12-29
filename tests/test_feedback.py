import csv
import json
from pathlib import Path

import pytest

import rb.cli as cli
from rb.feedback import build_tables, load_answers, write_csv

REPORT = {"started": "2026-12-29 10:00", "model": "claude (opus)", "source": "figma"}


def export(name, verdicts, comments=None, report=REPORT):
    comments = comments or {}
    ans = [{"id": f"s1-{i}", "screen": "Главная", "rule_id": "N4" if i % 2 else "N7",
            "problem": f"проблема {i}", "verdict": v, "comment": comments.get(i, "")}
           for i, v in enumerate(verdicts, 1)]
    return {"report": report, "reviewer": name, "saved": "2026-12-29T12:00:00Z", "answers": ans}


def put(folder, fname, data):
    (folder / fname).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def folder(tmp_path):
    f = tmp_path / "in"
    f.mkdir()
    put(f, "a.json", export("Аня", ["disagree", "agree", "none"], {1: "спорно"}))
    put(f, "b.json", export("Борис", ["disagree", "disagree", "agree"], {1: "нет", 2: "не так"}))
    put(f, "c.json", export("", ["agree", "agree", "none"]))
    return f


def rows_of(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.reader(fh))


def test_merge_counts_agree_disagree_and_none(folder):
    exports, msgs = load_answers(folder)
    assert len(exports) == 3 and msgs == []
    (rows,) = build_tables(exports).values()
    assert rows[0][:7] == ["Номер", "Экран", "Правило", "Проблема", "Согласны", "Не согласны", "Не отмечено"]
    first = rows[1]
    assert first[0] == "s1-1" and first[4:7] == ["1", "2", "0"]
    assert first[7] == "Аня: спорно; Борис: нет"
    assert rows[2][4:7] == ["2", "1", "0"] and rows[2][7] == "Борис: не так"
    assert rows[3][4:7] == ["1", "0", "2"]


def test_unnamed_reviewer_gets_a_placeholder(tmp_path):
    f = tmp_path / "in"
    f.mkdir()
    put(f, "a.json", export("", ["disagree"], {1: "x"}))
    (rows,) = build_tables(load_answers(f)[0]).values()
    assert rows[1][7] == "без имени: x"


def test_rule_summary_percent_of_disagree(folder):
    (rows,) = build_tables(load_answers(folder)[0]).values()
    i = rows.index(["Правило", "Находок", "Не согласны, %"])
    summary = {r[0]: r[1:] for r in rows[i + 1:]}
    # N4: findings s1-1 and s1-3; marks: agree 1+0+1... (a: disagree, agree-none | b: disagree, agree | c: agree, none)
    assert summary["N4"] == ["2", "50"]   # 2 disagree of 4 marked answers
    assert summary["N7"] == ["1", "33"]   # 1 disagree of 3 marked answers


def test_empty_folder_exits_1_with_message(tmp_path, capsys):
    (tmp_path / "in").mkdir()
    assert cli.main(["feedback", str(tmp_path / "in"), "--out", str(tmp_path / "o.csv")]) == 1
    assert "Нет файлов ответов" in capsys.readouterr().err


def test_non_feedback_json_is_skipped_with_message(folder):
    put(folder, "x.json", {"hello": 1})
    (folder / "bad.json").write_text("{nope", encoding="utf-8")
    exports, msgs = load_answers(folder)
    assert len(exports) == 3
    assert any("x.json" in m for m in msgs) and any("bad.json" in m for m in msgs)


def test_two_reports_make_two_files(folder, tmp_path):
    put(folder, "d.json", export("Вера", ["agree"], report={**REPORT, "started": "2026-12-30 09:00"}))
    tables = build_tables(load_answers(folder)[0])
    assert len(tables) == 2
    paths = write_csv(tables, tmp_path / "feedback.csv")
    assert [p.name for p in paths] == ["feedback_1.csv", "feedback_2.csv"] and all(p.exists() for p in paths)


def test_csv_has_bom(folder, tmp_path):
    (path,) = write_csv(build_tables(load_answers(folder)[0]), tmp_path / "feedback.csv")
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")


def test_cli_feedback_end_to_end(folder, tmp_path, capsys):
    out = tmp_path / "o.csv"
    assert cli.main(["feedback", str(folder), "--out", str(out)]) == 0
    assert rows_of(out)[1][0] == "s1-1"
    assert "3" in capsys.readouterr().out


def test_csv_cells_that_look_like_formulas_are_neutralized(tmp_path):
    f = tmp_path / "in"
    f.mkdir()
    e = export("=SUM(1)", ["disagree", "agree"], {1: "=HYPERLINK(\"x\")"})
    e["answers"][1]["problem"] = "+cmd"
    put(f, "a.json", e)
    (path,) = write_csv(build_tables(load_answers(f)[0]), tmp_path / "o.csv")
    rows = rows_of(path)
    assert rows[1][7].startswith("=SUM(1): ") is False and rows[1][7][0] not in "=+-@"
    assert rows[2][3].startswith("'+cmd")
