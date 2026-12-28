"""Adapter for the locally installed, logged-in `codex` CLI (0.174.0).

Real flags (from `codex exec --help`):
  -i, --image <FILE>       attach the screenshot to the prompt
  --output-schema <FILE>   JSON Schema of the final response. NOT used by ask():
                           the API runs it in strict mode and rejects our schema
                           (needs additionalProperties:false and every property
                           required), so the schema is embedded in the prompt.
  -s, --sandbox read-only  most restrictive sandbox (read-only / workspace-write / danger-full-access)
  -C, --cd <DIR>           working root (a fresh temp dir, never the repo)
  -o, --output-last-message <FILE>  write the final answer to a file
  --skip-git-repo-check    allow running outside a git repo
  -m, --model <MODEL>      optional; default comes from ~/.codex/config.toml
  --ephemeral              do not persist session files
  --disable <FEATURE>      shell_tool and unified_exec are turned off by flags; this is not verified as complete protection
  (--ignore-user-config is NOT used: the default model of the user's config may be
   unsupported, and it would then require --cli-model)
"""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from rb.adapters.base import AdapterError, AdapterUnavailable

TIMEOUT = 180


def build_command(prompt: str, image: Path, schema_path: Path | None,
                  out_path: Path | None = None, workdir: Path | None = None,
                  model: str | None = None, binary: str = "codex") -> list[str]:
    cmd = [binary, "exec", "-s", "read-only", "--skip-git-repo-check", "--ephemeral",
           "--disable", "shell_tool", "--disable", "unified_exec", "-i", str(image)]
    if schema_path is not None:
        cmd += ["--output-schema", str(schema_path)]
    if model:
        cmd += ["-m", model]
    if workdir is not None:
        cmd += ["-C", str(workdir)]
    if out_path is not None:
        cmd += ["-o", str(out_path)]
    return cmd + ["--", prompt]


class CodexAdapter:
    name = "codex"

    def __init__(self, model: str | None = None):
        self.model = model

    def check(self) -> None:
        if shutil.which("codex") is None:
            raise AdapterUnavailable("codex not found on PATH")

    def version(self) -> str:
        self.check()
        r = subprocess.run(["codex", "--version"], capture_output=True, text=True, timeout=30)
        return r.stdout.strip()

    def ask(self, prompt: str, image: Path, schema: dict) -> str:
        with tempfile.TemporaryDirectory(prefix="rb-codex-") as d:
            work = Path(d)
            out_path = work / "answer.txt"
            full = (f"{prompt}\n\nOnly look at the attached image. Do not run commands or read files. "
                    f"Reply with a single JSON object and nothing else, matching this JSON Schema:\n"
                    f"{json.dumps(schema)}")
            cmd = build_command(full, Path(image).resolve(), None, out_path, work, self.model)
            try:
                r = subprocess.run(cmd, cwd=work, capture_output=True, text=True,
                                   timeout=TIMEOUT, stdin=subprocess.DEVNULL)
            except subprocess.TimeoutExpired as e:
                raise AdapterError(f"codex timed out after {TIMEOUT}s") from e
            if r.returncode != 0:
                raise AdapterError(f"codex exited with {r.returncode}: {r.stderr[:2000] if r.stderr.strip() else r.stdout[:500]}")
            text = out_path.read_text().strip() if out_path.exists() else r.stdout.strip()
            if not text:
                raise AdapterError("empty answer from codex")
            return text
