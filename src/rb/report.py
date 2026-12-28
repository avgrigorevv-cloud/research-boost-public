import base64
import html
import json
from dataclasses import asdict
from pathlib import Path

from rb.theme import CSS as THEME_CSS, FONT_LINK
from rb.types import Action, Run, StepRecord

NOTE_LABELS = {"good": ("Хорошо", "good"), "warning": ("Замечание", "warn"), "note": ("Заметка", "info")}
STOP_REASONS = {
    "stop": "Пользователь закончил сценарий",
    "max_steps": "Достигнут предел шагов",
    "errors": "Прогон остановлен после трёх ошибок подряд",
    "eye_error": "Прогон остановлен: страница недоступна для наблюдения",
    "interrupted": "Прогон прерван пользователем",
    "crashed": "Прогон остановлен из-за неожиданной ошибки",
}

MARKS = {"ok": ("m-ok", "✓"), "no_reaction": ("m-nr", "○ без реакции"), "error": ("m-err", "✗")}

CSS = THEME_CSS


def _rel(path: Path, out_dir: Path) -> str:
    path = Path(path)
    for p, d in ((path, out_dir), (path.resolve(), out_dir.resolve())):
        try:
            return p.relative_to(d).as_posix()
        except ValueError:
            pass
    return path.resolve().as_posix()


def save_run(run: Run, out_dir: Path) -> None:
    out_dir = Path(out_dir)
    data = asdict(run)
    for step, rec in zip(run.steps, data["steps"]):
        rec["screenshot"] = _rel(step.screenshot, out_dir)
    (out_dir / "run.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_run(out_dir: Path) -> Run:
    out_dir = Path(out_dir)
    data = json.loads((out_dir / "run.json").read_text(encoding="utf-8"))
    steps = []
    for s in data.pop("steps"):
        s["action"] = Action(**s["action"])
        s["screenshot"] = out_dir / s["screenshot"]  # absolute paths stay as they are
        steps.append(StepRecord(**s))
    return Run(**data, steps=steps)


def model_label(run: Run) -> str:
    return f"{run.model} ({run.cli_model or 'по умолчанию'})"


def _e(value) -> str:
    return html.escape(str(value))


def _action_html(a: Action) -> str:
    if a.type == "click":
        label = f"click {a.target}"
    elif a.type == "click_text":
        label = f"click_text {a.text}"
    elif a.type in ("type", "open"):
        label = f"{a.type} {a.text or a.target or ''}".strip()
    else:
        label = a.type
    if a.type == "click" and a.text and not a.target:
        label = f"click {a.text}"
    return f"<code>{_e(label)}</code>"


def _img_src(path: Path, base_dir: Path | None) -> str:
    p = Path(path)
    if base_dir is not None:
        return _rel(p, Path(base_dir))
    return p.as_posix() if not p.is_absolute() else p.name


_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def _data_uri(path: Path, base_dir: Path | None) -> str | None:
    p = Path(path)
    if not p.exists() and not p.is_absolute() and base_dir is not None:
        p = Path(base_dir) / p
    mime = _MIME.get(p.suffix.lower())
    if mime is None:
        return None
    try:
        raw = p.read_bytes()
    except OSError:
        return None
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _embed_src(path: Path, base_dir: Path | None) -> str:
    return _e(_data_uri(path, base_dir) or _img_src(path, base_dir))


def _step_html(s: StepRecord, base_dir: Path | None) -> str:
    err = s.status == "error"
    mark = MARKS[s.status]
    label, cls = NOTE_LABELS.get(s.note_type, NOTE_LABELS["note"])
    parts = [f'<div class="card{" err" if err else ""}"><div class="head">',
             f'<span class="num">Шаг {s.index + 1}</span>']
    if not err:
        parts.append(_action_html(s.action))
        parts.append(f'<span class="badge {cls}">{label}</span>')
    parts.append(f'<span class="mark {mark[0]}">{mark[1]}</span></div>')
    if err:
        parts.append(f'<div class="errtext">Ошибка: {_e(s.error or "")}</div>')
    if s.comment:
        parts.append(f"<div>{_e(s.comment)}</div>")
    parts.append(f'<div class="cnt">интерактивных на экране: {_e(s.candidate_count)}</div>')
    parts.append(f'<img src="{_embed_src(s.screenshot, base_dir)}" alt="Шаг {s.index + 1}"></div>')
    return "".join(parts)


def render_report(run: Run, base_dir: Path | None = None) -> str:
    n = len(run.steps)
    ok = sum(s.status == "ok" for s in run.steps)
    nr = sum(s.status == "no_reaction" for s in run.steps)
    er = sum(s.status == "error" for s in run.steps)
    reason = STOP_REASONS.get(run.stop_reason, run.stop_reason)
    steps = "\n".join(_step_html(s, base_dir) for s in run.steps)
    return f"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>UX-прогон прототипа</title>{FONT_LINK}<style>{CSS}</style></head>
<body><div class="wrap">
<h1>UX-прогон прототипа</h1>
<div class="sub">{_e(run.target)}</div>
<div class="card meta">
<div><b>Модель:</b> {_e(model_label(run))}</div>
<div><b>Версия CLI:</b> {_e(run.cli_version)}</div>
<div><b>Режим:</b> {_e(run.mode)}</div>
<div><b>Дата:</b> {_e(run.started)}</div>
<div><b>Персона:</b> {_e(run.persona)}</div>
<div><b>Цель:</b> {_e(run.goal)}</div>
</div>
<div class="summary">Шагов: {n} · Успешных: {ok} · Без реакции: {nr} · С ошибкой: {er}</div>
{steps}
<div class="final">{_e(reason)}</div>
</div></body></html>
"""


def write_report(run: Run, out_dir: Path) -> Path:
    path = Path(out_dir) / "report.html"
    path.write_text(render_report(run, base_dir=Path(out_dir)), encoding="utf-8")
    return path
