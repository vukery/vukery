"""Where a machine's asset files are: ``assets/{sounds,images,videos,fonts}/``, named by file name.

A machine's own file wins over vukery's: put ``assets/images/playfield.png``
in the machine folder and ``vuk me`` draws it instead of the built-in
playfield. Files are found by name, whatever their extension. Images and videos can be in
folders inside theirs, still named by file name alone.
"""

from pathlib import Path

from vukery.core.errors import ConfigError
from vukery.core.log import get_logger

log = get_logger("assets")

BUILT_IN = Path(__file__).parents[1] / "assets"
IMAGE_FILES = (".png", ".jpg", ".jpeg")
ARTWORK = ("playfield", "backbox")   # the dashboard's two pictures


def find(game_dir: Path, kind: str, name: str, extensions: tuple[str, ...]) -> Path | None:
    """The machine's ``assets/<kind>/<name>.<ext>``, if it has one."""
    folder = game_dir / "assets" / kind
    for extension in extensions:
        for candidate in (folder / f"{name}{extension}", folder / f"{name}{extension.upper()}"):
            if candidate.is_file():
                return candidate
    return None


def artwork(game_dir: Path, name: str) -> tuple[Path, bool]:
    """The picture ``vuk me`` draws for the playfield or backbox, and whether it's the machine's
    own."""
    own = find(game_dir, "images", name, IMAGE_FILES)
    return (own, True) if own is not None else (BUILT_IN / f"{name}.jpg", False)


def named_files(game_dir: Path, kind: str, extensions: tuple[str, ...]) -> dict[str, Path]:
    """The machine's ``assets/<kind>/`` files, in folders inside it too: name (the file name, no
    extension) → file. Two files of one name are refused, as a scene couldn't tell them apart."""
    folder = game_dir / "assets" / kind
    found: dict[str, Path] = {}
    files = sorted(folder.rglob("*")) if folder.is_dir() else []
    for path in (each for each in files if each.is_file()):
        if path.suffix.lower() not in extensions:
            continue
        if (other := found.get(path.stem)) is not None:
            raise ConfigError(
                f"assets/{kind}/ has two files named {path.stem!r}: "
                f"{other.relative_to(folder)} and {path.relative_to(folder)}; rename one"
            )
        found[path.stem] = path
    return found


def missing(problem: str, will_stand_in: bool) -> None:
    """A file the config or a scene names that isn't there. In production it stops the machine; in
    development and test it's a warning, and the media controller plays silence or draws nothing
    in its place, so a game whose media aren't in its repo (MPF games often leave them out) runs."""
    if not will_stand_in:
        raise ConfigError(problem)
    log.warning("%s: nothing in its place (production refuses it)", problem)
