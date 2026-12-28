from pathlib import Path
from typing import Protocol

from rb.types import Action, Observation


class EyeError(Exception):
    """An action could not be performed (unknown candidate, text not found)."""


class Eye(Protocol):
    def start(self, target: str) -> None: ...

    def observe(self, shot_path: Path) -> Observation: ...

    def act(self, action: Action) -> bool:
        """Perform the action. Return True if the screen changed."""
        ...

    def close(self) -> None: ...
