"""Consensus of several audits of one screen (`rb audit --repeat N`).

A rule is kept when a majority of the runs report it. Inside a kept rule, findings of
different runs are grouped by box overlap; every group backed by a majority is kept, and if
no group has a majority, the biggest group is kept as one finding. A kept group gets the mean
box, the median score and the text of the member whose score is closest to that median.
"""

from statistics import median_low

from rb.audit.types import Box, Finding

IOU_MIN = 0.3


def iou(a: Box, b: Box) -> float:
    ix = max(0.0, min(a.x + a.w, b.x + b.w) - max(a.x, b.x))
    iy = max(0.0, min(a.y + a.h, b.y + b.h) - max(a.y, b.y))
    inter = ix * iy
    union = a.w * a.h + b.w * b.h - inter
    return inter / union if union > 0 else 0.0


def _close(f: Finding, group: list[tuple[int, Finding]]) -> bool:
    boxes = [g.box for _, g in group if g.box is not None]
    if f.box is None or not boxes:
        return True
    return iou(f.box, _mean_box(boxes)) >= IOU_MIN


def _mean_box(boxes: list[Box]) -> Box:
    n = len(boxes)
    return Box(*(round(sum(getattr(b, k) for b in boxes) / n, 1) for k in ("x", "y", "w", "h")))


def _merge(group: list[tuple[int, Finding]], class_for) -> Finding:
    members = [f for _, f in group]
    score = median_low([f.score for f in members])
    pick = min(members, key=lambda f: abs(f.score - score))  # first closest, i.e. earliest run
    boxes = [f.box for f in members if f.box is not None]
    return Finding(pick.rule_id, score, class_for(score) if class_for else pick.klass, pick.problem, pick.fix,
                   _mean_box(boxes) if boxes else None, pick.element)


def consensus(runs: list[list[Finding]], order: list[str], class_for=None) -> list[Finding]:
    """`runs` are the finding lists of one screen; `order` is the catalog order of rule ids."""
    need = len(runs) // 2 + 1
    out: list[Finding] = []
    for rid in order:
        tagged = [(i, f) for i, fs in enumerate(runs) for f in fs if f.rule_id == rid]
        if len({i for i, _ in tagged}) < need:
            continue
        groups: list[list[tuple[int, Finding]]] = []
        for i, f in tagged:
            for g in groups:
                if all(j != i for j, _ in g) and _close(f, g):
                    g.append((i, f))
                    break
            else:
                groups.append([(i, f)])
        kept = [g for g in groups if len(g) >= need] or [max(groups, key=len)]
        out.extend(_merge(g, class_for) for g in kept)
    return out
