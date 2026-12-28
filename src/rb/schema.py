import json
from dataclasses import dataclass

import jsonschema

from rb.types import ACTION_TYPES, NOTE_TYPES, Action

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": list(ACTION_TYPES)},
        "target": {"type": ["string", "null"]},
        "text": {"type": ["string", "null"]},
        "comment": {"type": "string"},
        "note_type": {"type": "string", "enum": list(NOTE_TYPES)},
    },
    "required": ["action", "comment", "note_type"],
}


class ResponseError(Exception):
    pass


@dataclass
class StepResponse:
    action: Action
    comment: str
    note_type: str


def _first_object(raw: str):
    """Return the first balanced {...} in raw that parses as JSON."""
    decoder = json.JSONDecoder()
    pos = raw.find("{")
    while pos != -1:
        try:
            obj, _ = decoder.raw_decode(raw, pos)
            return obj
        except json.JSONDecodeError:
            pos = raw.find("{", pos + 1)
    raise ResponseError("no JSON object found in response")


def parse_response(raw: str) -> StepResponse:
    obj = _first_object(raw)
    try:
        jsonschema.validate(obj, RESPONSE_SCHEMA)
    except jsonschema.ValidationError as e:
        raise ResponseError(e.message) from e
    return StepResponse(
        action=Action(type=obj["action"], target=obj.get("target"), text=obj.get("text")),
        comment=obj["comment"],
        note_type=obj["note_type"],
    )
