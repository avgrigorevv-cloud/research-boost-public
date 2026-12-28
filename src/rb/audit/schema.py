import math

import jsonschema

from rb.audit.types import CLASSES, Box, Finding
from rb.heuristics.catalog import rule_ids
from rb.schema import ResponseError, _first_object

MAX_FINDINGS = 15

_BOX = {
    "type": ["object", "null"],
    "properties": {k: {"type": "number"} for k in ("x", "y", "w", "h")},
    "required": ["x", "y", "w", "h"],
}

AUDIT_SCHEMA = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "rule_id": {"type": "string"},
                    "score": {"type": "integer", "minimum": 1, "maximum": 5},
                    "class": {"type": "string", "enum": list(CLASSES)},
                    "problem": {"type": "string"},
                    "fix": {"type": "string"},
                    "box": _BOX,
                },
                "required": ["rule_id", "score", "class", "problem", "fix"],
            },
        },
    },
    "required": ["findings"],
}


class AuditResponseError(Exception):
    pass


def _valid_box(b: dict | None, size: tuple[int, int]) -> Box | None:
    if b is None:
        return None
    w, h = size
    if not all(math.isfinite(b[k]) for k in ("x", "y", "w", "h")):
        return None
    if b["w"] <= 0 or b["h"] <= 0:
        return None
    if b["x"] < 0 or b["y"] < 0 or b["x"] + b["w"] > w or b["y"] + b["h"] > h:
        return None
    return Box(b["x"], b["y"], b["w"], b["h"])


def parse_audit(raw: str, size: tuple[int, int]) -> list[Finding]:
    try:
        obj = _first_object(raw)
    except ResponseError as e:
        raise AuditResponseError("В ответе модели нет JSON") from e
    try:
        jsonschema.validate(obj, AUDIT_SCHEMA)
    except jsonschema.ValidationError as e:
        raise AuditResponseError(e.message) from e
    known = rule_ids()
    out = []
    for f in obj["findings"][:MAX_FINDINGS]:
        if f["rule_id"] not in known:
            raise AuditResponseError(f"Неизвестное правило: {f['rule_id']}")
        out.append(Finding(f["rule_id"], int(f["score"]), f["class"], f["problem"], f["fix"],
                           _valid_box(f.get("box"), size)))
    return out
