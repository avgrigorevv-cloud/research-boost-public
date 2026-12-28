"""Figma prototype frames as an audit source: open each frame by node-id and screenshot it.

Frame names are never read, so they cannot reach the model; screens are labelled "кадр N".
"""

import re
import sys
from pathlib import Path

from rb.audit.sources import SourceError, _check
from rb.audit.types import Screen
from rb.eye.base import EyeError
from rb.eye.figma import FigmaEye, _node_id
from rb.prompt import _ADDRESS

_NODE = re.compile(r"^(\d+)[:-](\d+)$")
_NODE_PARAM = re.compile(r"(?<=[?&])node-id=[^&#]*")


def parse_nodes(text: str) -> list[str]:
    """Parse "1:2,3-4" into ["1:2", "3:4"]."""
    parts = [p.strip() for p in (text or "").split(",") if p.strip()]
    if not parts:
        raise SourceError("Укажите кадры через --nodes, например --nodes 1000:2000,1001:2007")
    nodes = []
    for p in parts:
        m = _NODE.match(p)
        if not m:
            raise SourceError(f"Неверный номер кадра {p!r}: нужен вид 1000:2000 или 1000-2000")
        nodes.append(f"{m.group(1)}:{m.group(2)}")
    return nodes


def frame_url(url: str, node: str) -> str:
    """The same prototype link with only node-id changed (URL form uses "-")."""
    value = "node-id=" + node.replace(":", "-")
    if _NODE_PARAM.search(url):
        return _NODE_PARAM.sub(value, url, count=1)
    return url + ("&" if "?" in url else "?") + value


def _shoot(url: str, node: str, path: Path) -> str | None:
    """Screenshot one frame into `path`. Return None on success, else the reason in Russian."""
    eye = FigmaEye()
    try:
        eye.start(frame_url(url, node))
        obs = eye.observe(path)
        if not eye.drawn(path.read_bytes()):
            return "на снимке только фон или загрузка"
        shown = _node_id(obs.url or "")
        if shown and shown.replace("-", ":") != node:
            return "Figma открыла другой кадр"
        return None
    except EyeError as e:
        return _ADDRESS.sub("<адрес>", str(e))
    finally:
        eye.close()


def figma_screens(url: str, nodes: list[str], out_dir: Path) -> list[Screen]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    screens: list[Screen] = []
    for n, node in enumerate(nodes, 1):
        path = out_dir / f"f{n}.png"
        reason = _shoot(url, node, path)
        if reason:
            print(f"кадр {n} пропущен: {reason}", file=sys.stderr)
            continue
        _check(path)
        screens.append(Screen(f"s{len(screens) + 1}", f"кадр {n}", path))
    if not screens:
        raise SourceError("Ни один кадр Figma не отрисовался")
    return screens
