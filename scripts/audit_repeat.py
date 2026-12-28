"""Repeatability of `rb audit`: how often a finding of one audit is found again in another.

Usage:
  python scripts/audit_repeat.py DIR DIR [DIR ...] [--baseline DIR ...] [--label NAME]

Screens are aligned by index. A finding f of run A "is found" in run B when B has a finding
on the same screen with the same rule_id and (either box is None or IoU >= 0.3). The rule-only
metric ignores boxes. Shares are computed for every ordered pair of distinct runs and reported
as mean, min and max. "Serious" is the rule+box share counted only over findings with
score >= 4 (the match in B may have any score).
Baseline preserved: share of the baseline set (union of (screen, rule) over the baseline runs)
that a run also reports; "core" uses only (screen, rule) pairs found in at least half of the
baseline runs.
"""

import argparse
import json
import sys
from itertools import permutations
from pathlib import Path
from statistics import mean

IOU_MIN = 0.3
SERIOUS = 4
CLASSES = ("critical", "debt", "minor")
DEFAULT_BASELINE = [
    "runs/stability/2026-12-22_audit_claude_11-54-10",
    "runs/stability/2026-12-22_audit_claude_11-56-10",
    "runs/stability/2026-12-22_audit_claude_11-58-01",
    "runs/2026-12-17_audit_claude_13-45-52",
]


def load(path: Path) -> list[list[dict]]:
    """One list of findings per screen, in screen order."""
    data = json.loads((Path(path) / "audit.json").read_text(encoding="utf-8"))
    return [list(s["findings"]) for s in data["screens"]]


def load_samples(path: Path) -> list[list[list[dict]]]:
    """The single answers behind a consensus audit (--repeat N), as N separate runs."""
    data = json.loads((Path(path) / "audit.json").read_text(encoding="utf-8"))
    k = max((len(s.get("samples") or []) for s in data["screens"]), default=0)
    return [[(s.get("samples") or [])[j] if j < len(s.get("samples") or []) else [] for s in data["screens"]]
            for j in range(k)]


def iou(a: dict | None, b: dict | None) -> float:
    ix = max(0.0, min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"]))
    iy = max(0.0, min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"]))
    inter = ix * iy
    union = a["w"] * a["h"] + b["w"] * b["h"] - inter
    return inter / union if union > 0 else 0.0


def matches(f: dict, g: dict, use_box: bool) -> bool:
    if f["rule_id"] != g["rule_id"]:
        return False
    if not use_box or f.get("box") is None or g.get("box") is None:
        return True
    return iou(f["box"], g["box"]) >= IOU_MIN


def found_share(a: list[list[dict]], b: list[list[dict]], use_box: bool, serious: bool = False) -> float | None:
    hit = total = 0
    for i, fs in enumerate(a):
        other = b[i] if i < len(b) else []
        if serious:
            fs = [f for f in fs if f["score"] >= SERIOUS]
        for f in fs:
            total += 1
            hit += any(matches(f, g, use_box) for g in other)
    return hit / total if total else None


def pair_stats(runs: list, use_box: bool, serious: bool = False) -> tuple[float, float, float] | None:
    vals = [v for a, b in permutations(runs, 2) if (v := found_share(a, b, use_box, serious)) is not None]
    return (mean(vals), min(vals), max(vals)) if vals else None


def keys(run: list[list[dict]]) -> set[tuple[int, str]]:
    return {(i, f["rule_id"]) for i, fs in enumerate(run) for f in fs}


def baseline_sets(baseline: list) -> tuple[set, set]:
    sets = [keys(r) for r in baseline]
    union = set().union(*sets) if sets else set()
    core = {k for k in union if sum(k in s for s in sets) * 2 >= len(sets)}
    return union, core


def preserved(run, base: set) -> float | None:
    return len(keys(run) & base) / len(base) if base else None


def summary(runs: list, baseline: list | None = None) -> dict:
    flat = [[f for fs in r for f in fs] for r in runs]
    out = {
        "runs": len(runs),
        "findings": [len(fs) for fs in flat],
        "classes": {k: sum(f.get("klass", f.get("class")) == k for fs in flat for f in fs) for k in CLASSES},
        "mean_score": mean(f["score"] for fs in flat for f in fs) if any(flat) else None,
        "rule_only": pair_stats(runs, use_box=False),
        "rule_box": pair_stats(runs, use_box=True),
        "serious": pair_stats(runs, use_box=True, serious=True),
        "serious_share": (sum(f["score"] >= SERIOUS for fs in flat for f in fs) / max(1, sum(map(len, flat)))),
        "rules": sorted({f["rule_id"] for fs in flat for f in fs}),
    }
    if baseline:
        union, core = baseline_sets(baseline)
        out["preserved"] = [preserved(r, union) for r in runs]
        out["core_preserved"] = [preserved(r, core) for r in runs]
        base_rules = {f["rule_id"] for r in baseline for fs in r for f in fs}
        out["missing_rules"] = sorted(base_rules - set(out["rules"]))
    return out


def _pct(v) -> str:
    return "  -  " if v is None else f"{v * 100:5.1f}"


def _trip(t) -> str:
    return "-" if t is None else f"{_pct(t[0])} ({_pct(t[1]).strip()}..{_pct(t[2]).strip()})"


def format_table(label: str, s: dict) -> str:
    lines = [f"== {label}: {s['runs']} runs ==",
             f"findings per run   {s['findings']}  mean {mean(s['findings']):.1f}" if s["findings"] else "findings per run   -",
             f"classes            " + ", ".join(f"{k} {v}" for k, v in s["classes"].items()),
             f"mean score         {s['mean_score']:.2f}" if s["mean_score"] is not None else "mean score         -",
             f"serious share      {_pct(s['serious_share'])}%",
             f"rule only          {_trip(s['rule_only'])}",
             f"rule + box IoU0.3  {_trip(s['rule_box'])}",
             f"serious (score>=4) {_trip(s['serious'])}",
             f"rules used         {len(s['rules'])}: {' '.join(s['rules'])}"]
    if "preserved" in s:
        lines.append(f"baseline preserved " + " ".join(_pct(v) for v in s["preserved"])
                     + f"  mean {_pct(mean(v for v in s['preserved'] if v is not None))}")
        lines.append(f"core preserved     " + " ".join(_pct(v) for v in s["core_preserved"])
                     + f"  mean {_pct(mean(v for v in s['core_preserved'] if v is not None))}")
        lines.append(f"missing rules      {' '.join(s['missing_rules']) or 'none'}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("dirs", nargs="+")
    p.add_argument("--baseline", nargs="*", default=None,
                   help="baseline audit dirs (default: the 4 Claude runs of 2026-12-22); give none to skip")
    p.add_argument("--label", default="runs")
    p.add_argument("--json", action="store_true", help="print the summary as JSON")
    p.add_argument("--samples", action="store_true",
                   help="measure the single answers stored inside consensus audits instead of the consensus")
    a = p.parse_args(argv)
    runs = [r for d in a.dirs for r in load_samples(Path(d))] if a.samples else [load(Path(d)) for d in a.dirs]
    if len(runs) < 2:
        print("need at least two audits", file=sys.stderr)
        return 2
    base_dirs = DEFAULT_BASELINE if a.baseline is None else a.baseline
    baseline = [load(Path(d)) for d in base_dirs if (Path(d) / "audit.json").is_file()]
    s = summary(runs, baseline or None)
    print(json.dumps(s, ensure_ascii=False) if a.json else format_table(a.label, s))
    return 0


if __name__ == "__main__":
    sys.exit(main())
