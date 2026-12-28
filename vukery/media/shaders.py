"""Shaders: a machine's GLSL files in ``assets/shaders/``, by file name, for scenes' ``Shader``
actors.

A shader is a **name**: ``assets/shaders/storm.frag`` is ``"storm"`` (``.frag`` or ``.glsl``).
Each is written as Shadertoy's are, a ``mainImage`` function (see ``vukery.mc.shading``). The
engine only finds the files and checks each has one; the graphics card compiles them, in the
media controller, so the engine needs no media library.
"""

import re
from pathlib import Path

from vukery.core.errors import ConfigError

SHADER_FILES = (".frag", ".glsl")
MAIN_IMAGE = re.compile(r"\bvoid\s+mainImage\s*\(")


def machine_shaders(game_dir: Path) -> dict[str, Path]:
    """A machine's shaders, ``assets/shaders/``: name (the file name, no extension) → file."""
    folder = game_dir / "assets" / "shaders"
    if not folder.is_dir():
        return {}
    return {
        path.stem: path
        for path in sorted(folder.iterdir())
        if path.is_file() and path.suffix.lower() in SHADER_FILES
    }


def to_data(game_dir: Path) -> dict[str, dict[str, object]]:
    """What a media controller needs for each shader: its file."""
    return {name: {"file": str(path)} for name, path in machine_shaders(game_dir).items()}


def check(game_dir: Path, wanted: set[str], where: str) -> None:
    """Refuse shaders a scene shows that aren't in ``assets/shaders/``, or that have no
    ``mainImage``."""
    files = machine_shaders(game_dir)
    for name in sorted(wanted):
        if name not in files:
            raise ConfigError(
                f"{where} shows shader {name!r}, which isn't in assets/shaders/ (a shader is a "
                ".frag or .glsl file there, named without its extension)"
            )
        if not MAIN_IMAGE.search(_read(files[name])):
            raise ConfigError(
                f"{where} shows shader {name!r}, but assets/shaders/{files[name].name} has no "
                "mainImage: write it as Shadertoy's are, "
                "void mainImage(out vec4 fragColor, in vec2 fragCoord)"
            )


def _read(path: Path) -> str:
    try:
        return path.read_text()
    except OSError, UnicodeDecodeError:
        return ""
