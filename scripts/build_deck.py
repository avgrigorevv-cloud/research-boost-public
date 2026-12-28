"""Сборка методологической презентации: данные из runs/ и шаблон в один файл HTML."""
import argparse
import base64
import hashlib
import json
import re
import sys
from pathlib import Path

from rb.audit.store import load_audit
from rb.heuristics.catalog import CATALOG_VERSION, load_catalog
from rb.imgsize import ImageError, image_size
from rb.report import load_run

MAX_IMAGES = 8
MIMES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
CLASSES = ("critical", "debt", "minor")


class DeckDataError(Exception):
    pass


def _read(path: Path) -> bytes:
    path = Path(path)
    try:
        return path.read_bytes()
    except OSError as e:
        raise DeckDataError(f"Не удалось прочитать картинку {path.name}") from e


def _uri(path: Path, data: bytes) -> str:
    mime = MIMES.get(Path(path).suffix.lower())
    if mime is None:
        raise DeckDataError(f"Неизвестный формат картинки {Path(path).name}, нужны png или jpg")
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


def image_uri(path: Path) -> str:
    if Path(path).suffix.lower() not in MIMES:
        raise DeckDataError(f"Неизвестный формат картинки {Path(path).name}, нужны png или jpg")
    return _uri(path, _read(path))


def js_safe_json(data) -> str:
    text = json.dumps(data, ensure_ascii=False)
    for ch, esc in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026"),
                    ("\u2028", "\\u2028"), ("\u2029", "\\u2029")):
        text = text.replace(ch, esc)
    return text


class _Images:
    def __init__(self):
        self.uris: list[str] = []
        self._index: dict[str, int] = {}

    def add(self, path: Path) -> int | None:
        data = _read(path)
        key = hashlib.sha256(data).hexdigest()
        if key in self._index:
            return self._index[key]
        if len(self.uris) >= MAX_IMAGES:
            return None
        self.uris.append(_uri(path, data))
        self._index[key] = len(self.uris) - 1
        return self._index[key]


def _action_text(a) -> str:
    if _tap(a):  # the ring on the phone shows the place; raw pixel numbers mean nothing to a reader
        return "Нажимает в отмеченную точку"
    if a.type == "click":
        where = a.text if a.text and not a.target else a.target
        return f"Нажимает на {where}" if where else "Нажимает"
    if a.type == "click_text":
        return f"Нажимает на текст «{a.text}»"
    if a.type == "type":
        return f"Вводит «{a.text or ''}»"
    if a.type == "open":
        return f"Открывает {a.text or a.target or 'страницу'}"
    if a.type == "scroll":
        return "Прокручивает страницу"
    if a.type == "back":
        return "Возвращается назад"
    if a.type == "stop":
        return "Заканчивает сценарий"
    return a.type


_POINT = re.compile(r"^\s*(\d+)\s*,\s*(\d+)\s*$")


def _tap(a) -> list[int] | None:
    """A click on a picture (Figma mode) carries "x,y" in screenshot pixels; return that point."""
    m = _POINT.match(a.text or "") if a.type == "click" and not a.target else None
    return [int(m.group(1)), int(m.group(2))] if m else None


_STEP_LABEL = re.compile(r"^(\s*шаг\s+)(\d+)(\s*)$", re.IGNORECASE)


def _step_labels(audit: dict, steps: list[dict]) -> None:
    """Make "шаг N" labels 1-based like slide 3. Old audits were numbered from 0.
    A screen whose image is a run4 step takes that step's position; otherwise a 0-based set gets +1."""
    first = {}
    for pos, st in enumerate(steps):
        if st["image"] is not None:
            first.setdefault(st["image"], pos)
    found = [(sc, m) for sc in audit["screens"] if (m := _STEP_LABEL.match(sc["label"] or ""))]
    shift = 1 if found and min(int(m.group(2)) for _, m in found) == 0 else 0
    for sc, m in found:
        n = first[sc["image"]] + 1 if sc["image"] in first else int(m.group(2)) + shift
        sc["label"] = f"{m.group(1)}{n}{m.group(3)}"


def _load(runs_dir: Path, name: str, filename: str, loader):
    d = runs_dir / name
    if not d.is_dir():
        raise DeckDataError(f"Не найдена папка {name}")
    if not (d / filename).is_file():
        raise DeckDataError(f"В папке {name} нет файла {filename}")
    try:
        return loader(d)
    except (ValueError, KeyError, TypeError) as e:
        raise DeckDataError(f"Не удалось разобрать {filename} в папке {name}") from e


def _audit(run, images: _Images) -> dict:
    by_class = dict.fromkeys(CLASSES, 0)
    screens = []
    for sa in run.screens:
        findings = []
        for f in sa.findings:
            by_class[f.klass] = by_class.get(f.klass, 0) + 1
            findings.append({"rule_id": f.rule_id, "score": f.score, "klass": f.klass,
                             "problem": f.problem, "fix": f.fix,
                             "box": {"x": f.box.x, "y": f.box.y, "w": f.box.w, "h": f.box.h} if f.box else None})
        try:
            size = list(image_size(sa.screen.image))
        except ImageError:
            size = None
        screens.append({"label": sa.screen.label, "image": images.add(sa.screen.image),
                        "size": size, "status": sa.status, "findings": findings})
    return {"model": run.model, "cli_model": run.cli_model,
            "total": sum(by_class.values()), "by_class": by_class, "screens": screens}


def load_deck_data(runs_dir: Path, run4: str, audit_a: str, audit_b: str) -> dict:
    runs_dir = Path(runs_dir)
    if not runs_dir.is_dir():
        raise DeckDataError(f"Не найдена папка {runs_dir.name}")
    r4 = _load(runs_dir, run4, "run.json", load_run)
    a = _load(runs_dir, audit_a, "audit.json", load_audit)
    b = _load(runs_dir, audit_b, "audit.json", load_audit)
    images = _Images()
    audits_a = _audit(a, images)  # audit A goes first in the image priority
    steps = [{"index": s.index, "comment": s.comment, "action_text": _action_text(s.action),
              "note_type": s.note_type, "tap": _tap(s.action), "image": images.add(s.screenshot)} for s in r4.steps]
    audits_b = _audit(b, images)
    for au in (audits_a, audits_b):
        _step_labels(au, steps)
    return {
        "images": images.uris,
        "run4": {"model": r4.model, "steps": steps},
        "audits": [audits_a, audits_b],
        "rules": [{"id": r.id, "title": r.title, "description": r.description,
                   "look_for": r.look_for, "related": r.related} for r in load_catalog()],
        "catalog_version": CATALOG_VERSION,
    }


TEMPLATE = Path(__file__).resolve().parent / "deck_template.html"
PLACEHOLDER = "__DECK_DATA__"
DEFAULT_RUN4 = "2026-12-17_claude_12-09-13"
DEFAULT_AUDIT_A = "2026-12-17_audit_claude_13-45-52"
DEFAULT_AUDIT_B = "2026-12-17_audit_codex_13-47-27"


def render_deck(data: dict) -> str:
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count(PLACEHOLDER) != 1:
        raise DeckDataError("В шаблоне презентации должно быть ровно одно место для данных")
    return template.replace(PLACEHOLDER, js_safe_json(data))


def build_deck(runs_dir: Path, run4: str, audit_a: str, audit_b: str, out: Path) -> Path:
    html = render_deck(load_deck_data(runs_dir, run4, audit_a, audit_b))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Собрать методологическую презентацию Research Boost")
    ap.add_argument("--runs", type=Path, default=Path("runs"))
    ap.add_argument("--run4", default=DEFAULT_RUN4)
    ap.add_argument("--audit-a", default=DEFAULT_AUDIT_A)
    ap.add_argument("--audit-b", default=DEFAULT_AUDIT_B)
    ap.add_argument("--out", type=Path, default=Path("runs/deck/research-boost.html"))
    args = ap.parse_args(argv)
    try:
        path = build_deck(args.runs, args.run4, args.audit_a, args.audit_b, args.out)
    except DeckDataError as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        return 2
    print(f"Готово: {path} ({path.stat().st_size // 1024} КБ)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
