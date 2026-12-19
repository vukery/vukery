"""vukery: a very opinionated pinball framework based on the Mission Pinball Framework.

Game code needs only this::

    from vukery import BLOCK, Award, Bank, Ladder, Mode, Score, on
    from vukery import BallHold, BallSave, Multiball, Music

Its scenes are written with ``vukery.media.scenes``, and its shows with ``vukery.shows``.
"""

import tomllib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from vukery.core.events import BLOCK
from vukery.core.groups import Bank, Ladder
from vukery.core.modes import Mode, on
from vukery.core.music import Music
from vukery.core.scoring import Award, Score
from vukery.devices.parts import BallHold, BallSave, Multiball


def _version() -> str:
    """The single source is pyproject.toml. Running from a checkout (an editable install),
    read it there: the installed metadata keeps the version it had when it was installed."""
    source = Path(__file__).resolve().parents[1] / "pyproject.toml"
    if source.is_file():
        project = tomllib.loads(source.read_text()).get("project", {})
        if project.get("name") == "vukery" and "version" in project:
            return str(project["version"])
    try:
        return version("vukery")
    except PackageNotFoundError:
        return "0.0.0+unknown"


__version__ = _version()

__all__ = [
    "BLOCK",
    "Award",
    "BallHold",
    "BallSave",
    "Bank",
    "Ladder",
    "Mode",
    "Multiball",
    "Music",
    "Score",
    "__version__",
    "on",
]
