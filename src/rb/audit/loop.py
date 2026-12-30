import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from rb.adapters.base import Adapter, AdapterError
from rb.audit import checklist
from rb.audit.consensus import consensus
from rb.audit.prompt import build_audit_prompt
from rb.audit.schema import AUDIT_SCHEMA, AuditResponseError, parse_audit
from rb.audit.types import AuditRun, Screen, ScreenAudit
from rb.heuristics.catalog import CATALOG_VERSION, load_catalog
from rb.imgsize import ImageError, image_size
from rb.loop import MAX_ERRORS
from rb.prompt import _ADDRESS

PROMPTS = {
    "v1": (build_audit_prompt, AUDIT_SCHEMA, parse_audit),
    checklist.PROMPT_VERSION: (checklist.build_checklist_prompt, checklist.CHECKLIST_SCHEMA,
                               checklist.parse_checklist),
    checklist.PROMPT_VERSION_2: (checklist.build_checklist2_prompt, checklist.CHECKLIST2_SCHEMA,
                                 checklist.parse_checklist2),
    checklist.PROMPT_VERSION_3: (checklist.build_checklist3_prompt, checklist.CHECKLIST2_SCHEMA,
                                 checklist.parse_checklist2),
    checklist.PROMPT_VERSION_4: (checklist.build_checklist4_prompt, checklist.CHECKLIST2_SCHEMA,
                                 checklist.parse_checklist2),
    checklist.PROMPT_VERSION_5: (checklist.build_checklist5_prompt, checklist.CHECKLIST2_SCHEMA,
                                 checklist.parse_checklist2),
    checklist.PROMPT_VERSION_6: (checklist.build_checklist6_prompt, checklist.CHECKLIST2_SCHEMA,
                                 checklist.parse_checklist2),
}
DEFAULT_PROMPT = "checklist-6"

RETRY_NOTE = "\n\nПредыдущий ответ не подошёл по формату. Ответь только JSON-объектом в требуемом формате, без пояснений."


def _scrub(text: str) -> str:
    return _ADDRESS.sub("<адрес>", text.replace(str(Path.home()), "~"))


def _audit_one(adapter: Adapter, screen: Screen, prompt_version: str = DEFAULT_PROMPT) -> ScreenAudit:
    build, schema, parse = PROMPTS[prompt_version]
    try:
        size = image_size(screen.image)
    except ImageError as e:
        return ScreenAudit(screen, [], "error", _scrub(str(e)))
    prompt = build(screen.label, size)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            # the model sees only a neutral path, not the local folder layout
            shown = Path(tmp) / f"screen{screen.image.suffix.lower()}"
            shutil.copyfile(screen.image, shown)
            try:
                findings = parse(adapter.ask(prompt, shown, schema), size)
            except AuditResponseError:
                findings = parse(adapter.ask(prompt + RETRY_NOTE, shown, schema), size)
    except AuditResponseError:
        return ScreenAudit(screen, [], "error", "Модель дважды ответила в неверном формате")
    except (AdapterError, OSError) as e:
        return ScreenAudit(screen, [], "error", _scrub(str(e)))
    return ScreenAudit(screen, findings, "ok")


def _audit_screen(adapter: Adapter, screen: Screen, prompt_version: str, repeat: int,
                  on_pass=lambda p: None) -> ScreenAudit:
    if repeat <= 1:
        on_pass(1)
        return _audit_one(adapter, screen, prompt_version)
    results = []
    for p in range(1, repeat + 1):
        on_pass(p)
        results.append(_audit_one(adapter, screen, prompt_version))
    ok = [r.findings for r in results if r.status == "ok"]
    if len(ok) * 2 <= repeat:  # no majority of answers to agree on
        return next(r for r in results if r.status == "error")
    class_for = checklist.class_for if prompt_version.startswith("checklist") else None
    return ScreenAudit(screen, consensus(ok, [r.id for r in load_catalog()], class_for), "ok", samples=ok)


def audit_screens(
    adapter: Adapter, screens: list[Screen], source: str, out_dir: Path | None = None,
    prompt_version: str = DEFAULT_PROMPT, repeat: int = 1, on_progress=None,
) -> AuditRun:
    """on_progress(screen, total, pass_, passes) is called before each model call, numbers start at 1."""
    adapter.check()
    run = AuditRun(
        model=adapter.name,
        cli_model=getattr(adapter, "model", None),
        cli_version=adapter.version(),
        source=source,
        catalog_version=CATALOG_VERSION,
        started=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        stop_reason="done",
        prompt_version=prompt_version,
        repeat=repeat,
    )
    consecutive_errors = 0
    try:
        for i, screen in enumerate(screens, 1):
            def on_pass(p, i=i):
                if on_progress is not None:
                    on_progress(i, len(screens), p, max(repeat, 1))
            result = _audit_screen(adapter, screen, prompt_version, repeat, on_pass)
            run.screens.append(result)
            if result.status == "error":
                consecutive_errors += 1
                if consecutive_errors >= MAX_ERRORS:
                    run.stop_reason = "errors"
                    break
            else:
                consecutive_errors = 0
    except KeyboardInterrupt:
        run.stop_reason = "interrupted"
    except Exception as e:
        run.stop_reason = "crashed"
        e.partial_run = run
        raise
    return run
