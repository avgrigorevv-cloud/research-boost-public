import json
from dataclasses import dataclass
from importlib.resources import files

CATALOG_VERSION = "2026-12-17.1"


@dataclass(frozen=True)
class Rule:
    id: str
    source: str
    title: str
    description: str
    look_for: str
    related: list[str]


def load_catalog() -> list[Rule]:
    raw = files("rb.heuristics").joinpath("catalog.json").read_text(encoding="utf-8")
    return [Rule(**item) for item in json.loads(raw)]


def rule_ids() -> set[str]:
    return {r.id for r in load_catalog()}
