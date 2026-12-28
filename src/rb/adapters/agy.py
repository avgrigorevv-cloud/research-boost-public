"""Adapter for the locally installed, logged-in Antigravity CLI (`agy`). EXPERIMENTAL.

Written from the public headless docs (https://antigravity.google/docs/cli/headless) and
NOT yet checked against a live `agy`. What is assumed:
  -p, --print, --prompt     run one prompt non-interactively and exit
  --output-format json      one JSON envelope after the run (the answer text key is not
                            documented, so several common keys are tried, then raw stdout)
Open questions, to verify on a real install:
  * how an image is attached: like the claude adapter, the absolute path goes into the
    prompt text and the agent is asked to read that file;
  * a GitHub issue reports that `agy -p` can hang without a terminal; the call below has a
    timeout and closed stdin, and a timeout is reported with that hint;
  * the --cli-model value is ignored: no model flag is documented.
The process runs in a fresh temp directory.
"""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from rb.adapters.base import AdapterError, AdapterUnavailable

TIMEOUT = 180
ANSWER_KEYS = ("response", "result", "text", "output", "answer", "content")


def build_command(prompt: str, image: Path, binary: str = "agy") -> list[str]:
    image = Path(image).resolve()
    return [binary, "-p", f"{prompt}\n\nImage file: {image}", "--output-format", "json"]


def extract_answer(stdout: str) -> str:
    """Text of the answer from a JSON envelope, or the raw output if it is not an envelope."""
    raw = stdout.strip()
    try:
        env = json.loads(raw)
    except json.JSONDecodeError:
        return raw
    if isinstance(env, dict):
        for k in ANSWER_KEYS:
            v = env.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
        if env.get("is_error") or env.get("error"):
            raise AdapterError(f"agy reported an error: {str(env.get('error') or env)[:500]}")
        return ""
    return raw


class AgyAdapter:
    name = "agy"

    def __init__(self, model: str | None = None):
        self.model = model  # ignored, see the module docstring

    def check(self) -> None:
        if shutil.which("agy") is None:
            raise AdapterUnavailable("agy not found on PATH")

    def version(self) -> str:
        self.check()
        r = subprocess.run(["agy", "--version"], capture_output=True, text=True, timeout=30)
        return r.stdout.strip()

    def ask(self, prompt: str, image: Path, schema: dict) -> str:
        with tempfile.TemporaryDirectory(prefix="rb-agy-") as d:
            full = (f"{prompt}\n\nRead only the image file named below to look at it. "
                    f"Do not run commands or change files. Reply with a single JSON object and "
                    f"nothing else, matching this JSON Schema:\n{json.dumps(schema)}")
            cmd = build_command(full, image)
            try:
                r = subprocess.run(cmd, cwd=d, capture_output=True, text=True,
                                   timeout=TIMEOUT, stdin=subprocess.DEVNULL)
            except subprocess.TimeoutExpired as e:
                raise AdapterError(f"agy timed out after {TIMEOUT}s (agy -p may hang without a terminal)") from e
            if r.returncode != 0:
                raise AdapterError(f"agy exited with {r.returncode}: {r.stderr[:2000] if r.stderr.strip() else r.stdout[:500]}")
            text = extract_answer(r.stdout)
            if not text:
                raise AdapterError("empty answer from agy")
            return text
