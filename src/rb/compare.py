from pathlib import Path, PurePath
from urllib.parse import parse_qs, urldefrag, urlsplit

from rb.report import CSS, MARKS, NOTE_LABELS, STOP_REASONS, _action_html, _e, _embed_src, model_label
from rb.theme import FONT_LINK
from rb.types import Run, StepRecord

EXTRA_CSS = """
.wrap.wide{max-width:none}
table.cmp{border-collapse:separate;border-spacing:12px 0;width:100%;table-layout:fixed;min-width:640px}
table.cmp th,table.cmp td{vertical-align:top;text-align:left;font-weight:400}
th.col{background:var(--surface);border:1px solid var(--line);border-radius:var(--r);padding:16px}
th.col .model{font:500 19px/1.3 var(--f-head);margin-bottom:4px}
td.cell{padding:0 0 12px}
td.cell .card,td.empty{margin:0}
td.empty{color:var(--muted);font:11.5px var(--f-mono);letter-spacing:.08em;text-transform:uppercase;border:1px dashed var(--line);border-radius:var(--r);padding:16px}
.warnbar{color:var(--warn);border:1px solid var(--warn);border-radius:var(--r);padding:12px 20px;font-weight:600}
.cmpscroll{overflow-x:auto}
"""
WARNING = "Персона или цель различаются, сравнение может быть неточным"


def _target_key(target: str) -> str:
    if "figma.com" in target:
        u = urlsplit(target)
        parts = [p for p in u.path.split("/") if p]
        key = parts[1] if len(parts) > 1 else u.path  # /proto/<file key>/<name>
        return f"figma:{key}:{parse_qs(u.query).get('node-id', [''])[0]}"
    if target.startswith(("http://", "https://")):
        return urldefrag(target)[0].rstrip("/")
    return PurePath(target).name


def _summary(run: Run) -> str:
    c = {k: sum(s.status == k for s in run.steps) for k in MARKS}
    return f"шагов: {len(run.steps)} · ok: {c['ok']} · no_reaction: {c['no_reaction']} · errors: {c['error']}"


def _cell(s: StepRecord | None, base_dir: Path | None) -> str:
    if s is None:
        return '<td class="empty">нет шага</td>'
    cls, sym = MARKS[s.status]
    label, badge = NOTE_LABELS.get(s.note_type, NOTE_LABELS["note"])
    parts = [f'<td class="cell"><div class="card{" err" if s.status == "error" else ""}"><div class="head">']
    if s.status != "error":
        parts += [_action_html(s.action), f'<span class="badge {badge}">{label}</span>']
    parts.append(f'<span class="mark {cls}">{sym}</span></div>')
    if s.status == "error":
        parts.append(f'<div class="errtext">Ошибка: {_e(s.error or "")}</div>')
    if s.comment:
        parts.append(f"<div>{_e(s.comment)}</div>")
    parts.append(f'<img src="{_embed_src(s.screenshot, base_dir)}" alt="Шаг {s.index + 1}"></div></td>')
    return "".join(parts)


def render_comparison(runs: list[Run], base_dir: Path | None = None) -> str:
    if len(runs) < 2:
        raise ValueError("Для сравнения нужно минимум два прогона")
    first = runs[0]
    for r in runs[1:]:
        if _target_key(r.target) != _target_key(first.target):
            raise ValueError(
                f"Прогоны сделаны на разных прототипах: «{first.target}» и «{r.target}». "
                "Сравнивать можно только прогоны одного прототипа"
            )
    differs = any(r.persona != first.persona or r.goal != first.goal for r in runs[1:])
    warn = f'<div class="warnbar">{WARNING}</div>' if differs else ""
    heads = "".join(
        f'<th class="col"><div class="model">{_e(model_label(r))}</div>'
        f'<div class="cnt">CLI {_e(r.cli_version)} · {_e(r.started)}</div>'
        f'<div class="cnt">{_e(STOP_REASONS.get(r.stop_reason, r.stop_reason))}</div>'
        f'<div class="cnt">{_e(_summary(r))}</div></th>'
        for r in runs
    )
    rows = "\n".join(
        '<tr class="row">' + "".join(_cell(r.steps[i] if i < len(r.steps) else None, base_dir) for r in runs) + "</tr>"
        for i in range(max(len(r.steps) for r in runs))
    )
    return f"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Сравнение моделей</title>{FONT_LINK}<style>{CSS}{EXTRA_CSS}</style></head>
<body><div class="wrap wide">
<h1>Сравнение моделей</h1>
<div class="sub">{_e(first.target)}</div>
{warn}
<div class="card meta">
<div><b>Персона:</b> {_e(first.persona)}</div>
<div><b>Цель:</b> {_e(first.goal)}</div>
</div>
<div class="cmpscroll"><table class="cmp"><thead><tr>{heads}</tr></thead>
<tbody>
{rows}
</tbody></table></div>
</div></body></html>
"""
