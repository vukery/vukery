"""vukery: a very opinionated pinball framework based on the Mission Pinball Framework.

Game code needs only this::

    from vukery import BLOCK, Award, Bank, Ladder, Mode, Score, on
    from vukery import BallHold, BallSave, Multiball, Music, Mystery, Prize

Its scenes are written with ``vukery.media.scenes``, and its shows with ``vukery.shows``.
"""

import tomllib
from pathlib import Path

from vukery.core.carousel import Carousel
from vukery.core.events import BLOCK
from vukery.core.extra_ball import ExtraBall
from vukery.core.groups import Bank, Counter, Ladder
from vukery.core.modes import Mode, on
from vukery.core.music import Music
from vukery.core.mystery import Mystery, Prize
from vukery.core.scoring import Award, Score
from vukery.core.shot import Shot
from vukery.core.skill_shot import SkillShot
from vukery.devices.parts import AddABall, BallHold, BallSave, Multiball, MultiballLock


def _version(here: Path | None = None) -> str:
    """The single source is pyproject.toml. Running from a checkout (an editable install),
    read it there: the installed metadata keeps the version it had when it was installed.
    ``here``: vukery's own folder."""
    here = here or Path(__file__).resolve().parent
    return _checkout_version(here) or _installed_version(here) or "0.0.0+unknown"


def _checkout_version(here: Path) -> str | None:
    source = here.parent / "pyproject.toml"
    if not source.is_file():
        return None
    project = tomllib.loads(source.read_text()).get("project", {})
    if project.get("name") == "vukery" and "version" in project:
        return str(project["version"])
    return None


def _installed_version(here: Path) -> str | None:
    """Installed: its metadata, read straight from the file (importlib.metadata takes a third of
    a second to import on a small computer, and every vukery process starts with this)."""
    for metadata in here.parent.glob("vukery-*.dist-info/METADATA"):
        for line in metadata.read_text().splitlines():
            if line.startswith("Version: "):
                return line.removeprefix("Version: ").strip()
            if not line:
                break                      # the headers are over
    return None


__version__ = _version()

__all__ = [
    "BLOCK",
    "AddABall",
    "Award",
    "BallHold",
    "BallSave",
    "Bank",
    "Carousel",
    "Counter",
    "ExtraBall",
    "Ladder",
    "Mode",
    "Multiball",
    "MultiballLock",
    "Music",
    "Mystery",
    "Prize",
    "Score",
    "Shot",
    "SkillShot",
    "__version__",
    "on",
]
