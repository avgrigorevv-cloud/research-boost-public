import hashlib
from pathlib import Path

from rb.audit.types import Screen
from rb.imgsize import ImageError, image_size
from rb.report import load_run

IMAGE_EXTS = {".png", ".jpg", ".jpeg"}


class SourceError(Exception):
    pass


def _check(path: Path) -> None:
    try:
        image_size(path)
    except ImageError as e:
        raise SourceError(f"Не удалось открыть картинку {path}: {e}") from e


def run_screens(run_dir: Path) -> list[Screen]:
    run_dir = Path(run_dir)
    try:
        run = load_run(run_dir)
    except FileNotFoundError as e:
        raise SourceError(f"Не найден файл run.json в папке {run_dir}") from e
    except (ValueError, KeyError, TypeError) as e:
        raise SourceError(f"Не удалось прочитать run.json в папке {run_dir}") from e
    if not run.steps:
        raise SourceError(f"В прогоне {run_dir} нет шагов")
    screens: list[Screen] = []
    seen: set[str] = set()
    for step in run.steps:
        if not step.screenshot.is_file():
            raise SourceError(f"Не найден скриншот {step.screenshot}")
        _check(step.screenshot)
        digest = hashlib.sha256(step.screenshot.read_bytes()).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        screens.append(Screen(f"s{len(screens) + 1}", f"шаг {step.index + 1}", step.screenshot))
    return screens


def folder_screens(folder: Path) -> list[Screen]:
    folder = Path(folder)
    if not folder.is_dir():
        raise SourceError(f"Папка не найдена: {folder}")
    files = sorted(
        (p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS),
        key=lambda p: p.name,
    )
    if not files:
        raise SourceError(f"В папке {folder} нет PNG или JPEG")
    for p in files:
        _check(p)
    return [Screen(f"s{i}", p.name, p) for i, p in enumerate(files, 1)]
