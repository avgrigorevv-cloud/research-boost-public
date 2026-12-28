"""Stand-in for `python -m rb.cli` in rb ui tests: never calls a model.

Takes the same `audit ...` arguments, prints [progress] lines like rb audit and writes a valid
audit.json + audit.html with the real store/report helpers. `run ...` prints [progress] step
lines like rb run and writes run.json + report.html with the real save_run/write_report.
Knobs (environment):
  FAKE_DELAY  seconds per pass (default 0.05)
  FAKE_ARGS   file to write argv to (JSON)
  FAKE_FROM   existing audit folder whose findings are reused (for screenshots)
  FAKE_EXIT   exit with this code before writing anything (failure path)
  FAKE_HOLD   "screen:pass" to stop at and wait until stopped, e.g. "2:2"
  rb run only:
  FAKE_ARGS   argv and the persona file text go to <FAKE_ARGS>.run.json
  FAKE_RUN_STEPS  steps the fake user takes before "stop" (default 4, capped by --max-steps)
  FAKE_RUN_HOLD   step number to wait at until stopped
  FAKE_RUN_FROM   run folder whose step_NN.png are reused (for screenshots)
  FAKE_RUN_EXIT   exit with this code before creating anything
"""

import argparse
import json
import os
import struct
import sys
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

from rb.audit.report import write_audit
from rb.audit.sources import folder_screens, run_screens
from rb.audit.store import load_audit
from rb.audit.types import AuditRun, Finding, Screen, ScreenAudit
from rb.report import save_run, write_report
from rb.types import Action, Run, StepRecord


def png_bytes(w: int = 390, h: int = 844) -> bytes:
    raw = b"".join(b"\x00" + b"\x20\x28\x38" * w for _ in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def fake_run(argv: list[str]) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("cmd")
    for k in ("--target", "--persona", "--goal", "--model", "--out", "--cli-model"):
        p.add_argument(k)
    p.add_argument("--max-steps", type=int, default=15)
    a = p.parse_args(argv)
    persona = Path(a.persona).read_text(encoding="utf-8")
    if os.environ.get("FAKE_ARGS"):
        Path(os.environ["FAKE_ARGS"] + ".run.json").write_text(json.dumps(
            {"argv": argv, "persona": persona, "persona_file": a.persona}, ensure_ascii=False), encoding="utf-8")
    if os.environ.get("FAKE_RUN_EXIT"):
        print("fake run failure at /secret/path with persona text", file=sys.stderr)
        return int(os.environ["FAKE_RUN_EXIT"])
    now = datetime.now()
    out = Path(a.out) / f"{now:%Y-%m-%d}_{a.model}_{now:%H-%M-%S-%f}"
    out.mkdir(parents=True)
    steps = min(int(os.environ.get("FAKE_RUN_STEPS", "4")), a.max_steps)
    hold = os.environ.get("FAKE_RUN_HOLD")
    delay = float(os.environ.get("FAKE_DELAY", "0.05"))
    src = sorted(Path(os.environ["FAKE_RUN_FROM"]).glob("step_*.png")) if os.environ.get("FAKE_RUN_FROM") else []
    run = Run(model=a.model, cli_version="fake-1", mode="figma" if "figma.com" in a.target else "html",
              persona=persona.strip(), goal=a.goal, target=a.target, started=datetime.now(timezone.utc).isoformat())
    run.stop_reason = "max_steps"
    try:
        for i in range(steps):
            print(f"[progress] step {i + 1}/{a.max_steps}", flush=True)
            shot = out / f"step_{i:02d}.png"
            shot.write_bytes(src[i % len(src)].read_bytes() if src else png_bytes(60 + i, 120))
            last = i == steps - 1 and steps < a.max_steps
            run.steps.append(StepRecord(index=i, action=Action(type="stop" if last else "click", target="c1"),
                                        comment="Шаг", note_type="note", screenshot=shot, candidate_count=1,
                                        status="ok"))
            if hold == str(i + 1):
                while True:
                    time.sleep(1)
            time.sleep(delay)
        if steps < a.max_steps:
            run.stop_reason = "stop"
    except KeyboardInterrupt:
        run.stop_reason = "interrupted"
    save_run(run, out)
    print(write_report(run, out).resolve(), flush=True)
    return 130 if run.stop_reason == "interrupted" else 0


def main(argv: list[str]) -> int:
    if argv and argv[0] == "run":
        return fake_run(argv)
    p = argparse.ArgumentParser()
    p.add_argument("cmd")
    p.add_argument("--run")
    p.add_argument("--folder")
    p.add_argument("--figma")
    p.add_argument("--nodes")
    p.add_argument("--model")
    p.add_argument("--out")
    p.add_argument("--cli-model")
    p.add_argument("--thorough", action="store_true")
    p.add_argument("--quick", action="store_true")
    a = p.parse_args(argv)
    if os.environ.get("FAKE_ARGS"):
        files = sorted(x.name for x in Path(a.folder).iterdir()) if a.folder else []
        Path(os.environ["FAKE_ARGS"]).write_text(json.dumps({"argv": argv, "files": files}), encoding="utf-8")
    if os.environ.get("FAKE_EXIT"):
        print("fake failure at /secret/path with prompt text", file=sys.stderr)
        return int(os.environ["FAKE_EXIT"])
    now = datetime.now()
    out = Path(a.out) / f"{now:%Y-%m-%d}_audit_{a.model}_{now:%H-%M-%S-%f}"
    out.mkdir(parents=True)
    if a.folder:
        screens = folder_screens(Path(a.folder))
    elif a.run:
        screens = run_screens(Path(a.run))
    else:
        screens = []
        for i, _ in enumerate(a.nodes.split(","), 1):
            (out / f"f{i}.png").write_bytes(png_bytes())
            screens.append(Screen(f"s{i}", f"кадр {i}", out / f"f{i}.png"))
    source_run = load_audit(Path(os.environ["FAKE_FROM"])) if os.environ.get("FAKE_FROM") else None
    passes = 3 if a.thorough else 1
    delay = float(os.environ.get("FAKE_DELAY", "0.05"))
    hold = os.environ.get("FAKE_HOLD")
    run = AuditRun(a.model, a.cli_model, "fake-1", "fake", "v", datetime.now(timezone.utc).isoformat(),
                   stop_reason="done", prompt_version="checklist-4", repeat=passes)
    try:
        for i, sc in enumerate(screens, 1):
            for k in range(1, passes + 1):
                print(f"[progress] screen {i}/{len(screens)} pass {k}/{passes}", flush=True)
                if hold == f"{i}:{k}":
                    while True:
                        time.sleep(1)
                time.sleep(delay)
            if source_run is not None:
                src = source_run.screens[(i - 1) % len(source_run.screens)]
                findings = src.findings
            else:
                findings = [Finding("N1", 4, "critical", "p", "f"), Finding("N2", 3, "debt", "p", "f"),
                            Finding("N3", 3, "debt", "p", "f"), Finding("N4", 1, "minor", "p", "f")]
            run.screens.append(ScreenAudit(Screen(sc.id, sc.label, sc.image), findings, "ok"))
    except KeyboardInterrupt:
        run.stop_reason = "interrupted"
    print(write_audit(run, out).resolve(), flush=True)
    return 130 if run.stop_reason == "interrupted" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
