import pytest

from rb.schema import ResponseError, StepResponse, parse_response

GOOD = '{"action": "click", "target": "c3", "comment": "Clear button", "note_type": "good"}'


def test_parse_plain_json():
    r = parse_response(GOOD)
    assert isinstance(r, StepResponse)
    assert r.action.type == "click"
    assert r.action.target == "c3"
    assert r.comment == "Clear button"
    assert r.note_type == "good"


def test_parse_json_inside_text():
    raw = "Here is my answer:\n```json\n" + GOOD + "\n```\nHope it helps {not json"
    assert parse_response(raw).action.target == "c3"


def test_rejects_unknown_action():
    with pytest.raises(ResponseError):
        parse_response('{"action": "fly", "comment": "x", "note_type": "note"}')


def test_rejects_missing_comment():
    with pytest.raises(ResponseError):
        parse_response('{"action": "back", "note_type": "note"}')
