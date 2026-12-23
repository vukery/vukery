"""vukery: a very opinionated pinball framework based on the Mission Pinball Framework.

Game code needs only this::

    from vukery import BLOCK, Award, Bank, Ladder, Mode, Score, on
    from vukery import BallHold, BallSave, Multiball, Music

Its scenes are written with ``vukery.media.scenes``, and its shows with ``vukery.shows``.
"""

import tomllib
from pathlib import Path

from vukery.core.events import BLOCK
from vukery.core.groups import Bank, Ladder
from vukery.core.modes import Mode, on
from vukery.core.music import Music
from vukery.core.scoring import Award, Score
from vukery.devices.parts import BallHold, BallSave, Multiball


def _version(here: Path | None = None) -> str:
    """The single source is pyproject.toml. Running from a checkout (an editable install),
    read it there: the installed metadata keeps the version it had when it was installed.
    ``here``: vukery's own folder."""
    here = here or Path(__file__).resolve().parent
    source = here.parent / "pyproject.toml"
    if source.is_file():
        project = tomllib.loads(source.read_text()).get("project", {})
        if project.get("name") == "vukery" and "version" in project:
            return str(project["version"])

    # installed: its metadata, read straight from the file (importlib.metadata takes a third of
    # a second to import on a small computer, and every vukery process starts with this)
    for metadata in here.parent.glob("vukery-*.dist-info/METADATA"):
        for line in metadata.read_text().splitlines():
            if line.startswith("Version: "):
                return line.removeprefix("Version: ").strip()
            if not line:
                break                      # the headers are over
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
