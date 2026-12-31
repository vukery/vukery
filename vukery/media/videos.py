"""Videos: a machine's clips in ``assets/videos/``, by file name, for scenes' ``Video`` actors.

A video is a **name**: ``assets/videos/intro.mp4`` is ``"intro"``. MP4 and MOV
files work (they're the same container). The engine reads each one's size from
the file itself, as it does for images, so it needs no media library. Media
controllers play the picture; a video's own sound isn't played.
"""

import struct
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

from vukery.core.assets import missing, named_files
from vukery.core.errors import ConfigError

VIDEO_FILES = (".mp4", ".m4v", ".mov")
CONTAINERS = (b"moov", b"trak")


def size(path: Path) -> tuple[int, int] | None:
    """A video's width and height in pixels, or None if it isn't one vukery can read."""
    try:
        with path.open("rb") as file:
            return _size(_movie(file.read(16), path))
    except OSError, struct.error:
        return None


def _movie(start: bytes, path: Path) -> bytes:
    """The ``moov`` box, which describes the video. The pictures themselves stay on disk."""
    if start[4:8] not in (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"):
        return b""
    end = path.stat().st_size
    with path.open("rb") as file:
        for kind, length, header in _file_boxes(file, end):
            if kind == b"moov":
                return file.read(length - header)
    return b""


def _file_boxes(file: BinaryIO, end: int) -> Iterator[tuple[bytes, int, int]]:
    """A file's boxes, read up to the end of each one's header: its kind, length and header's
    length. A broken one ends them."""
    at = 0
    while at + 8 <= end:
        kind, length, header = _box(file, at, end)
        if length < header:
            return
        yield kind, length, header
        at += length


def _box(file: BinaryIO, at: int, end: int) -> tuple[bytes, int, int]:
    file.seek(at)
    length, kind = struct.unpack(">I4s", file.read(8))
    if length == 1:                   # a long one: its length follows
        return kind, struct.unpack(">Q", file.read(8))[0], 16
    if length == 0:                   # the rest of the file
        return kind, end - at, 8
    return kind, length, 8


def _boxes(data: bytes) -> Iterator[tuple[bytes, bytes]]:
    at = 0
    while at + 8 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, at)
        if length < 8:
            return
        yield kind, data[at + 8 : at + length]
        at += length


def _size(movie: bytes) -> tuple[int, int] | None:
    """From the first track that has a size: a sound track's is 0 by 0."""
    for kind, data in _boxes(movie):
        if kind in CONTAINERS and (found := _size(data)) is not None:
            return found
        if kind == b"tkhd":
            width, height = (number >> 16 for number in struct.unpack(">II", data[-8:]))
            if width and height:
                return width, height
    return None


def machine_videos(game_dir: Path) -> dict[str, Path]:
    """A machine's videos, ``assets/videos/`` and folders in it: name (the file name, no
    extension) → file."""
    return named_files(game_dir, "videos", VIDEO_FILES)


def to_data(game_dir: Path) -> dict[str, dict[str, object]]:
    """What a media controller needs for each video it can read: its file, width and height."""
    found: dict[str, dict[str, object]] = {}
    for name, path in machine_videos(game_dir).items():
        if (pixels := size(path)) is not None:
            found[name] = {"file": str(path), "width": pixels[0], "height": pixels[1]}
    return found


def check(game_dir: Path, wanted: set[str], where: str, will_stand_in: bool = False) -> None:
    """Refuse videos a scene shows that aren't in ``assets/videos/``, or that vukery can't read.
    ``will_stand_in``: one that isn't there is only a warning (development and test)."""
    files = machine_videos(game_dir)
    for name in sorted(wanted - set(to_data(game_dir))):
        if name in files:
            raise ConfigError(
                f"{where} shows video {name!r}, but assets/videos/{files[name].name} "
                "isn't a video vukery can read (use an .mp4 or .mov file)"
            )
        missing(
            f"{where} shows video {name!r}, which isn't in assets/videos/ (a video is an .mp4 or "
            ".mov there, named without its extension)",
            will_stand_in,
        )
