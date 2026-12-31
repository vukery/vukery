"""vuk out: a table's maps, drawn from its design (``assets/table/design.yaml``), for balls to
roll on in vuk me. Each level's map is drawn again, over the one there.

vuk playground: the design edited in 3D, in vukery-pg's editor: a package of its own, found by
its entry point (``vukery.playground``, named ``editor``), called with the game's folder."""

import sys
from collections.abc import Callable
from importlib.metadata import entry_points
from pathlib import Path

from vukery.core.errors import ConfigError
from vukery.table.design import Design, read
from vukery.table.maps import maps

DESIGN = Path("assets") / "table" / "design.yaml"
PLAYGROUND = "vukery.playground"   # the editor's entry point group: its entry point, editor


def main(game_dir: Path) -> int:
    """Draw each level's map from the game's design, saying what it drew; 1 if it can't."""
    path = game_dir / DESIGN
    design = _design(path)
    if design is None:
        return 1
    for level, image in maps(design).items():
        image.save(path.parent / f"{level}.png")
        print(f"drew {DESIGN.parent / level}.png")
    return 0


def _design(path: Path) -> Design | None:
    """The design at ``path``, or None, having said why there's none."""
    if not path.exists():
        print(f"vuk out: no {DESIGN}: the table's design, to draw its maps from", file=sys.stderr)
        return None
    try:
        return read(path)
    except ConfigError as error:
        print(f"vuk out: {error}", file=sys.stderr)
        return None


def playground(game_dir: Path) -> int:
    """Open the editor on the game's design, if vukery-pg is installed; 1 if it isn't."""
    editor = _editor()
    if editor is None:
        print(
            "vuk playground: the editor is vukery-pg, a package of its own: install it into the "
            'game (uv add --dev "vukery-pg @ git+https://github.com/vukery/vukery-pg@main")',
            file=sys.stderr,
        )
        return 1
    return editor(game_dir)


def _editor() -> Callable[[Path], int] | None:
    """The editor's main, from its entry point: None if nothing installed gives one."""
    found = entry_points(group=PLAYGROUND, name="editor")
    return next((entry.load() for entry in found), None)
