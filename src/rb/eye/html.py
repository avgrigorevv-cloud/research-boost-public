import hashlib
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from rb.eye.base import EyeError
from rb.types import Action, Candidate, Observation

SELECTOR = "a, button, input, select, textarea, [role=button]"
SETTLE_MS = 300
LOAD_TIMEOUT_MS = 3000

_LABEL_JS = """el => {
  const text = (el.innerText || '').trim();
  const tag = el.tagName.toLowerCase();
  const label = text || el.getAttribute('aria-label') || el.getAttribute('placeholder')
    || el.getAttribute('name') || el.value || '';
  const kind = ['input', 'textarea', 'select'].includes(tag) ? 'input' : tag === 'a' ? 'link' : 'button';
  return [String(label).trim(), kind];
}"""


def _to_url(target: str) -> str:
    if target.startswith(("http://", "https://", "file://", "data:")):
        return target
    return Path(target).resolve().as_uri()


class HtmlEye:
    def __init__(self, viewport: tuple[int, int] = (390, 844)):
        self.viewport = viewport
        self._target = ""
        self._pw = None
        self._browser = None
        self._page = None
        self._handles: dict = {}

    def start(self, target: str) -> None:
        self._target = _to_url(target)
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch()
        self._page = self._browser.new_page(
            viewport={"width": self.viewport[0], "height": self.viewport[1]}
        )
        self._page.goto(self._target)

    def _shot(self) -> bytes:
        self._page.wait_for_timeout(SETTLE_MS)
        return self._page.screenshot()

    def observe(self, shot_path: Path) -> Observation:
        shot_path = Path(shot_path)
        shot_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._page.wait_for_load_state(timeout=LOAD_TIMEOUT_MS)
        except PlaywrightError:
            pass  # a slow page is observed as it is
        try:
            shot_path.write_bytes(self._shot())
            self._handles = {}
            candidates = []
            for el in self._page.query_selector_all(SELECTOR):
                if not el.is_visible():
                    continue
                label, kind = el.evaluate(_LABEL_JS)
                cid = f"c{len(candidates) + 1}"
                self._handles[cid] = el
                candidates.append(Candidate(id=cid, label=label, kind=kind))
            return Observation(screenshot=shot_path, candidates=candidates, url=self._page.url)
        except PlaywrightError as e:
            raise EyeError(str(e).splitlines()[0]) from e

    def _handle(self, cid: str | None):
        el = self._handles.get(cid)
        if el is None:
            raise EyeError(f"unknown candidate {cid}")
        return el

    def act(self, action: Action) -> bool:
        if action.type == "stop":
            return False
        try:
            before = hashlib.sha256(self._shot()).hexdigest()
            self._perform(action)
            after = hashlib.sha256(self._shot()).hexdigest()
        except PlaywrightError as e:
            raise EyeError(str(e).splitlines()[0]) from e
        return before != after

    def _perform(self, action: Action) -> None:
        p = self._page
        if action.type == "click":
            self._handle(action.target).click(timeout=3000)
        elif action.type == "click_text":
            loc = p.get_by_text(action.text or "")
            for i in range(loc.count()):
                if loc.nth(i).is_visible():
                    loc.nth(i).click(timeout=3000)
                    return
            raise EyeError(f"no visible element with text {action.text!r}")
        elif action.type == "type":
            self._handle(action.target).fill(action.text or "", timeout=3000)
        elif action.type == "scroll":
            p.evaluate("h => window.scrollBy(0, h)", self.viewport[1])
        elif action.type == "back":
            p.go_back()
            if p.url == "about:blank":  # fell off the start of history
                p.go_forward()
        elif action.type == "open":
            p.goto(self._target)
        else:
            raise EyeError(f"unknown action type {action.type}")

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
                self._handles = {}
