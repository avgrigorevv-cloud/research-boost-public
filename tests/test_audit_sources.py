import struct
import zlib

import pytest

from rb.audit.sources import SourceError, folder_screens, run_screens
from rb.report import save_run
from rb.types import Action, Run, StepRecord


def _png(w, h, extra=b""):
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    chunk = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))
    return b"\x89PNG\r\n\x1a\n" + chunk + extra


def _run(tmp_path, shots):
    run = Run(model="m", cli_version="1", mode="html", persona="p", goal="g", target="t", started="now")
    for i, name in shots:
        run.steps.append(StepRecord(index=i, action=Action(type="open"), comment="", note_type="note",
                                    screenshot=tmp_path / name, candidate_count=0, status="ok"))
    save_run(run, tmp_path)


def test_run_screens_dedupes_identical_images(tmp_path):
    (tmp_path / "a.png").write_bytes(_png(10, 10))
    (tmp_path / "b.png").write_bytes(_png(10, 10))
    (tmp_path / "c.png").write_bytes(_png(20, 10))
    _run(tmp_path, [(1, "a.png"), (2, "b.png"), (3, "c.png")])
    screens = run_screens(tmp_path)
    assert [s.id for s in screens] == ["s1", "s2"]
    assert [s.image.name for s in screens] == ["a.png", "c.png"]


def test_run_screens_labels_steps(tmp_path):
    (tmp_path / "a.png").write_bytes(_png(10, 10))
    (tmp_path / "c.png").write_bytes(_png(20, 10))
    _run(tmp_path, [(1, "a.png"), (3, "c.png")])
    assert [s.label for s in run_screens(tmp_path)] == ["шаг 2", "шаг 4"]


def test_run_errors(tmp_path):
    with pytest.raises(SourceError, match="run.json"):
        run_screens(tmp_path)
    _run(tmp_path, [(1, "gone.png")])
    with pytest.raises(SourceError, match="gone.png"):
        run_screens(tmp_path)
    _run(tmp_path, [])
    with pytest.raises(SourceError):
        run_screens(tmp_path)


def test_folder_screens_sorted_and_filtered(tmp_path):
    (tmp_path / "b.PNG").write_bytes(_png(5, 5))
    (tmp_path / "a.png").write_bytes(_png(5, 5))
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / "sub.png").mkdir()
    screens = folder_screens(tmp_path)
    assert [s.label for s in screens] == ["a.png", "b.PNG"]
    assert [s.id for s in screens] == ["s1", "s2"]


def test_empty_folder_raises_source_error(tmp_path):
    (tmp_path / "notes.txt").write_text("x")
    with pytest.raises(SourceError):
        folder_screens(tmp_path)


def test_corrupt_image_raises_source_error_naming_file(tmp_path):
    (tmp_path / "bad.png").write_bytes(b"junk")
    with pytest.raises(SourceError, match="bad.png"):
        folder_screens(tmp_path)


def test_missing_folder_raises_source_error(tmp_path):
    with pytest.raises(SourceError):
        folder_screens(tmp_path / "nope")
    f = tmp_path / "f.png"
    f.write_bytes(_png(1, 1))
    with pytest.raises(SourceError):
        folder_screens(f)


def test_html_screens_scrolls_a_long_page_and_stops_on_a_short_one(tmp_path):
    from rb.audit.sources import html_screens
    long_page = tmp_path / "long.html"
    long_page.write_text("<body style='margin:0'><div style='height:2000px;background:linear-gradient(red,blue)'>x</div></body>")
    short = tmp_path / "short.html"
    short.write_text("<body><h1>Привет</h1></body>")
    many = html_screens(str(long_page), tmp_path / "a")
    assert len(many) == 3 and all(s.image.is_file() for s in many)
    assert len(html_screens(str(short), tmp_path / "b")) == 1
