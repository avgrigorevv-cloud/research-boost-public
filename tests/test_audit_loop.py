import json
import struct
import zlib

import pytest

from rb.adapters.base import AdapterError
from rb.audit.loop import audit_screens
from rb.audit.types import Screen
from rb.heuristics.catalog import CATALOG_VERSION, rule_ids
from tests.fakes import FakeAdapter, checklist_answer

RID = sorted(rule_ids())[0]
GOOD = checklist_answer(RID)
BAD = "не json"


def _png(w=100, h=80):
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    chunk = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))
    return b"\x89PNG\r\n\x1a\n" + chunk


def _screens(tmp_path, n):
    out = []
    for i in range(n):
        p = tmp_path / f"s{i}.png"
        p.write_bytes(_png())
        out.append(Screen(f"s{i}", f"Экран {i}", p))
    return out


class ErrAdapter(FakeAdapter):
    """Responses may be exception instances, which are raised."""
    def ask(self, prompt, image, schema):
        r = self.responses[0]
        if isinstance(r, BaseException):
            self.responses.pop(0)
            self.calls.append((prompt, image, schema))
            raise r
        return super().ask(prompt, image, schema)


def test_default_prompt_is_a_checklist_and_v1_still_works(tmp_path):
    from rb.audit.loop import DEFAULT_PROMPT
    assert DEFAULT_PROMPT.startswith("checklist")
    v1 = json.dumps({"findings": [{"rule_id": RID, "score": 3, "class": "debt", "problem": "p", "fix": "f"}]})
    run = audit_screens(FakeAdapter([v1]), _screens(tmp_path, 1), "src", prompt_version="v1")
    assert run.prompt_version == "v1" and len(run.screens[0].findings) == 1


def test_audits_every_screen(tmp_path):
    a = FakeAdapter([GOOD, GOOD])
    run = audit_screens(a, _screens(tmp_path, 2), "src")
    assert len(a.calls) == 2
    assert [s.status for s in run.screens] == ["ok", "ok"]
    assert len(run.screens[0].findings) == 1
    assert run.stop_reason == "done"


def test_invalid_then_valid_response_retries_once(tmp_path):
    a = FakeAdapter([BAD, GOOD])
    run = audit_screens(a, _screens(tmp_path, 1), "src")
    assert len(a.calls) == 2
    assert a.calls[1][0].startswith(a.calls[0][0]) and a.calls[1][0] != a.calls[0][0]
    assert run.screens[0].status == "ok"


def test_two_invalid_responses_make_error_screen_and_run_continues(tmp_path):
    a = FakeAdapter([BAD, BAD, GOOD])
    run = audit_screens(a, _screens(tmp_path, 2), "src")
    assert len(a.calls) == 3
    assert run.screens[0].status == "error" and run.screens[0].error
    assert run.screens[1].status == "ok"
    assert run.stop_reason == "done"


def test_adapter_error_makes_error_screen(tmp_path):
    a = ErrAdapter([AdapterError("сбой"), GOOD])
    run = audit_screens(a, _screens(tmp_path, 2), "src")
    assert len(a.calls) == 2
    assert run.screens[0].status == "error" and "сбой" in run.screens[0].error
    assert run.screens[1].status == "ok"


def test_three_consecutive_errors_stop_run(tmp_path):
    a = ErrAdapter([AdapterError("x")] * 3)
    run = audit_screens(a, _screens(tmp_path, 5), "src")
    assert run.stop_reason == "errors"
    assert len(run.screens) == 3


def test_error_counter_resets_after_success(tmp_path):
    a = ErrAdapter([AdapterError("x"), AdapterError("x"), GOOD, AdapterError("x"), AdapterError("x"), GOOD])
    run = audit_screens(a, _screens(tmp_path, 6), "src")
    assert run.stop_reason == "done"
    assert len(run.screens) == 6


def test_bad_image_gives_error_screen_without_model_call(tmp_path):
    s = _screens(tmp_path, 1)
    s[0].image.write_bytes(b"junk")
    a = FakeAdapter([])
    run = audit_screens(a, s, "src")
    assert a.calls == [] and run.screens[0].status == "error"


def test_run_fields_filled(tmp_path):
    a = FakeAdapter([GOOD])
    a.model = "m-1"
    run = audit_screens(a, _screens(tmp_path, 1), "figma:abc")
    assert (run.model, run.cli_model, run.cli_version) == ("fake", "m-1", "fake-0")
    assert run.source == "figma:abc" and run.catalog_version == CATALOG_VERSION
    assert run.started


def test_keyboard_interrupt_returns_partial_run(tmp_path):
    a = ErrAdapter([GOOD, KeyboardInterrupt()])
    run = audit_screens(a, _screens(tmp_path, 3), "src")
    assert run.stop_reason == "interrupted"
    assert len(run.screens) == 1


def test_unexpected_exception_attaches_partial_run(tmp_path):
    class Crash(FakeAdapter):
        def ask(self, prompt, image, schema):
            if self.calls:
                raise RuntimeError("boom")
            self.calls.append(1)
            return GOOD

    with pytest.raises(RuntimeError) as e:
        audit_screens(Crash([]), _screens(tmp_path, 3), "src")
    run = e.value.partial_run
    assert len(run.screens) == 1 and run.stop_reason == "crashed"


def test_model_gets_neutral_copy_of_image(tmp_path):
    screens = _screens(tmp_path, 1)
    seen = []

    class Spy(FakeAdapter):
        def ask(self, prompt, image, schema):
            seen.append((image, image.is_file()))
            return super().ask(prompt, image, schema)

    audit_screens(Spy([BAD, GOOD]), screens, "s")
    assert len(seen) == 2
    for image, readable in seen:
        assert readable and image.name == "screen.png"
        assert tmp_path not in image.parents
    assert screens[0].image == tmp_path / "s0.png"


def test_error_text_is_scrubbed(tmp_path):
    from pathlib import Path
    msg = f"упало в {Path.home()}/x по https://figma.com/proto/KEY?a=1 конец"
    run = audit_screens(ErrAdapter([AdapterError(msg)]), _screens(tmp_path, 1), "s")
    err = run.screens[0].error
    assert str(Path.home()) not in err and "figma.com" not in err
    assert "~/x" in err and "<адрес>" in err


def _checklist(**issues):
    from rb.heuristics.catalog import load_catalog
    vs = []
    for r in load_catalog():
        if r.id in issues:
            vs.append({"rule_id": r.id, "verdict": "issue", "score": issues[r.id], "element": "e",
                       "problem": "p", "fix": "f", "box": {"x": 1, "y": 1, "w": 10, "h": 10}})
        else:
            vs.append({"rule_id": r.id, "verdict": "ok"})
    return json.dumps({"verdicts": vs})


def test_checklist_prompt_version_is_used_and_recorded(tmp_path):
    a = FakeAdapter([_checklist(N1=4)])
    run = audit_screens(a, _screens(tmp_path, 1), "src", prompt_version="checklist-1")
    assert "verdicts" in json.dumps(a.calls[0][2]) and "чек-листу" in a.calls[0][0]
    assert run.prompt_version == "checklist-1" and run.repeat == 1
    (f,) = run.screens[0].findings
    assert (f.rule_id, f.score, f.klass) == ("N1", 4, "debt")


def test_repeat_asks_n_times_and_keeps_majority(tmp_path):
    a = FakeAdapter([_checklist(N1=2, N2=3), _checklist(N1=4), _checklist(N1=3, Y2=1)])
    run = audit_screens(a, _screens(tmp_path, 1), "src", prompt_version="checklist-1", repeat=3)
    assert len(a.calls) == 3 and run.repeat == 3
    (f,) = run.screens[0].findings
    assert (f.rule_id, f.score) == ("N1", 3)


def test_repeat_survives_a_minority_of_failed_answers(tmp_path):
    a = ErrAdapter([_checklist(N1=2), AdapterError("x"), _checklist(N1=2)])
    run = audit_screens(a, _screens(tmp_path, 1), "src", prompt_version="checklist-1", repeat=3)
    assert run.screens[0].status == "ok" and [f.rule_id for f in run.screens[0].findings] == ["N1"]


def test_repeat_with_most_answers_failed_is_an_error_screen(tmp_path):
    a = ErrAdapter([AdapterError("x"), AdapterError("y"), _checklist(N1=2)])
    run = audit_screens(a, _screens(tmp_path, 1), "src", prompt_version="checklist-1", repeat=3)
    assert run.screens[0].status == "error" and run.screens[0].error == "x"


def test_repeat_keeps_the_single_answers_as_samples_and_they_survive_save_and_load(tmp_path):
    from rb.audit.store import load_audit, save_audit
    a = FakeAdapter([_checklist(N1=2), _checklist(N1=4, Y2=3), _checklist(N1=3)])
    run = audit_screens(a, _screens(tmp_path, 1), "src", prompt_version="checklist-1", repeat=3)
    assert [len(s) for s in run.screens[0].samples] == [1, 2, 1]
    save_audit(run, tmp_path)
    assert load_audit(tmp_path) == run


def test_progress_callback_reports_screen_and_pass(tmp_path):
    seen = []
    audit_screens(FakeAdapter([GOOD] * 4), _screens(tmp_path, 2), "src", repeat=2,
                  on_progress=lambda *a: seen.append(a))
    assert seen == [(1, 2, 1, 2), (1, 2, 2, 2), (2, 2, 1, 2), (2, 2, 2, 2)]
    seen.clear()
    audit_screens(FakeAdapter([GOOD]), _screens(tmp_path, 1), "src", on_progress=lambda *a: seen.append(a))
    assert seen == [(1, 1, 1, 1)]
