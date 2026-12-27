"""The public API, and its reference: everything a game can import, and what's public of it.

A class's public members are its methods, properties, settings (its ``ClassVar`` attributes: what
a mode of the game's own sets) and classes, each with the class that first defines it, less what
only vukery calls (``VUKERYS_OWN``). A part counts with what it becomes as its mode runs. The
specs (``tests/test_public_api.py``) check that each is described on its page and has a
docstring.

The reference's pages (``reference/api/`` on the site) list exactly these, for mkdocstrings to
render from the docstrings. The docs' hooks (``scripts/docs_hooks.py``) write them as the site is
built, so they're never out of step with the code.
"""

import annotationlib
import importlib
import inspect
import sys
import textwrap
from collections.abc import Iterator

from vukery.core.errors import RenamedState
from vukery.core.events import Block
from vukery.core.groups import Part, Running, RunningBank
from vukery.core.log import Logs
from vukery.core.modes import Mode, _On
from vukery.core.music import Playing
from vukery.core.mystery import Mystery, SpinningMystery
from vukery.core.shows import Show
from vukery.devices.ball_save import BallSave
from vukery.devices.multiball_lock import MultiballLock
from vukery.devices.parts import AddABall
from vukery.media.scenes import Actor
from vukery.modes import BuiltIn, Coin
from vukery.testing import expect

# what a game imports from
MODULES = ("vukery", "vukery.shows", "vukery.media.scenes", "vukery.modes", "vukery.testing")

# public for vukery's own use: it calls these, a game never does
VUKERYS_OWN = {
    Part: {"bind", "mode_started", "mode_stopped", "scenes", "sounds"},   # a mode runs its parts
    Running: {"start", "stop"},                                          # with its mode
    SpinningMystery: {"start", "stop"},
    Mystery: {"spinning_scenes", "landing_scene"},                       # what its reel shows
    RunningBank: {"hit"},                                                # its switches
    Playing: {"start", "stop", "play", "silence"},                       # the conductor's
    Mode: {                                                              # a mode's machinery
        "has_own_cue",
        "scene_functions",
        "scenes_to_define",
        "sounds_of_parts",
        "will_end_with_ball",
    },
    RenamedState: {"renamed_state"},
    BuiltIn: {"is_optional", "built_in_class"},                          # which kind it is
    Logs: {"configure_logging"},
    Show: {"load", "steps"},                                             # played by a mode
    Actor: {"to_data"},                                                  # sent to the display
    BallSave: {"timer_start"},                                           # timer_start_events
    MultiballLock: {"count_from_none", "is_keeping", "variable"},        # its part's
    AddABall: {"settings"},                                              # its device's config
    Coin: {"name"},                                                      # shown in audits
}


def exported() -> Iterator[tuple[str, str, object]]:
    for module_name in MODULES:
        module = importlib.import_module(module_name)
        for name in module.__all__:
            if not name.startswith("__"):
                yield module_name, name, getattr(module, name)


def running(part: type[Part]) -> type:
    """What a part becomes as its mode runs: what its bind returns."""
    returns = annotationlib.get_annotations(part.bind, format=annotationlib.Format.STRING)["return"]
    return vars(sys.modules[part.bind.__module__])[returns]


def classes() -> set[type]:
    """Every class a game gets: what it imports, what parts become as their mode runs, and what
    ``on``, ``BLOCK`` and ``expect`` are."""
    found = {value for _, _, value in exported() if inspect.isclass(value)}
    found |= {running(value) for value in list(found) if issubclass(value, Part)}
    return found | {_On, Block, type(expect(None))}


def is_vukerys_own(cls: type, name: str) -> bool:
    return any(issubclass(cls, owner) and name in names for owner, names in VUKERYS_OWN.items())


def settings(owner: type) -> list[str]:
    annotations = annotationlib.get_annotations(owner, format=annotationlib.Format.STRING)
    return [name for name, annotation in annotations.items() if annotation.startswith("ClassVar")]


def is_member(name: str, value: object) -> bool:
    is_function = inspect.isfunction(value) or isinstance(value, property | classmethod)
    return name[0] != "_" and (is_function or inspect.isclass(value))


def members(cls: type) -> Iterator[tuple[type, str]]:
    """Each public member, with the class that first defines it (an override is described with
    what it overrides): its settings first, then the rest in the order they're written."""
    found: dict[str, type] = {}
    for owner in cls.__mro__:
        if owner.__module__.startswith("vukery"):
            names = settings(owner) + [name for name, value in vars(owner).items()
                                       if is_member(name, value)]
            found |= {name: owner for name in names if name[0] != "_"}
    for name, owner in found.items():
        if not is_vukerys_own(cls, name):
            yield owner, name


# --- the reference's pages

PAGES = {
    "modes.md": (
        "Modes",
        """A mode, its settings and what it does for game code; `on`, which attaches its
        methods to events and switches; and what it scores. [Modes](../../modes/index.md) and
        [Scoring and blocking](../../modes/scoring.md) say how they're used.""",
        ("vukery.Mode", "vukery.on", "vukery.Score", "vukery.Award", "vukery.BLOCK"),
    ),
    "parts.md": (
        "Parts",
        """What a mode declares as class attributes, and what each is as its mode runs
        (`self.<name>`). [Groups, banks and ladders](../../modes/groups.md),
        [Mystery awards](../../modes/mystery.md), [Skill shots](../../modes/skill-shots.md),
        [Extra balls](../../modes/extra-balls.md), [Carousels](../../modes/carousels.md) and
        [Sound](../../media/sound.md) say how they're used.""",
        (
            "vukery.Bank",
            "vukery.Counter",
            "vukery.Ladder",
            "vukery.Mystery",
            "vukery.Prize",
            "vukery.SkillShot",
            "vukery.ExtraBall",
            "vukery.Carousel",
            "vukery.Music",
        ),
    ),
    "ball-devices.md": (
        "Ball devices",
        """The ball devices a mode declares, and what each is as its mode runs.
        [Ball holds](../../devices/ball-holds.md), [Multiballs](../../devices/multiballs.md) and
        [Ball saves](../../devices/ball-saves.md) say how they're used.""",
        (
            "vukery.Multiball",
            "vukery.AddABall",
            "vukery.MultiballLock",
            "vukery.BallHold",
            "vukery.BallSave",
        ),
    ),
    "shows-and-scenes.md": (
        "Shows and scenes",
        """`vukery.shows`, for a mode's light shows, and `vukery.media.scenes`, for what
        its displays show. [Shows](../../media/shows.md) and [Scenes](../../media/scenes.md) say
        how they're used.""",
        (
            "vukery.shows.show",
            "vukery.shows.step",
            "vukery.shows.HOLD",
            "vukery.shows.lit",
            "vukery.shows.unlit",
            "vukery.shows.flash",
            "vukery.shows.frames",
            "vukery.media.scenes.scene",
            "vukery.media.scenes.Scene",
            "vukery.media.scenes.Text",
            "vukery.media.scenes.Image",
            "vukery.media.scenes.Video",
        ),
    ),
    "built-in-modes.md": (
        "Built-in modes",
        """`vukery.modes`: each built-in mode's own settings and methods, for a game's
        subclass to change (all of [Mode](modes.md)'s are theirs too).
        [Built-in modes](../../modes/built-in/index.md) says how each works.""",
        (
            "vukery.modes.BuiltIn",
            "vukery.modes.Attract",
            "vukery.modes.Game",
            "vukery.modes.FinalScores",
            "vukery.modes.Bonus",
            "vukery.modes.Entry",
            "vukery.modes.Credits",
            "vukery.modes.Coin",
            "vukery.modes.HighScore",
            "vukery.modes.InfoLights",
            "vukery.modes.Match",
            "vukery.modes.Replay",
            "vukery.modes.Tilt",
            "vukery.modes.Moment",
            "vukery.modes.Maintenance",
            "vukery.modes.MenuItem",
        ),
    ),
    "testing.md": (
        "Testing",
        """`vukery.testing`: `expect`, and the `game` a spec takes.
        [Writing specs](../../testing/writing-specs.md) says how they're used.""",
        ("vukery.testing.expect", "vukery.testing.GameRig"),
    ),
}

HEADINGS = {"vukery.on": "on", "vukery.BLOCK": "BLOCK"}


def found(path: str) -> object:
    module, name = path.rsplit(".", 1)
    return getattr(importlib.import_module(module), name)


def where(cls: type) -> str:
    return f"{cls.__module__}.{cls.__qualname__}"


def directive(path: str, cls: type | None, heading: str | None = None) -> str:
    lines = [f"::: {path}"]
    options = []
    if heading:
        options += [f"heading: {heading!r}", f"toc_label: {heading!r}"]
    if cls is not None:
        names = [name for owner, name in members(cls) if not shown_with_mode(cls, owner)]
        none = ["members: false", "inherited_members: false"]
        options += ["members:", *(f"  - {name}" for name in names)] if names else none
    if options:
        lines += ["    options:", *(f"      {option}" for option in options)]
    return "\n".join(lines)


def shown_with_mode(cls: type, owner: type) -> bool:
    """A built-in mode's members that are Mode's: described once, with Mode."""
    return cls is not Mode and issubclass(cls, Mode) and owner in Mode.__mro__


def entries(path: str) -> Iterator[str]:
    value = found(path)
    if path in HEADINGS:
        yield directive(where(type(value)), type(value), HEADINGS[path])
    elif inspect.isclass(value):
        yield directive(path, value)
        if issubclass(value, Part):
            as_running = f"{value.__name__}, as its mode runs"
            yield directive(where(running(value)), running(value), as_running)
    elif path == "vukery.testing.expect":
        yield directive(path, None)
        yield directive(where(type(expect(None))), type(expect(None)), "expect(...)")
    else:
        yield directive(path, None)


def page(title: str, intro: str, paths: tuple[str, ...]) -> str:
    found = [entry for path in paths for entry in entries(path)]
    blocks = [f"# {title}", textwrap.fill(" ".join(intro.split()), 100), *found]
    return "\n\n".join(blocks) + "\n"


def pages() -> dict[str, str]:
    """Each page, by its name in ``reference/api/``."""
    return {name: page(*parts) for name, parts in PAGES.items()}
