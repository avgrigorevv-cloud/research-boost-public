import json
from dataclasses import asdict
from pathlib import Path

from rb.audit.types import AuditRun, Box, Finding, Screen, ScreenAudit
from rb.report import _rel


def save_audit(run: AuditRun, out_dir: Path) -> None:
    out_dir = Path(out_dir)
    data = asdict(run)
    for sa, rec in zip(run.screens, data["screens"]):
        rec["screen"]["image"] = _rel(sa.screen.image, out_dir)
    (out_dir / "audit.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _finding(f: dict) -> Finding:
    return Finding(**{**f, "box": Box(**f["box"]) if f.get("box") else None})


def load_audit(out_dir: Path) -> AuditRun:
    out_dir = Path(out_dir)
    data = json.loads((out_dir / "audit.json").read_text(encoding="utf-8"))
    screens = []
    for s in data.pop("screens"):
        sc = s["screen"]
        screen = Screen(sc["id"], sc["label"], out_dir / sc["image"])  # absolute paths stay as they are
        findings = [_finding(f) for f in s["findings"]]
        samples = [[_finding(f) for f in fs] for fs in s["samples"]] if s.get("samples") is not None else None
        screens.append(ScreenAudit(screen, findings, s["status"], s["error"], samples))
    return AuditRun(**data, screens=screens)
