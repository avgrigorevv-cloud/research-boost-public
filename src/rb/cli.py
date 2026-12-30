import argparse
import hashlib
import sys
from datetime import datetime
import shutil
from pathlib import Path
from urllib.parse import urlparse

from rb.adapters.base import Adapter, AdapterUnavailable
from rb.adapters.claude import ClaudeAdapter
from rb.adapters.agy import AgyAdapter
from rb.adapters.api import ApiAdapter
from rb.adapters.codex import CodexAdapter
from rb.eye.figma import FigmaEye
from rb.eye.html import HtmlEye
from rb.audit.figma_frames import figma_screens, parse_nodes
from rb.audit.loop import DEFAULT_PROMPT, PROMPTS, audit_screens
from rb.audit.compare import render_audit_comparison
from rb.audit.report import write_audit
from rb.audit.store import load_audit
from rb.audit.sources import SourceError, folder_screens, html_screens, run_screens
from rb.loop import run_session
from rb.compare import render_comparison
from rb.report import load_run, save_run, write_report

MODELS = ("codex", "claude", "agy", "api")


def make_adapter(name: str, cli_model: str | None = None) -> Adapter:
    if name == "codex":
        return CodexAdapter(model=cli_model)
    if name == "api":
        return ApiAdapter(model=cli_model)
    if name == "agy":
        return AgyAdapter(model=cli_model)
    return ClaudeAdapter(model=cli_model)


def detect_mode(target: str) -> str:
    return "figma" if "figma.com" in target else "html"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rb")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run one UX session")
    run.add_argument("--target", required=True, help="HTML file path or URL")
    run.add_argument("--persona", required=True, help="path to a persona text file")
    run.add_argument("--goal", required=True)
    run.add_argument("--model", required=True, choices=MODELS)
    run.add_argument("--max-steps", type=int, default=15)
    run.add_argument("--out", default="runs")
    run.add_argument("--cli-model", default=None)
    cmp_ = sub.add_parser("compare", help="compare several runs of one target")
    cmp_.add_argument("dirs", nargs="+", help="run directories")
    cmp_.add_argument("--out", default="comparison.html")
    acmp = sub.add_parser("audit-compare", help="compare audits of several models")
    acmp.add_argument("dirs", nargs="+", help="audit directories with audit.json")
    acmp.add_argument("--out", default="audit_comparison.html")
    aud = sub.add_parser("audit", help="check screens against usability heuristics")
    src = aud.add_mutually_exclusive_group(required=True)
    src.add_argument("--run", help="run directory with run.json")
    src.add_argument("--folder", help="folder with PNG/JPEG screens")
    src.add_argument("--figma", help="Figma prototype link; frames come from --nodes")
    src.add_argument("--html", help="HTML file or page address: screenshots are taken, up to 4 screens while scrolling down")
    aud.add_argument("--nodes", default=None, help="Figma frame ids, e.g. 1000:2000,1001:2007")
    aud.add_argument("--model", required=True, choices=MODELS)
    aud.add_argument("--cli-model", default=None)
    aud.add_argument("--out", default="runs")
    aud.add_argument("--prompt", default=DEFAULT_PROMPT, choices=sorted(PROMPTS),
                     help="prompt version: free search (v1) or rule-by-rule checklist")
    rep = aud.add_mutually_exclusive_group()
    rep.add_argument("--repeat", type=int, default=None,
                     help="ask the model N times per screen and keep the majority findings (N times the cost)")
    rep.add_argument("--thorough", action="store_true",
                     help="thorough check: same as --repeat 3, no question asked")
    rep.add_argument("--quick", action="store_true",
                     help="single pass, no question asked")
    fb = sub.add_parser("feedback", help="merge designers' answer files into a CSV table")
    fb.add_argument("folder", help="folder with the answer files saved from audit.html")
    fb.add_argument("--out", default="feedback.csv", help="CSV file to write, default feedback.csv")
    ui = sub.add_parser("ui", help="open a local page to run audits without a terminal")
    ui.add_argument("--port", type=int, default=0, help="port on 127.0.0.1, default: any free port")
    ui.add_argument("--no-open", action="store_true", help="do not open the browser")
    return parser


def _figma_source(url: str, nodes: list[str]) -> str:
    key = urlparse(url).path + "|" + ",".join(nodes)
    return f"Figma: {len(nodes)} кадров, {hashlib.sha256(key.encode('utf-8')).hexdigest()[:8]}"


def _localize_images(run, out_dir: Path) -> None:
    for sa in run.screens:
        if sa.screen.image.parent.resolve() == out_dir.resolve():
            continue  # already in out_dir (Figma frames), nothing to copy
        dest = out_dir / f"{sa.screen.id}{sa.screen.image.suffix.lower()}"
        try:
            shutil.copyfile(sa.screen.image, dest)
        except OSError as e:
            print(f"не удалось скопировать скриншот {sa.screen.id}: {e.strerror or e}", file=sys.stderr)
            continue
        sa.screen.image = dest


THOROUGH_REPEAT = 3
THOROUGH_QUESTION = (
    f"Нужна дотошная проверка? Каждый экран проверяется {THOROUGH_REPEAT} раза, в отчёт попадают находки, "
    f"которые нашло большинство проверок. Результат стабильнее, но втрое дольше и втрое больше "
    f"расходует подписку. Включить? [y/N]: "
)


def choose_repeat(a: argparse.Namespace, ask=input, interactive: bool | None = None) -> int:
    """Number of passes per screen: explicit flag wins, otherwise ask a person, otherwise one pass."""
    if a.repeat is not None:
        return a.repeat
    if a.thorough:
        return THOROUGH_REPEAT
    if a.quick:
        return 1
    if interactive is None:
        interactive = sys.stdin.isatty() and sys.stdout.isatty()
    if not interactive:
        return 1
    try:
        answer = ask(THOROUGH_QUESTION).strip().lower()
    except EOFError:
        return 1
    return THOROUGH_REPEAT if answer in ("y", "yes", "д", "да") else 1


def print_progress(screen: int, total: int, pass_: int, passes: int) -> None:
    """Machine-readable progress line for `rb ui`; the format is parsed by rb.ui.server."""
    print(f"[progress] screen {screen}/{total} pass {pass_}/{passes}", flush=True)


def print_step_progress(step: int, max_steps: int) -> None:
    """Machine-readable progress line of `rb run` for `rb ui`; parsed by rb.ui.server."""
    print(f"[progress] step {step}/{max_steps}", flush=True)


def cmd_audit(a: argparse.Namespace) -> int:
    adapter = make_adapter(a.model, a.cli_model)
    try:
        adapter.check()
    except AdapterUnavailable as e:
        print(e, file=sys.stderr)
        return 1
    if a.repeat is not None and a.repeat < 1:
        print("--repeat должен быть не меньше 1", file=sys.stderr)
        return 2
    if a.nodes is not None and not a.figma:
        print("--nodes используется только вместе с --figma", file=sys.stderr)
        return 2
    a.repeat = choose_repeat(a)
    now = datetime.now()
    out_dir = Path(a.out) / f"{now:%Y-%m-%d}_audit_{a.model}_{now:%H-%M-%S}"
    try:
        if a.run:
            path = Path(a.run).resolve()
            screens, source = run_screens(path), f"прогон {path.name}"
        elif a.folder:
            path = Path(a.folder).resolve()
            screens, source = folder_screens(path), f"папка {path.name}"
        elif a.html:
            path = out_dir
            screens = html_screens(a.html, out_dir)
            host = urlparse(a.html).netloc or Path(a.html).name
            source = f"HTML: {host}"
        else:
            path = out_dir
            nodes = parse_nodes(a.nodes)
            screens = figma_screens(a.figma, nodes, out_dir)
            source = _figma_source(a.figma, nodes)
    except SourceError as e:
        print(e, file=sys.stderr)
        return 2
    except OSError as e:
        print(f"не удалось прочитать источник {path}: {e.strerror or e}", file=sys.stderr)
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        run = audit_screens(adapter, screens, source, out_dir, prompt_version=a.prompt, repeat=a.repeat,
                           on_progress=print_progress)
    except Exception as e:
        print(f"проверка остановлена из-за ошибки: {e}", file=sys.stderr)
        run = getattr(e, "partial_run", None)
        if run is None:
            return 1
        run.stop_reason = "crashed"
        _localize_images(run, out_dir)
        print(write_audit(run, out_dir).resolve())
        return 1
    _localize_images(run, out_dir)
    report = write_audit(run, out_dir)
    print(report.resolve())
    bad = sum(s.status == "error" for s in run.screens)
    print(f"экранов: {len(run.screens)}, с ошибкой: {bad}, причина остановки: {run.stop_reason}")
    return 130 if run.stop_reason == "interrupted" else 0


def cmd_compare(a: argparse.Namespace) -> int:
    out = Path(a.out)
    try:
        runs = [load_run(Path(d)) for d in a.dirs]
        page = render_comparison(runs, base_dir=out.parent)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    except (OSError, KeyError, TypeError) as e:
        print(f"не удалось прочитать прогон: {e}", file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(out.resolve())
    return 0


def cmd_audit_compare(a: argparse.Namespace) -> int:
    out = Path(a.out)
    try:
        runs = [load_audit(Path(d)) for d in a.dirs]
        page = render_audit_comparison(runs, base_dir=out.parent)
    except ValueError as e:  # includes bad JSON
        print(e if type(e) is ValueError else f"не удалось прочитать аудит: {e}", file=sys.stderr)
        return 2
    except (OSError, KeyError, TypeError) as e:
        print(f"не удалось прочитать аудит: {e}", file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(out.resolve())
    return 0


def cmd_run(a: argparse.Namespace) -> int:
    adapter = make_adapter(a.model, a.cli_model)
    try:
        adapter.check()
    except AdapterUnavailable as e:
        print(e, file=sys.stderr)
        return 1
    mode = detect_mode(a.target)
    if not a.target.startswith(("http://", "https://", "file://", "data:")) and not Path(a.target).is_file():
        print(f"файл прототипа не найден: {a.target}", file=sys.stderr)
        return 2
    try:
        persona = Path(a.persona).read_text(encoding="utf-8").strip()
    except OSError as e:
        print(f"не удалось прочитать файл персоны {a.persona}: {e.strerror or e}", file=sys.stderr)
        return 2
    now = datetime.now()
    out_dir = Path(a.out) / f"{now:%Y-%m-%d}_{a.model}_{now:%H-%M-%S}"
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        eye = FigmaEye() if mode == "figma" else HtmlEye()
        run = run_session(eye, adapter, persona, a.goal, a.target, mode, out_dir, a.max_steps,
                              on_progress=print_step_progress)
    except Exception as e:
        run = getattr(e, "partial_run", None)
        print(f"прогон остановлен из-за ошибки: {e}", file=sys.stderr)
        if run is None:
            return 1
        run.stop_reason = "crashed"
        save_run(run, out_dir)
        print(write_report(run, out_dir).resolve())
        return 1
    save_run(run, out_dir)
    report = write_report(run, out_dir)
    print(report.resolve())
    print(f"шагов: {len(run.steps)}, причина остановки: {run.stop_reason}")
    return 130 if run.stop_reason == "interrupted" else 0


def cmd_ui(a: argparse.Namespace) -> int:
    import webbrowser

    from rb.ui.server import UIServer
    try:
        server = UIServer(Path.cwd(), port=a.port)
    except OSError as e:
        print(f"не удалось открыть порт: {e.strerror or e}", file=sys.stderr)
        return 1
    print(f"Research Boost открыт по адресу {server.url}")
    print("Сервер слушает только этот компьютер. Чтобы закрыть, нажмите Ctrl+C.", flush=True)
    if not a.no_open:
        webbrowser.open(server.url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.close()
    return 0


def cmd_feedback(a) -> int:
    from rb.feedback import build_tables, load_answers, write_csv
    exports, msgs = load_answers(Path(a.folder))
    for m in msgs:
        print(m, file=sys.stderr)
    if not exports:
        print("Нет файлов ответов в папке " + a.folder, file=sys.stderr)
        return 1
    tables = build_tables(exports)
    paths = write_csv(tables, Path(a.out))
    print(f"Файлов ответов: {len(exports)}, отчетов: {len(tables)}. Таблица: " + ", ".join(str(p) for p in paths))
    return 0


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    if a.command == "run":
        return cmd_run(a)
    if a.command == "compare":
        return cmd_compare(a)
    if a.command == "audit-compare":
        return cmd_audit_compare(a)
    if a.command == "audit":
        return cmd_audit(a)
    if a.command == "feedback":
        return cmd_feedback(a)
    if a.command == "ui":
        return cmd_ui(a)
    return 2


if __name__ == "__main__":
    sys.exit(main())
