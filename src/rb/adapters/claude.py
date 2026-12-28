"""Adapter for the locally installed, logged-in `claude` CLI (Claude Code 2.1.x).

Real flags (from `claude --help`):
  -p, --print                   non-interactive: print the answer and exit
  --output-format json          single JSON envelope; the model's text is in its "result" field
  --tools Read                  only the Read built-in tool exists
  --allowedTools "Read(//abs)"  path-scoped rule (`//` = absolute path), only the image is allowed
  --permission-mode dontAsk     anything not allowed is denied (headless mode cannot prompt)
  --disallowedTools <list>      every other built-in tool is denied explicitly, plus
                                Read(//<workdir>/**) because the cwd is readable by default
  --setting-sources project     do not load the user's or local settings, CLAUDE.md, hooks, plugins
                                (the temp cwd has no project settings)
  --strict-mcp-config           with no --mcp-config: no MCP servers at all
  --disable-slash-commands      no skills or commands
  --no-session-persistence      do not save the session to disk
  --model <model>               optional alias or full name; default comes from the user's config
  --json-schema <schema>        NOT used: the schema is embedded in the prompt, like the codex adapter
The image is passed as an absolute path in the prompt text. The process runs in a fresh
temp directory with stdin closed, and `--` precedes the prompt.
"""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from rb.adapters.base import AdapterError, AdapterUnavailable

TIMEOUT = 180
DENIED_TOOLS = ["Bash", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch",
                "Glob", "Grep", "Task", "Agent", "TodoWrite", "PowerShell"]


def build_command(prompt: str, image: Path, schema_path: Path | None = None,
                  out_path: Path | None = None, workdir: Path | None = None,
                  model: str | None = None, binary: str = "claude") -> list[str]:
    image = Path(image).resolve()
    denied = list(DENIED_TOOLS)
    if workdir is not None:
        denied.append(f"Read(/{Path(workdir).resolve()}/**)")
    cmd = [binary, "-p", "--output-format", "json", "--no-session-persistence",
           "--tools", "Read", "--allowedTools", f"Read(/{image})",
           "--permission-mode", "dontAsk",
           "--setting-sources", "project", "--strict-mcp-config", "--disable-slash-commands",
           "--disallowedTools", ",".join(denied)]
    if model:
        cmd += ["--model", model]
    return cmd + ["--", f"{prompt}\n\nImage file: {image}"]


def _failure_text(r) -> str:
    if r.stderr.strip():
        return r.stderr[:2000]
    try:
        env = json.loads(r.stdout)
        if isinstance(env, dict) and env.get("result"):
            return str(env["result"])[:500]
    except json.JSONDecodeError:
        pass
    return r.stdout[:500]


class ClaudeAdapter:
    name = "claude"

    def __init__(self, model: str | None = None):
        self.model = model
        self.last_model_seen: str | None = None

    def check(self) -> None:
        if shutil.which("claude") is None:
            raise AdapterUnavailable("claude not found on PATH")

    def version(self) -> str:
        self.check()
        r = subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=30)
        return r.stdout.strip()

    def ask(self, prompt: str, image: Path, schema: dict) -> str:
        with tempfile.TemporaryDirectory(prefix="rb-claude-") as d:
            work = Path(d)
            full = (f"{prompt}\n\nUse the Read tool once, only on the image file below, to look at it. "
                    f"Do not use any other tool. Reply with a single JSON object and nothing else, "
                    f"matching this JSON Schema:\n{json.dumps(schema)}")
            cmd = build_command(full, image, workdir=work, model=self.model)
            try:
                r = subprocess.run(cmd, cwd=work, capture_output=True, text=True,
                                   timeout=TIMEOUT, stdin=subprocess.DEVNULL)
            except subprocess.TimeoutExpired as e:
                raise AdapterError(f"claude timed out after {TIMEOUT}s") from e
            if r.returncode != 0:
                raise AdapterError(f"claude exited with {r.returncode}: {_failure_text(r)}")
            try:
                env = json.loads(r.stdout)
            except json.JSONDecodeError as e:
                raise AdapterError(f"claude printed non-JSON output: {r.stdout[:500]}") from e
            if not isinstance(env, dict):
                raise AdapterError(f"claude printed an unexpected JSON value: {r.stdout[:500]}")
            text = str(env.get("result") or "").strip()
            usage = env.get("modelUsage")
            if isinstance(usage, dict) and usage:
                self.last_model_seen = next(iter(usage))
            if env.get("is_error"):
                raise AdapterError(f"claude reported an error: {text[:2000]}")
            if not text:
                raise AdapterError("empty answer from claude")
            return text
