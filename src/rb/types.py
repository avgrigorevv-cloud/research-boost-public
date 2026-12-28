from dataclasses import dataclass, field
from pathlib import Path

ACTION_TYPES = ("open", "click", "click_text", "scroll", "back", "type", "stop")
NOTE_TYPES = ("good", "warning", "note")
STATUSES = ("ok", "error", "no_reaction")


@dataclass
class Candidate:
    id: str
    label: str
    kind: str


@dataclass
class Observation:
    screenshot: Path
    candidates: list[Candidate]
    url: str


@dataclass
class Action:
    type: str
    target: str | None = None
    text: str | None = None


@dataclass
class StepRecord:
    index: int
    action: Action
    comment: str
    note_type: str
    screenshot: Path
    candidate_count: int
    status: str
    error: str | None = None


@dataclass
class Run:
    model: str
    cli_version: str
    mode: str
    persona: str
    goal: str
    target: str
    started: str
    steps: list[StepRecord] = field(default_factory=list)
    stop_reason: str = ""
    cli_model: str | None = None
