"""Small machines for specs: examples/basic, copied and changed."""

import shutil
import textwrap
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

EXAMPLES = Path(__file__).parents[1] / "examples"
# never what a game running in an example keeps (data/, log/), nor Python's caches: another worker
# importing the example writes them as it's copied, and a .pyc half written can't be
NOT_COPIED = shutil.ignore_patterns("data", "log", "__pycache__")


def has_a_screen() -> bool:
    """Whether pyglet has a screen: not on a Mac whose display sleeps (where even some of
    pyglet's sound needs one), nor on Linux without one (CI runs the specs in xvfb-run)."""
    import pyglet

    try:
        return bool(pyglet.display.get_display().get_screens())
    except Exception:  # noqa: BLE001  pyglet's errors differ by platform
        return False


def needs_a_screen() -> None:
    """Skips a spec with nothing for pyglet to draw on."""
    import pytest

    if not has_a_screen():
        pytest.skip("no screen to draw on")


def basic_machine(tmp_path: Path, edit: Callable[[dict[str, Any]], None] | None = None,
                  files: dict[str, str] | None = None, example: str = "basic") -> Path:
    """A copy of an example (basic by default): ``edit`` changes its machine.yaml; ``files`` adds or
    replaces files."""
    folder = tmp_path / "machine"
    shutil.copytree(EXAMPLES / example, folder, ignore=NOT_COPIED)
    if edit:
        path = folder / "config" / "machine.yaml"
        config = yaml.safe_load(path.read_text())
        edit(config)
        path.write_text(yaml.safe_dump(config, sort_keys=False))
    for name, text in (files or {}).items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(textwrap.dedent(text))
    return folder
