import base64
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from rb.eye.base import EyeError
from rb.types import Action, Candidate, Observation

# Software WebGL: Figma draws the prototype on a WebGL canvas.
LAUNCH_ARGS = [
    "--use-gl=angle", "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist",
]
SETTLE_MS = 300  # poll step when waiting for the screen to stop changing after an action
SETTLE_TIMEOUT_MS = 5000
LOAD_INTERVAL_MS = 1000  # poll step while the prototype loads (it needs about 25 s)
LOAD_TIMEOUT_MS = 45000
GOTO_TIMEOUT_MS = 60000
# Share of pixels that must differ from the corner colour for a screen to count as drawn.
# Figma's loading screen (black, small logo and progress bar) is under 1 %.
MIN_DRAWN_SHARE = 0.02
COOKIE_BUTTON = "Do not allow cookies"
_DRAWN_JS = """async b64 => {
  const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  const bmp = await createImageBitmap(new Blob([bytes], {type: 'image/png'}));
  const ctx = new OffscreenCanvas(bmp.width, bmp.height).getContext('2d');
  ctx.drawImage(bmp, 0, 0);
  const d = ctx.getImageData(0, 0, bmp.width, bmp.height).data;
  let n = 0;
  for (let i = 0; i < d.length; i += 4)
    if (Math.abs(d[i] - d[0]) + Math.abs(d[i + 1] - d[1]) + Math.abs(d[i + 2] - d[2]) > 30) n++;
  return n / (d.length / 4);
}"""
_XY = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


@dataclass
class LayerBox:
    name: str
    x: float
    y: float
    w: float
    h: float


def wait_until_stable(
    take: Callable[[], bytes],
    wait: Callable[[int], None],
    interval_ms: int,
    timeout_ms: int,
    need: int = 2,
    accept: Callable[[bytes], bool] | None = None,
) -> tuple[bytes, bool]:
    """Take screenshots until `need` accepted ones in a row are identical. Return the last and success."""
    shot = take()
    same, elapsed = 0, 0
    while elapsed < timeout_ms:
        wait(interval_ms)
        elapsed += interval_ms
        nxt = take()
        same = same + 1 if nxt == shot and (accept is None or accept(nxt)) else 0
        shot = nxt
        if same >= need - 1:
            return shot, True
    return shot, False


def prepare_url(target: str) -> str:
    """Hide Figma's own toolbar and frame switcher so the user sees only the prototype."""
    if "figma.com" not in urlparse(target).netloc or "hide-ui=" in target:
        return target
    return target + ("&" if "?" in target else "?") + "hide-ui=1"


def _node_id(url: str) -> str | None:
    parts = urlparse(url)
    for query in (parts.query, parts.fragment):
        ids = parse_qs(query).get("node-id")
        if ids:
            return ids[0]
    return None


class FigmaEye:
    def __init__(
        self,
        viewport: tuple[int, int] = (430, 932),
        layers_provider: Callable[[str], list[LayerBox]] | None = None,
    ):
        self.viewport = viewport
        self.layers_provider = layers_provider
        self._target = ""
        self._pw = None
        self._browser = None
        self._page = None
        self._layers: dict[str, LayerBox] = {}
        self._start_index = 0

    def start(self, target: str) -> None:
        self._target = prepare_url(target)
        try:
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch(args=LAUNCH_ARGS)
            self._page = self._browser.new_page(
                viewport={"width": self.viewport[0], "height": self.viewport[1]},
                device_scale_factor=1,
            )
            self._load()
        except PlaywrightError as e:
            raise EyeError(str(e).splitlines()[0]) from e

    def _load(self) -> None:
        self._page.goto(self._target, timeout=GOTO_TIMEOUT_MS)
        self._wait_rendered()
        cookies = self._page.get_by_text(COOKIE_BUTTON, exact=True)
        if cookies.count() and cookies.first.is_visible():
            try:
                cookies.first.click(timeout=3000)
            except PlaywrightError:
                pass  # best effort: carry on as if the banner were absent
            else:
                self._wait_rendered()
        self._start_index = self._history_index()

    def _wait_rendered(self) -> None:
        self._park()
        shot, _ = wait_until_stable(
            self._page.screenshot, self._page.wait_for_timeout, LOAD_INTERVAL_MS, LOAD_TIMEOUT_MS,
            need=3, accept=self.drawn,
        )
        if not self.drawn(shot):
            raise EyeError(
                f"прототип не отрисовался за {LOAD_TIMEOUT_MS // 1000} с: на экране только "
                "чёрный фон или загрузка"
            )

    def drawn(self, shot: bytes) -> bool:
        """True if the screenshot shows more than a single-colour or loading screen."""
        return self._page.evaluate(_DRAWN_JS, base64.b64encode(shot).decode()) >= MIN_DRAWN_SHARE

    def _park(self) -> None:
        # Keep the pointer in the bottom-right corner so hover effects do not count as changes.
        self._page.mouse.move(self.viewport[0] - 1, self.viewport[1] - 1)

    def _history_index(self) -> int:
        return self._page.evaluate("() => window.navigation ? navigation.currentEntry.index : 0")

    def _shot(self) -> bytes:
        self._park()
        self._page.wait_for_timeout(SETTLE_MS)
        shot, _ = wait_until_stable(
            self._page.screenshot, self._page.wait_for_timeout, SETTLE_MS, SETTLE_TIMEOUT_MS
        )
        return shot

    def observe(self, shot_path: Path) -> Observation:
        shot_path = Path(shot_path)
        shot_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            shot_path.write_bytes(self._shot())
            url = self._page.url
        except PlaywrightError as e:
            raise EyeError(str(e).splitlines()[0]) from e
        candidates = []
        self._layers = {}
        node = _node_id(url)
        if self.layers_provider and node:
            for box in self.layers_provider(node):
                cid = f"c{len(candidates) + 1}"
                self._layers[cid] = box
                candidates.append(Candidate(id=cid, label=box.name, kind="layer"))
        return Observation(screenshot=shot_path, candidates=candidates, url=url)

    def _point(self, action: Action) -> tuple[float, float]:
        if action.target:
            if not self._layers:
                raise EyeError("candidate clicks need MCP labels; give a point as text \"x,y\"")
            raise EyeError(
                "candidate clicks need MCP labels mapped to the screen, which is not verified yet; "
                "give a point as text \"x,y\""
            )
        m = _XY.match(action.text or "")
        if not m:
            raise EyeError(f"click needs a point as text \"x,y\", got {action.text!r}")
        x, y = float(m.group(1)), float(m.group(2))
        w, h = self.viewport
        if not (0 <= x < w and 0 <= y < h):
            raise EyeError(f"point {x:g},{y:g} is outside the screen {w}x{h}")
        return x, y

    def act(self, action: Action) -> bool:
        if action.type == "stop":
            return False
        if action.type == "click_text":
            raise EyeError("в режиме Figma нет текста для поиска, используйте координаты")
        if action.type not in ("click", "scroll", "back", "type", "open"):
            raise EyeError(f"unknown action type {action.type}")
        point = self._point(action) if action.type == "click" else None
        try:
            before = self._shot()
            if action.type == "back" and self._history_index() <= self._start_index:
                return False  # nothing to go back to inside the prototype
            self._perform(action, point)
            after = self._shot()
        except PlaywrightError as e:
            raise EyeError(str(e).splitlines()[0]) from e
        return before != after

    def _perform(self, action: Action, point: tuple[float, float] | None) -> None:
        p = self._page
        if action.type == "click":
            p.mouse.click(*point)
        elif action.type == "scroll":
            p.mouse.move(self.viewport[0] / 2, self.viewport[1] / 2)
            p.mouse.wheel(0, self.viewport[1])
        elif action.type == "back":
            p.go_back()
        elif action.type == "type":
            p.keyboard.type(action.text or "")
        elif action.type == "open":
            self._load()

    def close(self) -> None:
        try:
            if self._browser:
                self._browser.close()
        finally:
            try:
                if self._pw:
                    self._pw.stop()
            finally:
                self._browser = self._pw = self._page = None
                self._layers = {}
