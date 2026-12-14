"""What a machine's specs are given: ``game``, the game running in the test environment.

A spec takes it by name::

    def it_scores_the_target(game):
        game.start_game()

pytest loads this by itself wherever vukery is installed (``pyproject.toml``: ``pytest11``). Each
spec gets its own, stopped when the spec is over. The game is the folder
the spec's in: the nearest one with a ``config/`` in it. A machine whose
specs need it set up another way defines its own ``game`` in ``conftest.py``,
which takes its place.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from vukery.testing import GameRig


def game_folder(spec: Path) -> Path:
    """The machine folder a spec file belongs to."""
    for folder in spec.parents:
        if (folder / "config").is_dir():
            return folder
    raise LookupError(f"{spec} isn't in a machine folder: none above it has a config/")


@pytest.fixture
def game(request: pytest.FixtureRequest) -> Iterator[GameRig]:
    from vukery.testing import GameRig  # once coverage has started

    rig = GameRig(game_folder(request.path))
    yield rig
    rig.stop()
