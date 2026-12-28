from pathlib import Path
from typing import Protocol


class AdapterUnavailable(Exception):
    pass


class AdapterError(Exception):
    pass


class Adapter(Protocol):
    name: str

    def check(self) -> None: ...

    def version(self) -> str: ...

    def ask(self, prompt: str, image: Path, schema: dict) -> str: ...
