from dataclasses import dataclass, field
from pathlib import Path

CLASSES = ("critical", "debt", "minor")


@dataclass
class Box:
    x: float
    y: float
    w: float
    h: float


@dataclass
class Finding:
    rule_id: str
    score: int
    klass: str
    problem: str
    fix: str
    box: Box | None = None
    element: str | None = None


@dataclass
class Screen:
    id: str
    label: str
    image: Path


@dataclass
class ScreenAudit:
    screen: Screen
    findings: list[Finding]
    status: str  # "ok" or "error"
    error: str | None = None
    samples: list[list[Finding]] | None = None  # single answers behind a consensus (--repeat)


@dataclass
class AuditRun:
    model: str
    cli_model: str | None
    cli_version: str
    source: str
    catalog_version: str
    started: str
    screens: list[ScreenAudit] = field(default_factory=list)
    stop_reason: str = ""
    prompt_version: str = "v1"
    repeat: int = 1
