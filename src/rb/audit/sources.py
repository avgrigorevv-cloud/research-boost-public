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


HTML_VIEWPORT = (390, 844)
HTML_MAX_SCREENS = 4


def html_screens(target: str, out_dir: Path, max_screens: int = HTML_MAX_SCREENS) -> list[Screen]:
    """Screenshots of an HTML page (file path or http(s) address): the first screen, then scrolling down."""
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    from rb.eye.html import _to_url

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    url = _to_url(target)
    w, h = HTML_VIEWPORT
    screens: list[Screen] = []
    seen: set[str] = set()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": w, "height": h})
                page.goto(url)
                try:
                    page.wait_for_load_state(timeout=10000)
                except PlaywrightError:
                    pass  # a slow page is captured as it is
                total = page.evaluate("document.documentElement.scrollHeight")
                for i in range(max_screens):
                    page.evaluate("y => window.scrollTo(0, y)", i * h)
                    page.wait_for_timeout(400)
                    data = page.screenshot()
                    digest = hashlib.sha256(data).hexdigest()
                    if digest in seen:
                        break  # the page did not scroll any further
                    seen.add(digest)
                    path = out_dir / f"html_{len(screens) + 1}.png"
                    path.write_bytes(data)
                    screens.append(Screen(f"s{len(screens) + 1}", f"экран {len(screens) + 1}", path))
                    if (i + 1) * h >= total:
                        break
            finally:
                browser.close()
    except PlaywrightError as e:
        raise SourceError(f"Не удалось открыть страницу {target}: {str(e).splitlines()[0]}") from e
    if not screens:
        raise SourceError(f"Не удалось снять скриншоты страницы {target}")
    return screens
