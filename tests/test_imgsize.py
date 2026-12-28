import struct
import zlib

import pytest

from rb.imgsize import ImageError, image_size


def _png(w, h):
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    chunk = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))
    return b"\x89PNG\r\n\x1a\n" + chunk


def _jpeg(w, h):
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x00" * 9
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, h, w, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + app0 + sof + b"\xff\xd9"


def test_image_size_png_and_jpeg(tmp_path):
    p = tmp_path / "a.png"
    p.write_bytes(_png(320, 200))
    j = tmp_path / "b.jpg"
    j.write_bytes(_jpeg(640, 480))
    assert image_size(p) == (320, 200)
    assert image_size(j) == (640, 480)


def test_image_size_rejects_garbage(tmp_path):
    g = tmp_path / "g.bin"
    g.write_bytes(b"not an image at all")
    with pytest.raises(ImageError):
        image_size(g)
    t = tmp_path / "t.png"
    t.write_bytes(_png(1, 1)[:12])
    with pytest.raises(ImageError):
        image_size(t)
    with pytest.raises(ImageError):
        image_size(tmp_path / "missing.png")


def _jpeg_with(marker, extra=b"", w=50, h=40):
    sof = bytes([0xFF, marker]) + struct.pack(">HBHHB", 11, 8, h, w, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + extra + sof + b"\xff\xd9"


def test_progressive_jpeg_sof2(tmp_path):
    p = tmp_path / "p.jpg"
    p.write_bytes(_jpeg_with(0xC2))
    assert image_size(p) == (50, 40)


def test_jpeg_large_app1_before_sof(tmp_path):
    app1 = b"\xff\xe1" + struct.pack(">H", 302) + b"\x00" * 300
    p = tmp_path / "e.jpg"
    p.write_bytes(_jpeg_with(0xC0, app1))
    assert image_size(p) == (50, 40)


def test_jpeg_without_sof_before_sos(tmp_path):
    sos = b"\xff\xda" + struct.pack(">H", 4) + b"\x00\x00"
    p = tmp_path / "n.jpg"
    p.write_bytes(b"\xff\xd8" + sos + b"\x00" * 10)
    with pytest.raises(ImageError):
        image_size(p)
