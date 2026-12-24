"""Images: a machine's pictures in ``assets/images/``, by file name, for scenes' ``Image`` actors.

An image is a **name**: ``assets/images/attract.png`` is ``"attract"``. PNG
and JPEG files work. The engine reads each one's size in pixels from the file
itself (so nothing here needs pyglet), and tells media controllers where the
files are and how big they are, so an image keeps its proportions.
"""

import re
import string
import struct
from collections.abc import Iterable
from pathlib import Path

from vukery.core.assets import ARTWORK, IMAGE_FILES
from vukery.core.errors import ConfigError

PNG = b"\x89PNG\r\n\x1a\n"
# SOFn
JPEG_FRAMES = frozenset(
    {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
)


def size(path: Path) -> tuple[int, int] | None:
    """An image file's width and height in pixels, or None if it isn't a PNG or JPEG vukery can
    read."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    try:
        return _size(data)
    except struct.error:
        return None


def _size(data: bytes) -> tuple[int, int] | None:
    if data[:8] == PNG and data[12:16] == b"IHDR":
        width, height = struct.unpack_from(">II", data, 16)
        return _sized(width, height)
    if data[:2] == b"\xff\xd8":
        return _jpeg_size(data)
    return None


def _sized(width: int, height: int) -> tuple[int, int] | None:
    return (width, height) if width and height else None


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    """A JPEG's size, from its frame header (the first SOFn segment)."""
    at = 2
    while at + 4 <= len(data):
        if data[at] != 0xFF:
            return None
        marker = data[at + 1]
        if marker in JPEG_FRAMES:
            height, width = struct.unpack_from(">HH", data, at + 5)
            return _sized(width, height)
        at += _segment_length(data, at, marker)
    return None


def _segment_length(data: bytes, at: int, marker: int) -> int:
    """How far it is to the next marker."""
    if marker == 0xFF:          # padding
        return 1
    if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:   # no length
        return 2
    return 2 + struct.unpack_from(">H", data, at + 2)[0]


def machine_images(game_dir: Path) -> dict[str, Path]:
    """A machine's images, ``assets/images/``: name (the file name, no extension) → file."""
    folder = game_dir / "assets" / "images"
    if not folder.is_dir():
        return {}
    return {
        path.stem: path
        for path in sorted(folder.iterdir())
        if path.is_file() and path.suffix.lower() in IMAGE_FILES
    }


def to_data(game_dir: Path) -> dict[str, dict[str, object]]:
    """What a media controller needs for each image it can read: its file, width and height, and
    whether it's ``vuk me``'s artwork (loaded only if a scene shows it)."""
    found: dict[str, dict[str, object]] = {}
    for name, path in machine_images(game_dir).items():
        if (pixels := size(path)) is not None:
            found[name] = {
                "file": str(path),
                "width": pixels[0],
                "height": pixels[1],
                "is_artwork": name in ARTWORK,
            }
    return found


def _check_name_from_values(name: str, readable: Iterable[str], where: str) -> None:
    """``fuel-{player.level_fuel}`` is only known as it's drawn, but some image has to fit it."""
    try:
        parts = list(string.Formatter().parse(name))
    except ValueError as e:
        raise ConfigError(f"{where} shows image {name!r}, which isn't a name: {e}") from e

    pattern = "".join(
        re.escape(text) + ("" if value is None else ".+")
        for text, value, _, _ in parts
    )
    if not any(re.fullmatch(pattern, image) for image in readable):
        raise ConfigError(f"{where} shows image {name!r}, but nothing in assets/images/ fits that")


def check(game_dir: Path, wanted: set[str], where: str) -> None:
    """Refuse images a scene shows that aren't in ``assets/images/``, or that vukery can't read."""
    readable = to_data(game_dir)
    files = machine_images(game_dir)
    for name in sorted(wanted - set(readable)):
        if "{" in name:
            _check_name_from_values(name, readable, where)
            continue

        if name in files:
            raise ConfigError(
                f"{where} shows image {name!r}, but assets/images/{files[name].name} "
                "isn't an image vukery can read (use a .png or .jpg file)"
            )
        raise ConfigError(
            f"{where} shows image {name!r}, which isn't in assets/images/ (an image is a .png or "
            ".jpg there, named without its extension)"
        )
