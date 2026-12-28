from datetime import datetime, timezone
from pathlib import Path

from rb.adapters.base import Adapter, AdapterError
from rb.eye.base import Eye, EyeError
from rb.prompt import build_prompt
from rb.schema import RESPONSE_SCHEMA, ResponseError, parse_response
from rb.types import Action, Run, StepRecord

MAX_ERRORS = 3
RETRY_NOTE = "\n\nYour previous answer was not valid JSON for this format. Answer with the JSON object only."


def _ask(adapter: Adapter, prompt: str, shot: Path):
    try:
        return parse_response(adapter.ask(prompt, shot, RESPONSE_SCHEMA))
    except ResponseError:
        return parse_response(adapter.ask(prompt + RETRY_NOTE, shot, RESPONSE_SCHEMA))


def run_session(
    eye: Eye,
    adapter: Adapter,
    persona: str,
    goal: str,
    target: str,
    mode: str,
    out_dir: Path,
    max_steps: int = 15,
    on_progress=None,
) -> Run:
    """on_progress(step, max_steps) is called before each step, numbers start at 1."""
    adapter.check()
    out_dir = Path(out_dir)
    run = Run(
        model=adapter.name,
        cli_version=adapter.version(),
        mode=mode,
        persona=persona,
        goal=goal,
        target=target,
        started=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    run.stop_reason = "max_steps"
    try:
        eye.start(target)
        consecutive_errors = 0
        for i in range(max_steps):
            if on_progress is not None:
                on_progress(i + 1, max_steps)
            try:
                obs = eye.observe(out_dir / f"step_{i:02d}.png")
            except EyeError:
                run.stop_reason = "eye_error"
                break
            prompt = build_prompt(
                persona, goal, run.steps, obs.candidates, mode, getattr(eye, "viewport", None)
            )
            step = StepRecord(
                index=i, action=Action("stop"), comment="", note_type="note",
                screenshot=obs.screenshot, candidate_count=len(obs.candidates),
                status="error",
            )
            try:
                resp = _ask(adapter, prompt, obs.screenshot)
                step.action, step.comment, step.note_type = resp.action, resp.comment, resp.note_type
                changed = eye.act(resp.action)
                if resp.action.type == "stop":
                    step.status = "ok"
                elif not changed and resp.action.type != "open":
                    step.status = "no_reaction"
                else:
                    step.status = "ok"
            except (ResponseError, AdapterError, EyeError) as e:
                step.status = "error"
                step.error = str(e)
            run.steps.append(step)
            if step.status == "error":
                consecutive_errors += 1
                if consecutive_errors >= MAX_ERRORS:
                    run.stop_reason = "errors"
                    break
                continue
            consecutive_errors = 0
            if step.action.type == "stop":
                run.stop_reason = "stop"
                break
    except KeyboardInterrupt:
        run.stop_reason = "interrupted"
    except Exception as e:
        e.partial_run = run
        raise
    finally:
        run.cli_model = getattr(adapter, "model", None) or getattr(adapter, "last_model_seen", None)
        eye.close()
    return run
