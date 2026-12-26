"""Finding and loading a game's modes: vukery's built-in ones, and every folder in its
``modes/``, each a ``mode.py``."""

from __future__ import annotations

import hashlib
import importlib
import sys
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

from vukery.core.errors import ConfigError
from vukery.core.modes import Mode
from vukery.core.shows import seconds
from vukery.modes.attract import Attract
from vukery.modes.bonus import Bonus
from vukery.modes.built_in import BuiltIn, resolve
from vukery.modes.credits import Credits
from vukery.modes.final_scores import FinalScores
from vukery.modes.game import Game
from vukery.modes.high_score import HighScore
from vukery.modes.info_lights import InfoLights
from vukery.modes.maintenance import Maintenance, MaintenanceDoor
from vukery.modes.match import Match
from vukery.modes.replay import Replay
from vukery.modes.tilt import Tilt

if TYPE_CHECKING:
    from vukery.core.machine import Machine

BUILT_IN_MODES: tuple[type[BuiltIn], ...] = (Attract, FinalScores, Game)   # always loaded
# when listed in modes:
OPTIONAL_MODES: dict[str, type[BuiltIn]] = {
    mode.name: mode for mode in (Bonus, Credits, HighScore, InfoLights, Match, Replay, Tilt)
}


def load_modes(machine: Machine) -> None:
    """vukery's core modes, the optional built-in ones listed in ``modes:``, and every mode
    in the game's ``modes/`` folder. A folder named for a built-in mode customizes it (or, if
    optional, replaces it)."""
    game_dir = machine.config.game_dir
    folders = game_modes(game_dir)
    check_listed_modes(machine.config.modes, folders)
    mine = _games_own(game_dir, folders)
    # modes/maintenance/ customizes it, when it's on
    maintenance = mine.pop(Maintenance.name, None)
    for mode_class in _mode_classes(machine.config.modes, mine):
        machine.modes.add(mode_class(machine))
    machine.modes.check_tags()
    if machine.is_maintenance_enabled:
        _add_maintenance(machine, maintenance)


def _games_own(game_dir: Path, folders: list[str]) -> dict[str, type[Mode]]:
    package = modes_package(game_dir)
    return {name: load_mode(game_dir, name, package) for name in folders}


def _mode_classes(listed: list[str], mine: dict[str, type[Mode]]) -> list[type[Mode]]:
    """The core modes and the listed optional ones, each as the game customizes it, then the
    game's own."""
    core = [
        resolve(mode, mine.pop(mode.name)) if mode.name in mine else mode
        for mode in BUILT_IN_MODES
    ]
    optional = [
        resolve(OPTIONAL_MODES[name], mine.pop(name, OPTIONAL_MODES[name])) for name in listed
    ]
    return [*core, *optional, *mine.values()]


def _add_maintenance(machine: Machine, customized: type[Mode] | None) -> None:
    mode = (resolve(Maintenance, customized) if customized is not None else Maintenance)(machine)
    assert isinstance(mode, Maintenance)
    machine.modes.add(mode)
    hold = machine.config.section("maintenance").get("hold", 2)
    MaintenanceDoor(machine, mode, seconds(hold, "maintenance: hold"))


# modes/vukery/ is for overrides, and modes/shared/ for what several modes use
NOT_MODES = {"vukery", "shared", "__pycache__"}


def check_mode_folders(game_dir: Path) -> None:
    """Every folder in ``modes/`` is a mode, so each needs a ``mode.py``.

    ``modes/vukery/`` (overrides), ``modes/shared/`` (what several modes use: a
    theme, scenes, helpers), hidden and cache folders, and folders with
    nothing but caches in them (left behind by another branch, e.g. MPF's)
    are skipped; folders inside a mode aren't modes.
    """
    modes = game_dir / "modes"
    if not modes.is_dir():
        return
    missing = sorted(
        folder.name
        for folder in modes.iterdir()
        if folder.is_dir()
        and folder.name not in NOT_MODES
        and not folder.name.startswith(".")
        and not (folder / "mode.py").is_file()
        and not _has_only_caches(folder)
    )
    for name in missing:  # named the old way: say exactly what to rename
        if (modes / name / f"{name}.py").is_file():
            raise ConfigError(
                f"modes: {name}: a mode's main file is mode.py: rename "
                f"{modes / name / f'{name}.py'} to {modes / name / 'mode.py'}"
            )
    if missing:
        raise ConfigError(
            "every folder in modes/ is a mode, with its class in mode.py. No mode.py in: "
            + ", ".join(f"modes/{name}/" for name in missing)
            + ". (Code that several modes use goes in modes/shared/.)"
        )


def game_modes(game_dir: Path) -> list[str]:
    """The game's modes: every folder in ``modes/``, by name (see ``check_mode_folders``)."""
    check_mode_folders(game_dir)
    modes = game_dir / "modes"
    if not modes.is_dir():
        return []
    return sorted(
        folder.name
        for folder in modes.iterdir()
        if folder.is_dir()
        and folder.name not in NOT_MODES
        and not folder.name.startswith(".")
        and not _has_only_caches(folder)
    )


def check_listed_modes(listed: list[str], folders: list[str]) -> None:
    """``modes:`` lists vukery's optional built-in modes, the ones that run only when listed. The
    core ones always run, and the game's own are found in ``modes/``."""
    for name in listed:
        if name not in OPTIONAL_MODES:
            raise ConfigError(_not_listable(name, folders))
    for name in folders:
        if name in OPTIONAL_MODES and name not in listed:
            raise ConfigError(
                f"modes/{name}/ changes vukery's {name} mode, which runs only when listed: "
                f"add {name} to modes:"
            )


def _not_listable(name: str, folders: list[str]) -> str:
    """Why ``name`` doesn't go in ``modes:``."""
    optional = ", ".join(sorted(OPTIONAL_MODES))
    if name == "maintenance":
        return (
            "modes: maintenance is turned on and off with maintenance: enabled, "
            "so leave it out of modes:"
        )
    if name in {mode.name for mode in BUILT_IN_MODES}:
        return (
            f"modes: {name} always runs, so leave it out of modes: (it lists only the "
            f"optional built-in modes: {optional})"
        )
    if name in folders:
        return (
            f"modes: {name} is found in modes/{name}/ on its own, so leave it out of "
            f"modes: (it lists only the optional built-in modes: {optional})"
        )
    return (
        f"modes: {name} isn't one of vukery's optional built-in modes ({optional}). "
        "The game's own modes are the folders in modes/, each with a mode.py"
    )


def _has_only_caches(folder: Path) -> bool:
    """Nothing in it but ``__pycache__`` folders (and empty folders)."""
    return all(path.is_dir() or "__pycache__" in path.parts for path in folder.rglob("*"))


def modes_package(game_dir: Path) -> str:
    """Make the machine's ``modes/`` folder a Python package, and return its name.

    That lets a mode split itself into files and import them
    (``from .scoring import SCORING`` in ``modes/base/mode.py``). Splitting is
    optional: a mode can live in one file. Every machine gets its own package
    name, and its modules are loaded fresh each time the machine starts.
    """
    package = "vukery_modes_" + hashlib.sha1(str(game_dir.resolve()).encode()).hexdigest()[:12]
    for loaded in [m for m in sys.modules if m == package or m.startswith(package + ".")]:
        del sys.modules[loaded]
    module = ModuleType(package)
    module.__path__ = [str(game_dir / "modes")]
    module.__package__ = package
    sys.modules[package] = module
    importlib.invalidate_caches()
    return package


def load_mode(game_dir: Path, name: str, package: str | None = None) -> type[Mode]:
    """Find the ``Mode`` subclass for ``name`` in ``modes/<name>/mode.py``."""
    package = package or modes_package(game_dir)
    path = game_dir / "modes" / name / "mode.py"
    if not path.is_file():
        raise ConfigError(_no_mode_file(game_dir, name, path))
    module = importlib.import_module(f"{package}.{name}.mode")
    found = [
        obj
        for obj in vars(module).values()
        if isinstance(obj, type) and issubclass(obj, Mode) and obj.__module__ == module.__name__
    ]
    return _the_mode(name, path, found)


def _no_mode_file(game_dir: Path, name: str, path: Path) -> str:
    for old in (game_dir / "modes" / name / f"{name}.py", game_dir / "modes" / f"{name}.py"):
        if old.is_file():
            return f"modes: {name}: a mode's main file is mode.py: rename {old} to {path}"
    return f"modes: {name}: no {path}"


def _the_mode(name: str, path: Path, found: list[type[Mode]]) -> type[Mode]:
    """Of the ``Mode`` subclasses a mode's file defines, the one named for the mode."""
    match [cls for cls in found if cls.name == name], found:
        case [mode_class], _:
            return mode_class
        case [], [mode_class]:
            raise ConfigError(
                f"modes: {name}: {path} defines {mode_class.__name__}, whose mode name is "
                f"{mode_class.name!r}. Rename the class or set name = {name!r}."
            )
        case _:
            raise ConfigError(
                f"modes: {name}: expected one Mode subclass named for the mode in {path}"
            )
