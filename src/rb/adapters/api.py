"""Adapter for any OpenAI-compatible HTTP API (OpenAI, OpenRouter, a proxy, a local server).

Unlike a CLI, an API has no tools or scripts of its own: this adapter only sends the prompt and
one screenshot and returns the model's text. The harness (rb run / rb audit) supplies the loop.

Settings come from environment variables only. Nothing is stored on disk or printed:
  RB_API_KEY       the key (OPENAI_API_KEY is used if RB_API_KEY is not set)
  RB_API_MODEL     model name; --cli-model overrides it
  RB_API_BASE_URL  default https://api.openai.com/v1 ; the call goes to <base>/chat/completions
The screenshot is sent to that server, so only use a server you are allowed to send it to.
"""

import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from rb.adapters.base import AdapterError, AdapterUnavailable

TIMEOUT = 180
DEFAULT_BASE = "https://api.openai.com/v1"
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def _key() -> str:
    return os.environ.get("RB_API_KEY") or os.environ.get("OPENAI_API_KEY") or ""


def _base() -> str:
    return (os.environ.get("RB_API_BASE_URL") or DEFAULT_BASE).rstrip("/")


def _safe_base(base: str) -> bool:
    u = urllib.parse.urlsplit(base)
    return u.scheme == "https" or (u.scheme == "http" and u.hostname in LOCAL_HOSTS)


class ApiAdapter:
    name = "api"

    def __init__(self, model: str | None = None):
        self.model = model or os.environ.get("RB_API_MODEL") or ""

    def check(self) -> None:
        if not _key():
            raise AdapterUnavailable("api: set RB_API_KEY (or OPENAI_API_KEY)")
        if not self.model:
            raise AdapterUnavailable("api: set RB_API_MODEL or pass --cli-model")
        if not _safe_base(_base()):
            raise AdapterUnavailable("api: RB_API_BASE_URL must be https (http only for localhost)")

    def version(self) -> str:
        self.check()
        return f"api {urllib.parse.urlsplit(_base()).netloc} {self.model}"

    def ask(self, prompt: str, image: Path, schema: dict) -> str:
        self.check()
        image = Path(image)
        mime = MIME.get(image.suffix.lower(), "image/png")
        data = base64.b64encode(image.read_bytes()).decode("ascii")
        text = (f"{prompt}\n\nOnly look at the attached image. Reply with a single JSON object and "
                f"nothing else, matching this JSON Schema:\n{json.dumps(schema)}")
        body = {"model": self.model, "messages": [{"role": "user", "content": [
            {"type": "text", "text": text},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}}]}]}
        key = _key()
        req = urllib.request.Request(_base() + "/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json",
                                              "Authorization": f"Bearer {key}"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                raw = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:500].replace(key, "***")
            raise AdapterError(f"api returned {e.code}: {detail}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise AdapterError(f"api request failed: {str(getattr(e, 'reason', e))[:300]}".replace(key, "***")) from None
        try:
            content = json.loads(raw)["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            raise AdapterError(f"api printed an unexpected answer: {raw[:500]}".replace(key, "***")) from None
        if isinstance(content, list):
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        content = str(content or "").strip()
        if not content:
            raise AdapterError("empty answer from api")
        return content
