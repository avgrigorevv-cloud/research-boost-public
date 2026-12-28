import json
import re
from pathlib import Path

import pytest

from rb.eye.html import HtmlEye
from rb.loop import run_session
from rb.prompt import build_prompt
from rb.types import Candidate
from tests.fakes import FakeAdapter

SHOP = str(Path(__file__).parent / "fixtures" / "shop.html")
EMPTY = "data:text/html,<html><body><p>nothing here</p></body></html>"


def reply(action, target=None, text=None, comment="ok", note_type="note"):
    return json.dumps(
        {"action": action, "target": target, "text": text, "comment": comment, "note_type": note_type}
    )


def run(adapter, tmp_path, target=SHOP, max_steps=15, eye=None):
    return run_session(
        eye or HtmlEye(), adapter, "Anna, 30", "buy shoes", target, "html", tmp_path, max_steps
    )


def test_runs_until_stop(tmp_path):
    a = FakeAdapter([reply("click", "c1"), reply("stop")])
    r = run(a, tmp_path)
    assert [s.action.type for s in r.steps] == ["click", "stop"]
    assert r.stop_reason == "stop"
    assert [s.status for s in r.steps] == ["ok", "ok"]
    assert r.steps[0].candidate_count == 2
    assert (tmp_path / "step_00.png").exists() and (tmp_path / "step_01.png").exists()
    assert r.model == "fake" and r.cli_version == "fake-0" and r.mode == "html"
    assert r.persona == "Anna, 30" and r.goal == "buy shoes" and r.target == SHOP and r.started


def test_stops_at_max_steps(tmp_path):
    a = FakeAdapter([reply("scroll")] * 3)
    r = run(a, tmp_path, max_steps=3)
    assert len(r.steps) == 3
    assert r.stop_reason == "max_steps"


def test_progress_callback_reports_each_step(tmp_path):
    seen = []
    a = FakeAdapter([reply("scroll")] * 3)
    run_session(HtmlEye(), a, "Anna", "g", SHOP, "html", tmp_path, 3, on_progress=lambda *x: seen.append(x))
    assert seen == [(1, 3), (2, 3), (3, 3)]


def test_invalid_json_retries_once_then_error(tmp_path):
    a = FakeAdapter(["garbage", "still garbage", reply("stop")])
    r = run(a, tmp_path)
    assert [s.status for s in r.steps] == ["error", "ok"]
    assert r.steps[0].error and r.steps[0].comment == ""
    assert r.steps[0].screenshot.exists()
    assert r.stop_reason == "stop"
    assert len(a.calls) == 3


def test_invalid_then_valid_json_is_ok(tmp_path):
    a = FakeAdapter(["garbage", reply("stop", comment="fine")])
    r = run(a, tmp_path)
    assert r.steps[0].status == "ok" and r.steps[0].comment == "fine"
    assert "not valid JSON" in a.calls[1][0]


def test_unknown_candidate_is_error_step(tmp_path):
    a = FakeAdapter([reply("click", "c99"), reply("stop")])
    r = run(a, tmp_path)
    assert r.steps[0].status == "error" and "c99" in r.steps[0].error
    assert r.stop_reason == "stop"


def test_dead_click_marked_no_reaction(tmp_path):
    a = FakeAdapter([reply("click_text", text="магазин"), reply("stop")])
    r = run(a, tmp_path)
    assert r.steps[0].status == "no_reaction"


def test_three_consecutive_errors_stop_run(tmp_path):
    a = FakeAdapter([reply("click", "c99")] * 5)
    r = run(a, tmp_path)
    assert len(r.steps) == 3
    assert r.stop_reason == "errors"


def test_prompt_has_no_html_source_or_url(tmp_path):
    a = FakeAdapter([reply("stop")])
    run(a, tmp_path)
    prompt = a.calls[0][0]
    assert "<" not in prompt and ">" not in prompt
    assert "file://" not in prompt and "shop.html" not in prompt
    assert "c1: Продолжить (button)" in prompt
    assert "Anna, 30" in prompt and "buy shoes" in prompt


def test_prompt_works_with_empty_candidates():
    p = build_prompt("p", "g", [], [])
    assert "no clickable elements" in p
    assert "JSON only" in p


def test_prompt_includes_history(tmp_path):
    a = FakeAdapter([reply("click", "c1", comment="big button"), reply("stop")])
    run(a, tmp_path)
    assert "big button" in a.calls[1][0]


def test_empty_page_session(tmp_path):
    a = FakeAdapter([reply("stop")])
    r = run(a, tmp_path, target=EMPTY)
    assert r.steps[0].candidate_count == 0
    assert "no clickable elements" in a.calls[0][0]


def test_eye_closed_when_adapter_raises(tmp_path):
    class Boom(FakeAdapter):
        def ask(self, *args):
            raise RuntimeError("boom")

    closed = []
    eye = HtmlEye()
    orig = eye.close
    eye.close = lambda: (closed.append(1), orig())
    with pytest.raises(RuntimeError):
        run(Boom([]), tmp_path, eye=eye)
    assert closed


def test_observe_error_stops_with_eye_error_and_keeps_steps(tmp_path):
    from pathlib import Path as P
    from rb.eye.base import EyeError
    from rb.types import Observation

    class FlakyEye:
        def __init__(self):
            self.n = 0
            self.closed = False

        def start(self, target): pass

        def observe(self, shot_path):
            self.n += 1
            if self.n == 2:
                raise EyeError("context destroyed")
            return Observation(screenshot=P(shot_path), candidates=[], url="x")

        def act(self, action): return True

        def close(self): self.closed = True

    eye = FlakyEye()
    r = run(FakeAdapter([reply("scroll"), reply("stop")]), tmp_path, eye=eye)
    assert len(r.steps) == 1
    assert r.stop_reason == "eye_error"
    assert eye.closed


def test_start_failure_still_closes_eye(tmp_path):
    class BadStart:
        closed = False
        def start(self, target): raise RuntimeError("no browser")
        def close(self): self.closed = True

    eye = BadStart()
    with pytest.raises(RuntimeError):
        run(FakeAdapter([]), tmp_path, eye=eye)
    assert eye.closed


def test_keyboard_interrupt_returns_partial_run(tmp_path):
    class Stop(FakeAdapter):
        def ask(self, *args):
            if self.calls:
                raise KeyboardInterrupt
            return super().ask(*args)

    r = run(Stop([reply("scroll")]), tmp_path)
    assert r.stop_reason == "interrupted"
    assert len(r.steps) == 1


def test_unexpected_exception_carries_partial_run(tmp_path):
    class Boom(FakeAdapter):
        def ask(self, *args):
            if self.calls:
                raise RuntimeError("boom")
            return super().ask(*args)

    with pytest.raises(RuntimeError) as e:
        run(Boom([reply("scroll")]), tmp_path)
    assert len(e.value.partial_run.steps) == 1


def test_cli_model_recorded_from_adapter_or_last_seen(tmp_path):
    a = FakeAdapter([reply("stop")])
    a.model = "gpt-x"
    assert run(a, tmp_path).cli_model == "gpt-x"
    b = FakeAdapter([reply("stop")])
    b.model = None
    b.last_model_seen = "claude-seen"
    assert run(b, tmp_path).cli_model == "claude-seen"
    assert run(FakeAdapter([reply("stop")]), tmp_path).cli_model is None


def test_history_describes_action_rejected_by_eye(tmp_path):
    a = FakeAdapter([reply("click_text", text="Нет такого"), reply("stop")])
    run(a, tmp_path)
    second = a.calls[1][0]
    assert 'click_text "Нет такого" (не удалось выполнить:' in second
    assert "no valid action" not in second


def test_history_keeps_wording_for_parse_failure(tmp_path):
    a = FakeAdapter(["junk", "junk", reply("stop")])
    run(a, tmp_path)
    assert "no valid action (error)" in a.calls[2][0]


def test_loop_passes_mode_and_viewport_to_prompt(tmp_path):
    a = FakeAdapter([reply("stop")])
    run_session(HtmlEye(), a, "Anna, 30", "buy shoes", SHOP, "figma", tmp_path, 3)
    prompt = a.calls[0][0]
    assert "390" in prompt and "844" in prompt  # HtmlEye viewport
    assert "click_text" not in prompt
