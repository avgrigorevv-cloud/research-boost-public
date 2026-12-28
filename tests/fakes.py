from pathlib import Path


class FakeAdapter:
    name = "fake"

    def __init__(self, responses: list[str]):
        self.responses = list(responses)
        self.calls: list[tuple[str, Path, dict]] = []

    def check(self) -> None:
        pass

    def version(self) -> str:
        return "fake-0"

    def ask(self, prompt: str, image: Path, schema: dict) -> str:
        self.calls.append((prompt, image, schema))
        if not self.responses:
            raise AssertionError("FakeAdapter out of responses")
        return self.responses.pop(0)


def checklist_answer(rule_id: str | None = None, score: int = 3) -> str:
    """A valid answer to the default checklist prompt: one issue for `rule_id`, ok for the rest."""
    import json

    from rb.heuristics.catalog import load_catalog
    vs = []
    for r in load_catalog():
        issues = [{"score": score, "element": "e", "problem": "p", "fix": "f", "box": None}] if r.id == rule_id else []
        vs.append({"rule_id": r.id, "verdict": "issue" if issues else "ok", "issues": issues})
    return json.dumps({"verdicts": vs})
