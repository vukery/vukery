"""Fonts: the system's, and a machine's own in ``assets/fonts/``, by name.

A text's font is a **name**:

- a font file in ``assets/fonts/``, by its file name without the extension
  (``assets/fonts/stencil.ttf`` is ``"stencil"``), which wins;
- or a font family installed on the computer (``"DejaVu Sans"``,
  ``"Helvetica"``). ``vuk what fonts`` lists them, ready to copy.

Where a text gets its font, first found: the ``Text``'s ``font``, its scene's
(or the scene around it), its mode's ``font``, then ``media: font:``. With
none, the media controller's default. A name that isn't found anywhere falls
back the same way, with a warning in the log.

``font = "default"`` (``DEFAULT``) asks for the media controller's default by name, skipping
``media: font:``: plain text, whatever the game's own font looks like. Maintenance does.

Family names are read from the font files themselves (their ``name``
table), so nothing here needs pyglet: the engine and ``vuk what`` use it too. So are a machine's
own fonts' weight and slant (their ``OS/2`` table): the media controller draws each with exactly
those, so a bold-only font is drawn bold everywhere (Linux's fontconfig, asked for a regular
weight, would pick another family instead).
"""

import os
import struct
import sys
from collections.abc import Iterator
from pathlib import Path

from vukery.core.errors import ConfigError

DEFAULT = "default"                  # the media controller's own font
FONT_FILES = (".ttf", ".otf", ".ttc", ".otc")
TYPOGRAPHIC_FAMILY, FAMILY = 16, 1   # name IDs: "Helvetica Neue" (16), "Helvetica Neue Light" (1)
# pyglet's names for the OS/2 table's weights, 100 to 900
WEIGHTS = (
    "thin",
    "extralight",
    "light",
    "normal",
    "medium",
    "semibold",
    "bold",
    "extrabold",
    "ultrabold",
)
UPRIGHT = ("normal", False)          # a font with no OS/2 table: its weight, and not italic
WEIGHT_AT, SELECTION_AT = 4, 62      # in the OS/2 table: usWeightClass, and fsSelection
ITALIC = 0x0001                      # fsSelection's italic bit


def system_font_folders() -> list[Path]:
    """Where this computer keeps its fonts (the folders pyglet's font libraries look in)."""
    home = Path.home()
    match sys.platform:
        case "darwin":
            return [
                Path("/System/Library/Fonts"),
                Path("/Library/Fonts"),
                home / "Library" / "Fonts",
            ]
        case _:   # Linux: fontconfig's folders
            data = Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share"))
            return [
                Path("/usr/share/fonts"),
                Path("/usr/local/share/fonts"),
                data / "fonts",
                home / ".fonts",
            ]


def font_files(folder: Path) -> Iterator[Path]:
    """The font files in a folder and the folders inside it."""
    if not folder.is_dir():
        return
    for path in sorted(folder.rglob("*")):
        if path.suffix.lower() in FONT_FILES and path.is_file():
            yield path


def families(path: Path) -> list[str]:
    """The family names in a font file (several in a collection), or none if it can't be read."""
    try:
        data = path.read_bytes()
    except OSError:
        return []
    try:
        found = [name for offset in _offsets(data) if (name := _family(data, offset))]
    except struct.error, IndexError, UnicodeDecodeError:
        return []
    return list(dict.fromkeys(found))


def _offsets(data: bytes) -> tuple[int, ...]:
    """Where each font in the file starts: a collection's several, or one at the start."""
    if data[:4] != b"ttcf":
        return (0,)
    count = struct.unpack_from(">I", data, 8)[0]
    return struct.unpack_from(f">{count}I", data, 12)


def _family(data: bytes, offset: int) -> str | None:
    """One font's family name: its typographic family if it has one, else its family."""
    table = _table(data, offset, b"name")
    if table is None:
        return None

    names = _names(data, table)
    return names.get(TYPOGRAPHIC_FAMILY) or names.get(FAMILY)


def _table(data: bytes, offset: int, tag: bytes) -> int | None:
    """Where one font's table ``tag`` starts in the file, or None if it hasn't one."""
    tables = struct.unpack_from(">H", data, offset + 4)[0]
    for i in range(tables):
        found, _, table, _ = struct.unpack_from(">4sIII", data, offset + 12 + 16 * i)
        if found == tag:
            return table
    return None


def style(path: Path) -> tuple[str, bool]:
    """A font file's weight, as pyglet names it (``"bold"``), and whether it's italic: its first
    font's, from its ``OS/2`` table. Normal and upright if it has none, or can't be read."""
    try:
        found = _weight_and_selection(path.read_bytes())
    except OSError, struct.error, IndexError:
        return UPRIGHT
    if found is None:
        return UPRIGHT

    weight, selection = found
    hundreds = min(max(round(weight / 100), 1), len(WEIGHTS))
    return WEIGHTS[hundreds - 1], bool(selection & ITALIC)


def _weight_and_selection(data: bytes) -> tuple[int, int] | None:
    """The first font's usWeightClass and fsSelection, or None if it has no OS/2 table."""
    table = _table(data, _offsets(data)[0], b"OS/2")
    if table is None:
        return None

    weight = struct.unpack_from(">H", data, table + WEIGHT_AT)[0]
    selection = struct.unpack_from(">H", data, table + SELECTION_AT)[0]
    return weight, selection


def _names(data: bytes, table: int) -> dict[int, str]:
    """A name table's family names, by name ID, preferring English (Windows, then Mac, records)."""
    best: dict[int, tuple[int, str]] = {}
    for name_id, ranked in _records(data, table):
        if name_id not in best or ranked[0] < best[name_id][0]:
            best[name_id] = ranked
    return {name_id: text for name_id, (_, text) in best.items()}


def _records(data: bytes, table: int) -> Iterator[tuple[int, tuple[int, str]]]:
    """A name table's family names it reads, each with how much it's preferred."""
    count, strings = struct.unpack_from(">HH", data, table + 2)
    for i in range(count):
        platform, encoding, language, name_id, length, at = struct.unpack_from(
            ">6H",
            data,
            table + 6 + 12 * i,
        )
        if name_id not in (FAMILY, TYPOGRAPHIC_FAMILY):
            continue
        raw = data[table + strings + at : table + strings + at + length]
        ranked = _ranked(platform, encoding, language, raw)
        if ranked is not None and ranked[1]:
            yield name_id, ranked


def _ranked(platform: int, encoding: int, language: int, raw: bytes) -> tuple[int, str] | None:
    """A name record's text, and how much it's preferred (0 best): English, Windows then Mac.
    None: a record it doesn't read."""
    match platform, encoding, language:
        case (3, 1 | 10, 0x409):
            return 0, raw.decode("utf-16-be")
        case (1, 0, 0):
            return 1, raw.decode("mac_roman")
        case (0, _, _) | (3, 1 | 10, _):
            return 2, raw.decode("utf-16-be")
        case _:
            return None


def system_fonts(folders: list[Path] | None = None) -> list[str]:
    """Every font family on this computer, sorted (not the hidden ones, named with a leading
    dot)."""
    names = {
        name
        for folder in (system_font_folders() if folders is None else folders)
        for path in font_files(folder)
        for name in families(path)
        if not name.startswith(".")
    }
    return sorted(names, key=str.casefold)


def machine_fonts(game_dir: Path) -> dict[str, Path]:
    """A machine's own fonts, ``assets/fonts/``: name (the file name, no extension) → file."""
    return {path.stem: path for path in font_files(game_dir / "assets" / "fonts")}


def to_data(game_dir: Path) -> dict[str, dict[str, str | bool]]:
    """What a media controller needs for a machine's own fonts: each one's file, family name,
    weight and whether it's italic."""
    found: dict[str, dict[str, str | bool]] = {}
    for name, path in machine_fonts(game_dir).items():
        if not (names := families(path)):
            raise ConfigError(
                f"assets/fonts/{path.name}: not a font vukery can read (use a .ttf or .otf file)"
            )
        weight, is_italic = style(path)
        found[name] = {
            "file": str(path),
            "family": names[0],
            "weight": weight,
            "is_italic": is_italic,
        }
    return found
