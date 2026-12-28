import struct
from pathlib import Path

PNG_SIG = b"\x89PNG\r\n\x1a\n"
# SOF markers carry the frame size; C4, C8 and CC share the range but are not frames.
SOF_MARKERS = set(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}


class ImageError(Exception):
    pass


def _png_size(data: bytes) -> tuple[int, int]:
    if len(data) < 24 or data[12:16] != b"IHDR":
        raise ImageError("Повреждённый PNG-файл")
    w, h = struct.unpack(">II", data[16:24])
    return w, h


def _jpeg_size(data: bytes) -> tuple[int, int]:
    i = 2
    n = len(data)
    while i + 4 <= n:
        if data[i] != 0xFF:
            raise ImageError("Повреждённый JPEG-файл")
        marker = data[i + 1]
        if marker == 0xFF:  # fill byte
            i += 1
            continue
        if marker in (0x01, 0xD8) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        length = struct.unpack(">H", data[i + 2:i + 4])[0]
        if marker in SOF_MARKERS:
            if i + 9 > n:
                break
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        if marker == 0xDA:  # start of scan: no frame header found before it
            break
        i += 2 + length
    raise ImageError("Повреждённый JPEG-файл")


def image_size(path: Path) -> tuple[int, int]:
    try:
        data = Path(path).read_bytes()
    except OSError as e:
        raise ImageError(f"Не удалось прочитать файл: {path}") from e
    if data.startswith(PNG_SIG):
        w, h = _png_size(data)
    elif data.startswith(b"\xff\xd8"):
        w, h = _jpeg_size(data)
    else:
        raise ImageError("Поддерживаются только PNG и JPEG")
    if w <= 0 or h <= 0:
        raise ImageError("Нулевой размер картинки")
    return w, h
