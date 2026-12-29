"""Merge the answer files designers save from audit.html into CSV tables, one per report."""

import csv
import json
from pathlib import Path

VERDICTS = ("agree", "disagree", "none")
HEADER = ["Номер", "Экран", "Правило", "Проблема", "Согласны", "Не согласны", "Не отмечено", "Комментарии"]
SUMMARY_HEADER = ["Правило", "Находок", "Не согласны, %"]
NO_NAME = "без имени"


def _valid(d) -> bool:
    r = d.get("report") if isinstance(d, dict) else None
    a = d.get("answers") if isinstance(d, dict) else None
    return (isinstance(r, dict) and all(k in r for k in ("started", "model", "source"))
            and isinstance(a, list)
            and all(isinstance(x, dict) and "id" in x and x.get("verdict") in VERDICTS for x in a))


def load_answers(folder: Path) -> tuple[list[dict], list[str]]:
    """Valid answer files from the folder, and one message per file that was skipped."""
    exports, msgs = [], []
    for p in sorted(Path(folder).glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            msgs.append(f"Пропущен {p.name}: файл не читается")
            continue
        if _valid(d):
            exports.append(d)
        else:
            msgs.append(f"Пропущен {p.name}: это не файл ответов")
    return exports, msgs


def _table(exports: list[dict]) -> list[list[str]]:
    order: list[str] = []
    info: dict[str, dict] = {}
    marks: dict[str, dict[str, int]] = {}
    comments: dict[str, list[str]] = {}
    for e in exports:
        who = (e.get("reviewer") or "").strip() or NO_NAME
        for a in e["answers"]:
            i = a["id"]
            if i not in info:
                order.append(i)
                info[i] = a
                marks[i] = {v: 0 for v in VERDICTS}
                comments[i] = []
            marks[i][a["verdict"]] += 1
            if a["verdict"] == "disagree" and (a.get("comment") or "").strip():
                comments[i].append(f"{who}: {a['comment'].strip()}")
    rows = [HEADER]
    for i in order:
        a, m = info[i], marks[i]
        rows.append([i, a.get("screen", ""), a.get("rule_id", ""), a.get("problem", ""),
                     str(m["agree"]), str(m["disagree"]), str(m["none"]), "; ".join(comments[i])])
    per_rule: dict[str, list[int]] = {}
    for i in order:
        r = per_rule.setdefault(info[i].get("rule_id", ""), [0, 0, 0])  # findings, disagree, marked
        r[0] += 1
        r[1] += marks[i]["disagree"]
        r[2] += marks[i]["agree"] + marks[i]["disagree"]

    def share(v):
        return round(100 * v[1] / v[2]) if v[2] else -1

    rows += [[], SUMMARY_HEADER]
    for rule, v in sorted(per_rule.items(), key=lambda kv: (-share(kv[1]), kv[0])):
        rows.append([rule, str(v[0]), str(share(v)) if v[2] else ""])
    return rows


def build_tables(exports: list[dict]) -> dict[str, list[list[str]]]:
    groups: dict[tuple, list[dict]] = {}
    for e in exports:
        r = e["report"]
        groups.setdefault((r["started"], r["model"], r["source"]), []).append(e)
    return {f"{k[0]} {k[1]}": _table(v) for k, v in groups.items()}


def _safe(cell: str) -> str:
    """A cell starting with = + - @ would run as a formula in Excel: put a quote in front."""
    return "'" + cell if cell[:1] in ("=", "+", "-", "@", "\t", "\r") else cell


def write_csv(tables: dict[str, list[list[str]]], out: Path) -> list[Path]:
    out = Path(out)
    paths = [out] if len(tables) == 1 else [out.with_name(f"{out.stem}_{n}{out.suffix}") for n in range(1, len(tables) + 1)]
    for path, rows in zip(paths, tables.values()):
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            csv.writer(fh).writerows([[_safe(c) for c in row] for row in rows])
    return paths
