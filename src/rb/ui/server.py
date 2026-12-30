"""`rb ui`: a local page to run `rb audit` without a terminal.

Security model: the server listens on 127.0.0.1 only, every request must carry a random
token as the first path segment, the Host header must name this server (DNS rebinding),
a present Origin must be this page, POST bodies are JSON or multipart only. Uploaded files get
generated names in a fresh temp folder and are checked by magic bytes. Nothing from the
filesystem is served except the page, the current screen of the active run, and audit.html
and report.html of runs this server created. Error text sent to the page is fixed Russian
text, never stderr, paths, prompts, persona text or links. Subprocesses get argv lists, never
a shell; the persona goes through a temp file that is deleted when the walk ends.
"""

import email.parser
import email.policy
import hmac
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from rb.adapters.base import AdapterUnavailable
from rb.audit.figma_frames import parse_nodes
from rb.audit.sources import SourceError, run_screens
from rb.audit.store import load_audit
from rb.imgsize import ImageError, image_size
from rb.report import load_run
from rb.ui.page import render_page

MAX_FILES = 12
MAX_FILE_BYTES = 15 * 1024 * 1024
MAX_BODY = MAX_FILES * MAX_FILE_BYTES + 1024 * 1024
MAX_JSON = 64 * 1024
SECONDS_PER_SCREEN = 20
SECONDS_PER_STEP = 30
THOROUGH_PASSES = 3
MAX_STEPS = (3, 30)
DEFAULT_STEPS = 15
MAX_URL = 2000
MAX_PERSONA = 4000
MAX_GOAL = 300
MAX_AUDIENCES = 40
PROGRESS = re.compile(r"^\[progress\] screen (\d+)/(\d+) pass (\d+)/(\d+)\s*$")
STEP = re.compile(r"^\[progress\] step (\d+)/(\d+)\s*$")
CONTROL = re.compile(r"[\x00-\x1f\x7f]")
CLI_MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:\-\[\]]{0,63}$")
MODELS = ("claude", "codex", "agy", "api")
INSTALL_HINT = {
    "claude": "Claude Code не найден. Установите его и войдите командой claude auth login",
    "codex": "Codex не найден. Установите его и войдите командой codex login",
    "agy": "",  # optional and experimental: no hint when it is not installed
    "api": "",  # optional: ready only when RB_API_KEY and RB_API_MODEL are set
}
LOGIN_CMD = {"claude": ["claude", "auth", "status"], "codex": ["codex", "login", "status"]}
LOGIN_HINT = {"claude": "Войдите командой claude auth login", "codex": "Войдите командой codex login"}

ERR_INTERNAL = "Что-то пошло не так. Закройте окно и снова запустите rb ui."
ERR_BUSY = "Проверка уже идет. Дождитесь конца или остановите ее."
ERR_NO_SCREENS = ("Модель не дошла ни до одного экрана прототипа, проверять нечего. Проверьте, что ссылка "
                  "открывается без входа в аккаунт, и запустите еще раз.")


class BadRequest(Exception):
    """Message is shown to the person as is: keep it plain Russian, no paths."""


def image_kind(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    return None


def model_status(name: str) -> dict:
    """Installed and logged in? Never calls a model, only `--version`-like CLI commands."""
    from rb.cli import make_adapter
    try:
        make_adapter(name).check()
    except AdapterUnavailable:
        return {"ok": False, "hint": INSTALL_HINT[name]}
    if name not in LOGIN_CMD:  # agy and api: no login command, the audit itself reports a problem
        return {"ok": True, "hint": ""}
    try:
        r = subprocess.run(LOGIN_CMD[name], capture_output=True, text=True, timeout=20,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return {"ok": True, "hint": ""}  # cannot tell: let the audit itself report a problem
    if r.returncode != 0 or '"loggedIn": false' in r.stdout or "Not logged in" in r.stdout + r.stderr:
        return {"ok": False, "hint": LOGIN_HINT[name]}
    return {"ok": True, "hint": ""}


def list_runs(runs_dir: Path) -> list[dict]:
    """Directories under runs/ with a readable run.json, newest first. Values are safe to show."""
    out = []
    try:
        dirs = [d for d in runs_dir.iterdir() if d.is_dir() and (d / "run.json").is_file()]
    except OSError:
        return []
    for d in dirs:
        try:
            data = json.loads((d / "run.json").read_text(encoding="utf-8"))
            screens = run_screens(d)
        except (OSError, ValueError, SourceError):
            continue
        out.append({"name": d.name, "started": str(data.get("started") or ""),
                    "goal": str(data.get("goal") or ""), "model": str(data.get("model") or ""),
                    "screens": len(screens), "images": [s.image for s in screens]})
    out.sort(key=lambda r: (r["started"], r["name"]), reverse=True)
    return out


def is_figma_url(url: str) -> bool:
    try:
        u = urlparse(url)
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    return u.scheme == "https" and (host == "figma.com" or host.endswith(".figma.com")) and len(url) < 2000


def is_http_url(url: str) -> bool:
    """A page address for `rb run`: http(s), a host, no login in the URL, no spaces or control chars."""
    if not url or len(url) > MAX_URL or CONTROL.search(url) or " " in url or "\\" in url:
        return False
    try:
        u = urlparse(url)
        host = u.hostname
        u.port  # raises on a bad port
    except ValueError:
        return False
    return u.scheme in ("http", "https") and bool(host) and "@" not in u.netloc


def list_audiences(folder: Path) -> list[dict]:
    """./audiences/*.md as {name, title, text}; title is the first line without the leading #."""
    out = []
    try:
        files = sorted(p for p in folder.glob("*.md") if p.is_file())[:MAX_AUDIENCES]
    except OSError:
        return []
    for p in files:
        try:
            text = p.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError):
            continue
        first = next((ln for ln in text.splitlines() if ln.strip()), p.stem)
        title = first.lstrip("#").strip() or p.stem
        out.append({"name": p.name, "title": title[:120], "text": text})
    return out


class Job:
    def __init__(self, proc: subprocess.Popen, images: list[Path], total: int, passes: int,
                 tmp: Path | None, kind: str = "audit", max_steps: int = 0):
        self.proc = proc
        self.kind = kind  # audit: one rb audit; proto: rb run, then rb audit of that run
        self.stage = 1 if kind == "proto" else 2
        self.step = 0
        self.max_steps = max_steps
        self.known: set[str] = set()  # runs/ folders that existed before the start
        self.walk_dir: Path | None = None
        self.walk_steps = 0
        self.images = images  # current-screen thumbnails, may be empty (Figma)
        self.total = total
        self.passes = passes
        self.tmp = tmp
        self.started = time.monotonic()
        self.ended: float | None = None
        self.screen = 0
        self.pass_ = 0
        self.phase = "running"  # running, done, stopped, error
        self.stop_requested = False
        self.report_line: str | None = None
        self.walk_line: str | None = None
        self.audit_args: tuple = ()
        self.stderr: list[str] = []
        self.result: dict | None = None
        self.message = ""


class UIServer:
    def __init__(self, root: Path, runner: list[str] | None = None, status_fn=None,
                 port: int = 0, token: str | None = None):
        self.root = Path(root).resolve()
        self.runs_dir = self.root / "runs"
        self.runner = list(runner) if runner else [sys.executable, "-m", "rb.cli"]
        self.status_fn = status_fn or model_status
        self.token = token or secrets.token_urlsafe(24)
        self.lock = threading.Lock()
        self.job: Job | None = None
        self.report_dir: Path | None = None
        self.walk_dir: Path | None = None
        self._status: dict | None = None
        self._status_lock = threading.Lock()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.httpd.daemon_threads = True
        self.httpd.app = self
        self.port = self.httpd.server_address[1]

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/{self.token}/"

    # lifecycle
    def serve_forever(self) -> None:
        self.httpd.serve_forever(poll_interval=0.2)

    def start_background(self) -> threading.Thread:
        t = threading.Thread(target=self.serve_forever, daemon=True)
        t.start()
        return t

    def close(self) -> None:
        if getattr(self, "_closed", False):
            return
        self._closed = True
        job = self.job
        if job is not None:
            with self.lock:
                job.stop_requested = True  # a walk must not go on to the audit
        if job is not None and job.proc.poll() is None:
            self._kill(job)
            try:
                job.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        if job is not None:
            self._cleanup(job)
        self.httpd.shutdown()
        self.httpd.server_close()

    # model status
    def statuses(self, refresh: bool = False) -> dict:
        with self._status_lock:
            if self._status is None or refresh:
                self._status = {m: self.status_fn(m) for m in MODELS}
            return self._status

    # starting a run
    def start(self, form: dict, files: list[bytes]) -> None:
        model = form.get("model")
        if model not in MODELS:
            raise BadRequest("Выберите модель: Claude, Codex, Antigravity или API.")
        cli_model = (form.get("cli_model") or "").strip()
        if cli_model and not CLI_MODEL.match(cli_model):
            raise BadRequest("Название модели в поле «Дополнительно» выглядит неверно. Оставьте поле пустым.")
        passes = THOROUGH_PASSES if form.get("thorough") in (True, "true", "1", "on") else 1
        source = form.get("source")
        tmp: Path | None = None
        images: list[Path] = []
        extra = ["--cli-model", cli_model] if cli_model else []
        if source == "proto":
            self._start_proto(form, files, model, passes, extra)
            return
        if source == "screens":
            tmp, images = self._store_uploads(files)
            args, total = ["--folder", str(images[0].parent)], len(images)
        elif source == "run":
            name = str(form.get("run") or "")
            runs = {r["name"]: r for r in list_runs(self.runs_dir)} if name and "/" not in name \
                and "\\" not in name and ".." not in name else {}
            if name not in runs:
                raise BadRequest("Выберите прогон из списка.")
            args, total, images = ["--run", str(self.runs_dir / name)], runs[name]["screens"], runs[name]["images"]
        elif source == "figma":
            url = str(form.get("url") or "").strip()
            if not is_figma_url(url):
                raise BadRequest("Вставьте ссылку на прототип Figma, она начинается с https://www.figma.com/")
            try:
                nodes = parse_nodes(str(form.get("nodes") or ""))
            except SourceError:
                raise BadRequest("Укажите номера кадров через запятую, например 1000:2000,1001:2007") from None
            if len(nodes) > MAX_FILES:
                raise BadRequest(f"Не больше {MAX_FILES} кадров за один раз.")
            args, total = ["--figma", url, "--nodes", ",".join(nodes)], len(nodes)
        else:
            raise BadRequest("Выберите, что проверяем.")
        with self.lock:
            self._busy_check(tmp)
            known = self._known()
            proc = self._popen(self._audit_cmd(args, model, passes, extra), tmp)
            self.job = Job(proc, images, total, passes, tmp)
            self.job.known = known
            self.report_dir = self.walk_dir = None
        threading.Thread(target=self._watch, args=(self.job,), daemon=True).start()

    def _audit_cmd(self, args: list[str], model: str, passes: int, extra: list[str]) -> list[str]:
        return self.runner + ["audit", *args, "--model", model, "--out", str(self.runs_dir),
                              "--thorough" if passes > 1 else "--quick", *extra]

    def _busy_check(self, tmp: Path | None) -> None:
        """Call with self.lock held."""
        if self.job is not None and self.job.phase == "running":
            if tmp is not None:
                shutil.rmtree(tmp, ignore_errors=True)
            raise BadRequest(ERR_BUSY)
        if self.job is not None:
            self._cleanup(self.job)

    def _known(self) -> set[str]:
        try:
            return {d.name for d in self.runs_dir.iterdir()}
        except OSError:
            return set()

    def _popen(self, cmd: list[str], tmp: Path | None) -> subprocess.Popen:
        env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
        try:
            return subprocess.Popen(cmd, cwd=self.root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                    env=env, start_new_session=True)
        except OSError:
            if tmp is not None:
                shutil.rmtree(tmp, ignore_errors=True)
            raise BadRequest("Не удалось запустить проверку. Перезапустите rb ui.") from None

    # prototype: rb run, then rb audit of the run it made
    def _start_proto(self, form: dict, files: list[bytes], model: str, passes: int, extra: list[str]) -> None:
        url = str(form.get("url") or "").strip()
        html = files[0] if len(files) == 1 else None
        if files and html is None:
            raise BadRequest("Для прототипа нужен один HTML файл.")
        if html is not None and (len(html) > MAX_FILE_BYTES or b"\x00" in html[:1024]):
            raise BadRequest("Файл не похож на HTML или больше 15 МБ.")
        if html is None and not is_http_url(url):
            raise BadRequest("Вставьте ссылку на прототип Figma или адрес страницы. "
                             "Она начинается с https:// или http:// и не содержит логина и пароля.")
        persona = str(form.get("persona") or "").strip()
        if not persona:
            raise BadRequest("Опишите, кто пользователь, или выберите аудиторию из списка.")
        if len(persona) > MAX_PERSONA:
            raise BadRequest(f"Описание пользователя длиннее {MAX_PERSONA} знаков. Сократите его.")
        if "\x00" in persona:
            raise BadRequest("В описании пользователя есть недопустимые символы.")
        goal = str(form.get("goal") or "").strip()
        if not goal:
            raise BadRequest("Напишите цель, например: записаться к врачу.")
        if len(goal) > MAX_GOAL or CONTROL.search(goal):
            raise BadRequest(f"Цель должна быть одной строкой не длиннее {MAX_GOAL} знаков.")
        raw = form.get("max_steps", DEFAULT_STEPS)
        try:
            steps = int(raw) if not isinstance(raw, bool) and str(raw).strip().isdigit() else -1
        except (TypeError, ValueError):
            steps = -1
        if not MAX_STEPS[0] <= steps <= MAX_STEPS[1]:
            raise BadRequest(f"Число шагов должно быть от {MAX_STEPS[0]} до {MAX_STEPS[1]}.")
        with self.lock:
            self._busy_check(None)
            tmp = Path(tempfile.mkdtemp(prefix="rb-ui-"))
            pfile = tmp / "persona.md"
            fd = os.open(pfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(persona + "\n")
            target = url
            if html is not None:
                hfile = tmp / "prototype.html"
                hfd = os.open(hfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(hfd, "wb") as fh:
                    fh.write(html)
                target = str(hfile)
            cmd = self.runner + ["run", f"--target={target}", f"--persona={pfile}", f"--goal={goal}",
                                 "--model", model, *extra, "--max-steps", str(steps), "--out", str(self.runs_dir)]
            known = self._known()
            proc = self._popen(cmd, tmp)
            job = Job(proc, [], 0, passes, tmp, kind="proto", max_steps=steps)
            job.known, job.audit_args = known, (model, passes, extra)
            self.job = job
            self.report_dir = self.walk_dir = None
        threading.Thread(target=self._watch_proto, args=(job,), daemon=True).start()

    def _new_dir(self, job: Job, line: str | None, name: str) -> Path | None:
        """The folder of `line` if it is a fresh folder in runs/ holding `name`."""
        if not line:
            return None
        p = Path(line).resolve()
        if p.name == name and p.parent.parent == self.runs_dir.resolve() and p.is_file() \
                and p.parent.name not in job.known:
            return p.parent
        return None

    def _watch_proto(self, job: Job) -> None:
        code = self._pump(job)
        walk = self._new_dir(job, job.walk_line, "report.html")
        shutil.rmtree(job.tmp, ignore_errors=True)  # the persona file is not needed any more
        job.tmp = None
        screens = []
        if walk is not None:
            try:
                job.walk_steps = len(load_run(walk).steps)
                screens = run_screens(walk)
            except (SourceError, OSError, ValueError, KeyError, TypeError):
                screens = []
        with self.lock:
            job.walk_dir = self.walk_dir = walk
            if job.stop_requested or not screens:
                job.ended = time.monotonic()
                if job.stop_requested:
                    job.phase = "stopped"
                else:
                    job.phase = "error"
                    job.message = ERR_NO_SCREENS if walk is not None or code in (0, 130) \
                        else explain_walk_failure("".join(job.stderr))
                return
            model, passes, extra = job.audit_args
            try:
                job.proc = self._popen(self._audit_cmd(["--run", str(walk)], model, passes, extra), None)
            except BadRequest as e:
                job.phase, job.message, job.ended = "error", str(e), time.monotonic()
                return
            job.stage, job.total, job.images, job.stderr = 2, len(screens), [sc.image for sc in screens], []
            job.screen = job.pass_ = 0
            job.known = self._known()
        self._watch(job)

    def _store_uploads(self, files: list[bytes]) -> tuple[Path, list[Path]]:
        if not files:
            raise BadRequest("Добавьте хотя бы один скриншот.")
        if len(files) > MAX_FILES:
            raise BadRequest(f"Не больше {MAX_FILES} скриншотов за один раз.")
        for i, data in enumerate(files, 1):
            if len(data) > MAX_FILE_BYTES:
                raise BadRequest(f"Файл {i} больше 15 МБ. Уменьшите его или выберите другой.")
            if image_kind(data) is None:
                raise BadRequest(f"Файл {i} не похож на PNG или JPEG. Подходят только картинки.")
        tmp = Path(tempfile.mkdtemp(prefix="rb-ui-"))
        folder = tmp / "Скриншоты"
        folder.mkdir()
        images = []
        try:
            for i, data in enumerate(files, 1):
                p = folder / f"экран-{i:02d}.{image_kind(data)}"
                p.write_bytes(data)
                image_size(p)
                images.append(p)
        except (ImageError, OSError):
            shutil.rmtree(tmp, ignore_errors=True)
            raise BadRequest(f"Файл {len(images) + 1} не открывается как картинка. Выберите другой.") from None
        return tmp, images

    # watching a run
    def _watch(self, job: Job) -> None:
        code = self._pump(job)
        self._finish(job, code)

    def _pump(self, job: Job) -> int:
        def read_err():
            for line in job.proc.stderr:
                job.stderr.append(line)
                del job.stderr[:-50]
        t = threading.Thread(target=read_err, daemon=True)
        t.start()
        for line in job.proc.stdout:
            line = line.rstrip("\n")
            m = PROGRESS.match(line)
            k = STEP.match(line)
            if m:
                s, total, p, passes = map(int, m.groups())
                with self.lock:
                    job.screen, job.total, job.pass_, job.passes = s, total, p, passes
            elif k:
                with self.lock:
                    job.step, job.max_steps = map(int, k.groups())
            elif line.endswith("audit.html"):
                job.report_line = line.strip()
            elif line.endswith("report.html"):
                job.walk_line = line.strip()
        code = job.proc.wait()
        t.join(timeout=2)
        return code

    def _finish(self, job: Job, code: int) -> None:
        report_dir = self._new_dir(job, job.report_line, "audit.html")
        result = None
        if report_dir is not None:
            try:
                result = summarize(report_dir)
            except (OSError, ValueError, KeyError, TypeError):
                report_dir = None
        with self.lock:
            job.ended = time.monotonic()
            job.result = result
            if result is not None and result["screens"] and result["errors"] == result["screens"]:
                job.phase, job.message = "error", (
                    "Модель не ответила ни на один экран. Проверьте, что вы вошли в аккаунт, и запустите еще раз.")
                self.report_dir = report_dir
            elif result is not None:
                job.phase = "stopped" if job.stop_requested else "done"
                self.report_dir = report_dir
            elif job.stop_requested:
                job.phase = "stopped"
            else:
                job.phase, job.message = "error", explain_failure(code, "".join(job.stderr))
        self._cleanup(job)

    def _cleanup(self, job: Job) -> None:
        if job.tmp is not None:
            shutil.rmtree(job.tmp, ignore_errors=True)
            job.tmp = None

    def _kill(self, job: Job) -> None:
        try:
            os.killpg(job.proc.pid, signal.SIGINT)  # rb audit saves a partial report on Ctrl+C
        except (ProcessLookupError, PermissionError):
            return

        def hard():
            try:
                job.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(job.proc.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
        threading.Thread(target=hard, daemon=True).start()

    def stop(self) -> None:
        with self.lock:
            job = self.job
            if job is None or job.phase != "running":
                raise BadRequest("Сейчас ничего не проверяется.")
            job.stop_requested = True
        self._kill(job)

    def state(self) -> dict:
        with self.lock:
            job = self.job
            if job is None:
                return {"phase": "idle"}
            end = job.ended or time.monotonic()
            return {"phase": job.phase, "kind": job.kind, "stage": job.stage, "step": job.step,
                    "max_steps": job.max_steps, "walk_steps": job.walk_steps,
                    "screen": job.screen, "total": job.total, "pass": job.pass_,
                    "passes": job.passes, "elapsed": round(end - job.started, 1),
                    "has_screen": (bool(job.images) and job.screen > 0) if job.stage == 2 else job.step > 0,
                    "stopping": job.stop_requested and job.phase == "running",
                    "result": job.result, "message": job.message,
                    "has_report": self.report_dir is not None, "has_walk": self.walk_dir is not None}

    def current_screen(self) -> Path | None:
        with self.lock:
            job = self.job
            if job is None:
                return None
            if job.stage == 1:
                return self._walk_screen(job)
            if not job.images or job.screen < 1:
                return None
            return job.images[min(job.screen, len(job.images)) - 1]

    def _walk_screen(self, job: Job) -> Path | None:
        """Latest step_NN.png of the walk in progress: the newest fresh run folder in runs/."""
        try:
            fresh = [d for d in self.runs_dir.iterdir()
                     if d.is_dir() and d.name not in job.known and "_audit_" not in d.name]
        except OSError:
            return None
        if not fresh:
            return None
        d = max(fresh, key=lambda x: x.name)
        shots = sorted(p for p in d.glob("step_[0-9][0-9].png") if p.is_file())
        return shots[-1] if shots else None

    def page_data(self) -> dict:
        # the page reads neither runs/ nor audiences/: it only sends a link or screenshots
        return {"seconds_per_screen": SECONDS_PER_SCREEN, "thorough_passes": THOROUGH_PASSES,
                "max_files": MAX_FILES, "max_file_mb": MAX_FILE_BYTES // (1024 * 1024),
                "seconds_per_step": SECONDS_PER_STEP,
                "steps": {"min": MAX_STEPS[0], "max": MAX_STEPS[1], "default": DEFAULT_STEPS},
                "max_goal": MAX_GOAL, "max_url": MAX_URL}


def summarize(run_dir: Path) -> dict:
    run = load_audit(run_dir)
    counts = {"critical": 0, "debt": 0, "minor": 0}
    for sa in run.screens:
        for f in sa.findings:
            if f.klass in counts:
                counts[f.klass] += 1
    return {"total": sum(counts.values()), **counts, "screens": len(run.screens),
            "errors": sum(sa.status == "error" for sa in run.screens),
            "stop_reason": run.stop_reason, "repeat": run.repeat}


def explain_failure(code: int, stderr: str) -> str:
    """Fixed Russian text for a failed run; stderr is only matched, never shown."""
    if "not found on PATH" in stderr:
        return "Модель не найдена на этом компьютере. Установите ее и войдите в аккаунт."
    if "Ни один кадр Figma" in stderr:
        return "Figma не показала ни одного кадра. Проверьте ссылку, номера кадров и доступ к прототипу по ссылке."
    if code == 2:
        return "Не удалось прочитать экраны. Проверьте файлы и попробуйте еще раз."
    return "Проверка не удалась. Попробуйте еще раз. Если ошибка повторится, запустите rb audit в терминале."


def explain_walk_failure(stderr: str) -> str:
    """Fixed Russian text for a failed `rb run`; stderr is only matched, never shown."""
    if "not found on PATH" in stderr:
        return "Модель не найдена на этом компьютере. Установите ее и войдите в аккаунт."
    return ("Не удалось пройти прототип. Проверьте, что ссылка открывается без входа в аккаунт, "
            "и попробуйте еще раз.")


def parse_multipart(ctype: str, body: bytes) -> tuple[dict, list[bytes]]:
    msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
        b"Content-Type: " + ctype.encode("latin-1") + b"\r\n\r\n" + body)
    if not msg.is_multipart():
        raise BadRequest("Не удалось прочитать форму.")
    form, files = {}, []
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        data = part.get_payload(decode=True) or b""
        if name == "files":
            files.append(data)
        elif isinstance(name, str) and len(data) < 4096:
            form[name] = data.decode("utf-8", "replace")
    return form, files


REPORT_CSP = ("default-src 'none'; img-src data:; style-src 'unsafe-inline' https://fonts.googleapis.com; "
              "font-src https://fonts.gstatic.com; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'")
PAGE_CSP = ("default-src 'none'; img-src 'self' blob: data:; style-src 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src https://fonts.gstatic.com; script-src 'unsafe-inline'; connect-src 'self'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class Handler(BaseHTTPRequestHandler):
    server_version = "rb-ui"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    @property
    def app(self) -> UIServer:
        return self.server.app

    def log_message(self, format, *args):  # quiet: URLs carry the token, bodies carry Figma links
        pass

    # helpers
    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code: int, data: dict) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _plain(self, code: int, text: str) -> None:
        self._send(code, text.encode("utf-8"), "text/plain; charset=utf-8")

    def _route(self) -> str | None:
        """Check Host, Origin and token. Return the path after the token, or None if a reply was sent."""
        port = self.app.port
        host = self.headers.get("Host", "")
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            self._plain(403, "Неверный адрес")
            return None
        origin = self.headers.get("Origin")
        if origin is not None and origin != f"http://{host}":
            self._plain(403, "Неверный источник запроса")
            return None
        site = self.headers.get("Sec-Fetch-Site")
        if site is not None and site not in ("same-origin", "none"):
            self._plain(403, "Неверный источник запроса")
            return None
        path = urlparse(self.path).path
        parts = path.split("/", 2)
        token = parts[1] if len(parts) > 1 else ""
        if not hmac.compare_digest(token.encode("utf-8"), self.app.token.encode("utf-8")):
            self._plain(404, "Не найдено")
            return None
        if len(parts) == 2:  # /<token> without a slash: relative links need the slash
            self._send(301, b"", "text/plain", {"Location": f"/{self.app.token}/"})
            return None
        return "/" + parts[2]

    def _safe(self, fn) -> None:
        try:
            fn()
        except BadRequest as e:
            self._json(400 if str(e) != ERR_BUSY else 409, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            try:
                self._json(500, {"error": ERR_INTERNAL})
            except Exception:
                pass

    # GET
    def do_GET(self):
        self._safe(self._get)

    def do_HEAD(self):
        self._safe(self._get)

    def _get(self):
        route = self._route()
        if route is None:
            return
        app = self.app
        if route == "/":
            page = render_page(app.page_data()).encode("utf-8")
            self._send(200, page, "text/html; charset=utf-8", {"Content-Security-Policy": PAGE_CSP})
        elif route == "/api/status":
            self._json(200, {"models": app.statuses()})
        elif route == "/api/state":
            self._json(200, app.state())
        elif route == "/api/screen":
            p = app.current_screen()
            if p is None or not p.is_file():
                self._plain(404, "Не найдено")
                return
            data = p.read_bytes()
            kind = image_kind(data)
            if kind is None:
                self._plain(404, "Не найдено")
                return
            self._send(200, data, "image/png" if kind == "png" else "image/jpeg")
        elif route == "/report":
            d = app.report_dir
            f = d / "audit.html" if d is not None else None
            if f is None or not f.is_file():
                self._plain(404, "Отчета пока нет")
                return
            self._send(200, f.read_bytes(), "text/html; charset=utf-8", {"Content-Security-Policy": REPORT_CSP})
        elif route == "/walk":
            d = app.walk_dir
            f = d / "report.html" if d is not None else None
            if f is None or not f.is_file():
                self._plain(404, "Отчета пока нет")
                return
            self._send(200, f.read_bytes(), "text/html; charset=utf-8", {"Content-Security-Policy": REPORT_CSP})
        else:
            self._plain(404, "Не найдено")

    # POST
    def do_POST(self):
        self._safe(self._post)

    def _post(self):
        route = self._route()
        if route is None:
            return
        ctype = self.headers.get("Content-Type", "")
        is_json = ctype.split(";")[0].strip().lower() == "application/json"
        is_multi = ctype.split(";")[0].strip().lower() == "multipart/form-data"
        if not (is_json or is_multi):
            self._json(415, {"error": "Неверный формат запроса."})
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._json(411, {"error": "Неверный формат запроса."})
            return
        if length < 0 or length > (MAX_BODY if is_multi else MAX_JSON):
            self.close_connection = True
            self._json(413, {"error": f"Слишком много данных. Не больше {MAX_FILES} файлов по 15 МБ."})
            return
        body = self.rfile.read(length)
        if is_json:
            try:
                form, files = json.loads(body or b"{}"), []
            except ValueError:
                raise BadRequest("Неверный формат запроса.") from None
            if not isinstance(form, dict):
                raise BadRequest("Неверный формат запроса.")
        else:
            form, files = parse_multipart(ctype, body)
        app = self.app
        if route == "/api/start":
            app.start(form, files)
            self._json(200, app.state())
        elif route == "/api/stop":
            app.stop()
            self._json(200, app.state())
        elif route == "/api/status":
            self._json(200, {"models": app.statuses(refresh=True)})
        elif route == "/api/quit":
            self._json(200, {"ok": True})
            threading.Thread(target=app.close, daemon=True).start()
        else:
            self._plain(404, "Не найдено")
