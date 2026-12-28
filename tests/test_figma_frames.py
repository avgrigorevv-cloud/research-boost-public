import json
from pathlib import Path

import pytest

import rb.audit.figma_frames as ff
import rb.cli as cli
from rb.audit.sources import SourceError
from rb.eye.base import EyeError
from rb.eye.figma import _node_id
from tests.fakes import FakeAdapter
from tests.test_cli_audit import GOOD, _png

URL = ("https://www.figma.com/proto/KEY/Prototype?node-id=1-2&viewport=1%2C2%2C0.1"
       "&starting-point-node-id=9%3A9&page-id=1%3A1")


class FakeEye:
    """Records each started URL; fails or draws nothing for node ids listed in `bad` / `blank`."""
    instances: list["FakeEye"] = []
    bad: set[str] = set()
    blank: set[str] = set()

    def __init__(self):
        self.url = None
        self.closed = False
        FakeEye.instances.append(self)

    def start(self, target):
        self.url = target
        if _node_id(target) in FakeEye.bad:
            raise EyeError("прототип не отрисовался")

    def observe(self, shot_path):
        Path(shot_path).write_bytes(_png(360, 812))

        class Obs:
            url = self.url
            screenshot = Path(shot_path)
        return Obs()

    def drawn(self, shot):
        return _node_id(self.url) not in FakeEye.blank

    def close(self):
        self.closed = True


@pytest.fixture(autouse=True)
def fake_eye(monkeypatch):
    FakeEye.instances, FakeEye.bad, FakeEye.blank = [], set(), set()
    monkeypatch.setattr(ff, "FigmaEye", FakeEye)


def _without_node(url):
    return url.replace(f"node-id={_node_id(url)}", "")


def test_parse_nodes_accepts_both_forms():
    assert ff.parse_nodes("1000:2000, 1001-2007") == ["1000:2000", "1001:2007"]


@pytest.mark.parametrize("text", ["", " , ", "abc", "19435:", "1:2:3", "1_2"])
def test_parse_nodes_rejects_bad_input(text):
    with pytest.raises(SourceError):
        ff.parse_nodes(text)


def test_figma_screens_builds_node_id_urls(tmp_path):
    screens = ff.figma_screens(URL, ["1000:2000", "1016:2112"], tmp_path)
    urls = [e.url for e in FakeEye.instances]
    assert [_node_id(u) for u in urls] == ["1000-2000", "1016-2112"]
    assert _without_node(urls[0]) == _without_node(urls[1]) == _without_node(URL)
    assert [s.id for s in screens] == ["s1", "s2"]
    assert [s.label for s in screens] == ["кадр 1", "кадр 2"]
    assert [s.image for s in screens] == [tmp_path / "f1.png", tmp_path / "f2.png"]
    assert all(s.image.is_file() for s in screens)
    assert all(e.closed for e in FakeEye.instances)


def test_url_without_node_id_gets_one(tmp_path):
    ff.figma_screens("https://www.figma.com/proto/KEY/Prototype?page-id=1%3A1", ["3:4"], tmp_path)
    assert _node_id(FakeEye.instances[0].url) == "3-4"


def test_unrenderable_frame_skipped_with_message(tmp_path, capsys):
    FakeEye.bad, FakeEye.blank = {"2-2"}, {"3-3"}
    screens = ff.figma_screens(URL, ["1:1", "2:2", "3:3", "4:4"], tmp_path)
    assert [s.label for s in screens] == ["кадр 1", "кадр 4"]
    assert [s.id for s in screens] == ["s1", "s2"]
    err = capsys.readouterr().err
    assert "кадр 2" in err and "кадр 3" in err
    assert all(e.closed for e in FakeEye.instances)


def test_all_frames_failing_raises(tmp_path):
    FakeEye.bad = {"1-1", "2-2"}
    with pytest.raises(SourceError):
        ff.figma_screens(URL, ["1:1", "2:2"], tmp_path)


def test_audit_figma_and_folder_are_exclusive(tmp_path):
    with pytest.raises(SystemExit) as e:
        cli.main(["audit", "--figma", URL, "--folder", "x", "--nodes", "1:2",
                  "--model", "claude", "--out", str(tmp_path)])
    assert e.value.code == 2


def _patch(monkeypatch, adapter):
    monkeypatch.setattr(cli, "make_adapter", lambda name, cli_model=None: adapter)


@pytest.mark.parametrize("extra", [[], ["--nodes", ""], ["--nodes", "abc"]])
def test_audit_figma_needs_valid_nodes(tmp_path, monkeypatch, capsys, extra):
    _patch(monkeypatch, FakeAdapter([]))
    code = cli.main(["audit", "--figma", URL, *extra, "--model", "claude", "--out", str(tmp_path / "o")])
    assert code == 2
    assert capsys.readouterr().err.strip()
    assert not (tmp_path / "o").exists() or not any((tmp_path / "o").iterdir())


def test_nodes_without_figma_exits_2(tmp_path, monkeypatch):
    _patch(monkeypatch, FakeAdapter([]))
    assert cli.main(["audit", "--folder", str(tmp_path), "--nodes", "1:2",
                     "--model", "claude", "--out", str(tmp_path)]) == 2


def test_audit_figma_end_to_end(tmp_path, monkeypatch, capsys):
    adapter = FakeAdapter([GOOD, GOOD])
    _patch(monkeypatch, adapter)
    out = tmp_path / "out"
    code = cli.main(["audit", "--figma", URL, "--nodes", "1:2,3-4", "--model", "claude", "--out", str(out)])
    assert code == 0
    d = next(out.iterdir())
    data = json.loads((d / "audit.json").read_text(encoding="utf-8"))
    assert data["source"].startswith("Figma: 2 кадров, ")
    assert "KEY" not in (d / "audit.json").read_text(encoding="utf-8")
    assert (d / "f1.png").exists() and (d / "f2.png").exists()
    assert len(list(d.glob("*.png"))) == len(data["screens"]) == 2  # no duplicate copies
    assert all("кадр" in p for p, _, _ in adapter.calls)


def test_figma_source_depends_on_request_only():
    a = cli._figma_source(URL, ["1:2", "3:4"])
    assert a == cli._figma_source(URL, ["1:2", "3:4"])
    assert a != cli._figma_source(URL, ["1:2", "3:5"])
    assert a != cli._figma_source("https://www.figma.com/proto/OTHER/Prototype?node-id=1-2", ["1:2", "3:4"])
    assert a.startswith("Figma: 2 кадров, ")
    assert "KEY" not in a and "figma.com" not in a


def test_source_equal_whether_5_or_6_frames_captured(tmp_path, monkeypatch):
    sources = []
    for bad in (set(), {"3-3"}):
        FakeEye.bad = bad
        out = tmp_path / f"o{len(sources)}"
        monkeypatch.setattr(cli, "make_adapter", lambda n, c=None: FakeAdapter([GOOD] * 6))
        nodes = "1:1,2:2,3:3,4:4,5:5,6:6"
        assert cli.main(["audit", "--figma", URL, "--nodes", nodes, "--model", "claude", "--out", str(out)]) == 0
        sources.append(json.loads((next(out.iterdir()) / "audit.json").read_text(encoding="utf-8"))["source"])
    assert sources[0] == sources[1]


def test_frame_skip_message_has_no_address(tmp_path, capsys):
    class Leaky(FakeEye):
        def start(self, target):
            raise EyeError(f"не открылось {target}")
    ff.FigmaEye = Leaky
    with pytest.raises(SourceError):
        ff.figma_screens(URL, ["1:1"], tmp_path)
    err = capsys.readouterr().err
    assert "figma.com" not in err and "<адрес>" in err


def test_node_mismatch_frame_is_skipped(tmp_path, capsys):
    class Redirecting(FakeEye):
        def observe(self, shot_path):
            obs = super().observe(shot_path)
            if _node_id(self.url) == "2-2":
                obs.url = "https://www.figma.com/proto/KEY/Prototype?node-id=9-9"
            return obs
    ff.FigmaEye = Redirecting
    screens = ff.figma_screens(URL, ["1:1", "2:2"], tmp_path)
    assert [s.label for s in screens] == ["кадр 1"]
    assert "другой кадр" in capsys.readouterr().err


def test_encoded_colon_in_shown_url_is_same_frame(tmp_path):
    class Encoded(FakeEye):
        def observe(self, shot_path):
            obs = super().observe(shot_path)
            obs.url = "https://www.figma.com/proto/KEY/Prototype?node-id=1%3A1"
            return obs
    ff.FigmaEye = Encoded
    assert len(ff.figma_screens(URL, ["1:1"], tmp_path)) == 1
