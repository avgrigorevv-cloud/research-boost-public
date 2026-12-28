from pathlib import Path

from rb.audit.report import (CLASS_LABELS, EXTRA_CSS as AUDIT_CSS, SCALE_NOTE, STOPS, _data_uri, _name,
                             _rule_titles, _sorted)
from rb.audit.types import CLASSES, AuditRun, Finding
from rb.theme import FONT_LINK
from rb.report import CSS, _e, model_label

EXTRA_CSS = """
.wrap.wide{max-width:none}
.warnbar{color:var(--warn);border:1px solid var(--warn);border-radius:var(--r);padding:12px 20px;font-weight:600}
.cols{display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));gap:12px;flex:1 1 400px;min-width:0}
.mcol{min-width:0}
.mcol .mname{font:500 19px/1.3 var(--f-head);margin-bottom:6px}
.item{border-top:1px solid var(--line);padding-top:8px;margin-top:8px;font-size:14.5px}
.empty{color:var(--muted);font:11.5px var(--f-mono);letter-spacing:.08em;text-transform:uppercase}
.mscroll{overflow-x:auto}
table.matrix{border-collapse:collapse;width:100%}
table.matrix th,table.matrix td{border-bottom:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top}
table.matrix th{font:400 11.5px var(--f-mono);letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
table.matrix td.n{text-align:center;font:600 19px var(--f-head);font-variant-numeric:tabular-nums}
.shot{flex:0 1 360px;max-width:360px}
.shot img{display:block;box-sizing:border-box;width:100%;max-width:360px;margin-top:0}
"""
SOURCE_ERROR = ("Аудиты сделаны для разных источников: «{a}» и «{b}». "
                "Сравнивать можно только аудиты одних и тех же экранов")
CATALOG_WARNING = "Версии каталога эвристик различаются, сравнение может быть неточным"


def _item(f: Finding) -> str:
    label = CLASS_LABELS.get(f.klass, f.klass)
    return (f'<div class="item"><span class="badge k-{_e(f.klass)}">{_e(label)}</span> '
            f'<span class="cnt">{_e(f.score)}/5</span> <code>{_e(f.rule_id)}</code>'
            f'<div>{_e(f.problem)}</div><div><b>Совет:</b> {_e(f.fix)}</div></div>')


def _col(sa) -> str:
    if sa is None:
        return '<div class="mcol empty">нет экрана</div>'
    if sa.status == "error":
        return f'<div class="mcol"><div class="errtext">Ошибка: {_e(sa.error or "")}</div></div>'
    return '<div class="mcol">' + ("".join(_item(f) for f in _sorted(sa.findings)) or '<div class="empty">Находок нет</div>') + "</div>"


def render_audit_comparison(runs: list[AuditRun], base_dir: Path | None = None) -> str:
    if len(runs) < 2:
        raise ValueError("Для сравнения нужно минимум два аудита")
    first = runs[0]
    for r in runs[1:]:
        if r.source != first.source:
            raise ValueError(SOURCE_ERROR.format(a=first.source, b=r.source))
    rules = _rule_titles()
    warn = f'<div class="warnbar">{CATALOG_WARNING}</div>' if any(
        r.catalog_version != first.catalog_version for r in runs[1:]) else ""

    cards = []
    for r in runs:
        fs = [f for sa in r.screens for f in sa.findings]
        by_class = " · ".join(f"{CLASS_LABELS[k]}: {sum(f.klass == k for f in fs)}" for k in CLASSES)
        stop = STOPS.get(r.stop_reason)
        stop_line = f'<div class="cnt">{stop}</div>' if stop else ""
        cards.append(f'<div class="card mcol"><div class="mname">{_e(model_label(r))}</div>'
                     f'<div class="cnt">CLI {_e(r.cli_version)} · {_e(r.started)}</div>{stop_line}'
                     f'<div class="cnt">Версия каталога: {_e(r.catalog_version)}</div>'
                     f'<div>Находок: {len(fs)}</div><div class="cnt">{by_class}</div></div>')
    n = len(runs)
    heads = f'<div class="cols" style="--n:{n};flex:none;margin-bottom:12px">{"".join(cards)}</div>'

    counts = [{} for _ in runs]
    for c, r in zip(counts, runs):
        for sa in r.screens:
            for f in sa.findings:
                c[f.rule_id] = c.get(f.rule_id, 0) + 1
    ids = sorted({i for c in counts for i in c})
    known = [i for i in (r for r in rules) if i in ids]
    ids = known + sorted(i for i in ids if i not in rules)
    th = "".join(f"<th>{_e(model_label(r))}</th>" for r in runs)
    body = "".join(
        f"<tr><td><code>{_e(_name(i, rules))}</code></td>"
        + "".join(f'<td class="n">{c.get(i, 0)}</td>' for c in counts) + "</tr>"
        for i in ids)
    matrix = (f'<div class="card"><div class="summary">Находки по правилам</div><div class="cnt">{SCALE_NOTE}</div>'
              f'<div class="mscroll"><table class="matrix"><thead><tr><th>Правило</th>{th}</tr></thead><tbody>{body}</tbody></table></div></div>'
              if ids else '<div class="card"><div class="summary">Находок нет ни в одном аудите</div></div>')

    labels: list[str] = []
    for r in runs:
        for sa in r.screens:
            if sa.screen.label not in labels:
                labels.append(sa.screen.label)
    rows = []
    for lab in labels:
        sas = [next((sa for sa in r.screens if sa.screen.label == lab), None) for r in runs]
        src = next((_data_uri(sa.screen.image, base_dir) for sa in sas if sa is not None), None)
        img = f'<img src="{src}" alt="{_e(lab)}">' if src else ""
        rows.append(f'<div class="card"><div class="head"><h2>{_e(lab)}</h2></div><div class="row">'
                    f'<div class="shot">{img}</div>'
                    f'<div class="cols" style="--n:{n}">{"".join(_col(sa) for sa in sas)}</div></div></div>')
    return f"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Сравнение аудитов</title>{FONT_LINK}<style>{CSS}{AUDIT_CSS}{EXTRA_CSS}</style></head>
<body><div class="wrap wide">
<h1>Сравнение аудитов</h1>
<div class="sub">{_e(first.source)}</div>
{warn}
{heads}
{matrix}
{"".join(rows)}
</div></body></html>
"""
