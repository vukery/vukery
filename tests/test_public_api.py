"""The public API, against the docs: everything a game can import, and every public method and
property of what it gets (a part's too, as its mode runs), is in code on a page about it, and has a
docstring."""

import annotationlib
import importlib
import inspect
import re
import sys
from collections.abc import Iterator
from functools import cache
from pathlib import Path

from vukery.core.groups import Part, Running, RunningBank
from vukery.core.log import Logs
from vukery.core.modes import Mode
from vukery.core.music import Playing
from vukery.core.mystery import Mystery, SpinningMystery
from vukery.core.shows import Show
from vukery.devices.ball_save import BallSave
from vukery.devices.multiball_lock import MultiballLock
from vukery.devices.parts import AddABall
from vukery.media.scenes import Actor
from vukery.modes import Coin
from vukery.testing import expect

DOCS = Path(__file__).parents[1] / "docs"

# what a game imports from
MODULES = ("vukery", "vukery.shows", "vukery.media.scenes", "vukery.modes", "vukery.testing")

# where each module's classes are described
PAGES = {
    "vukery.core.modes": (
        "modes/index.md",
        "modes/scoring.md",
        "media/scenes.md",
        "media/shows.md",
        "media/sound.md",
        "devices/lights.md",
        "devices/segment-displays.md",
        "hardware/serial-ports.md",
    ),
    "vukery.core.log": ("running/logging.md",),
    "vukery.core.groups": ("modes/groups.md",),
    "vukery.core.carousel": ("modes/carousels.md",),
    "vukery.core.extra_ball": ("modes/extra-balls.md",),
    "vukery.core.music": ("media/sound.md",),
    "vukery.core.mystery": ("modes/mystery.md",),
    "vukery.core.shows": ("media/shows.md",),
    "vukery.core.skill_shot": ("modes/skill-shots.md",),
    "vukery.devices.ball_hold": ("devices/ball-holds.md",),
    "vukery.devices.ball_save": ("devices/ball-saves.md",),
    "vukery.devices.multiball": ("devices/multiballs.md",),
    "vukery.devices.multiball_lock": ("devices/multiballs.md", "devices/ball-holds.md"),
    "vukery.devices.parts": (
        "devices/ball-holds.md",
        "devices/ball-saves.md",
        "devices/multiballs.md",
    ),
    "vukery.media.scenes": ("media/scenes.md",),
    "vukery.modes.attract": ("modes/built-in/attract-and-game.md",),
    "vukery.modes.game": ("modes/built-in/attract-and-game.md",),
    "vukery.modes.final_scores": ("modes/built-in/attract-and-game.md",),
    "vukery.modes.bonus": ("modes/built-in/bonus.md",),
    "vukery.modes.credits": ("modes/built-in/credits.md",),
    "vukery.modes.high_score": ("modes/built-in/high-score.md",),
    "vukery.modes.info_lights": ("modes/built-in/info-lights.md",),
    "vukery.modes.maintenance": ("modes/built-in/maintenance.md",),
    "vukery.modes.match": ("modes/built-in/match.md",),
    "vukery.modes.replay": ("modes/built-in/replay.md",),
    "vukery.modes.tilt": ("modes/built-in/tilt.md",),
    "vukery.testing": ("testing/index.md", "testing/writing-specs.md", "testing/examples.md"),
}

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
    Logs: {"configure_logging"},
    Show: {"load", "steps"},                                             # played by a mode
    Actor: {"to_data"},                                                  # sent to the display
    BallSave: {"timer_start"},                                           # timer_start_events
    MultiballLock: {"count_from_none", "is_keeping", "variable"},        # its part's
    AddABall: {"settings"},                                              # its device's config
    Coin: {"name"},                                                      # shown in audits
}


BLOCK = re.compile(r"^ *```.*?^ *```", re.DOTALL | re.MULTILINE)


def code(page: str) -> str:
    """What a page shows in code: its code blocks and its `spans`."""
    text = (DOCS / page).read_text()
    spans = re.findall(r"`([^`\n]+)`", BLOCK.sub("", text))
    return "\n".join(BLOCK.findall(text) + spans)


@cache
def everywhere() -> str:
    return "\n".join(code(str(path.relative_to(DOCS))) for path in DOCS.rglob("*.md"))


def is_in(name: str, text: str) -> bool:
    return re.search(rf"\b{re.escape(name)}\b", text) is not None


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
    """Every class a game gets, and what parts become as their mode runs."""
    found = {value for _, _, value in exported() if inspect.isclass(value)}
    found |= {running(value) for value in list(found) if issubclass(value, Part)}
    return found | {type(expect(None))}


def is_vukerys_own(cls: type, name: str) -> bool:
    return any(issubclass(cls, owner) and name in names for owner, names in VUKERYS_OWN.items())


def members(cls: type) -> Iterator[tuple[type, str]]:
    """Each public method and property, with the class that first defines it (an override is
    described with what it overrides)."""
    found = {}
    for owner in cls.__mro__:
        if not owner.__module__.startswith("vukery"):
            continue
        for name, value in vars(owner).items():
            is_member = inspect.isfunction(value) or isinstance(value, property | classmethod)
            if name[0] != "_" and is_member and not is_vukerys_own(cls, name):
                found[name] = owner
    for name, owner in found.items():
        yield owner, name


def docstring(cls: type, name: str) -> str:
    """Its own, or what it overrides' (``inspect.getdoc`` looks there)."""
    value = inspect.getattr_static(cls, name)
    value = value.fget if isinstance(value, property) else getattr(cls, name)
    return inspect.getdoc(value) or ""


def is_dataclasss_own(cls: type) -> bool:
    """A dataclass without one gets its signature as its docstring."""
    return (cls.__doc__ or "").startswith(f"{cls.__name__}(")


def describe_the_public_api():
    def it_names_everything_a_game_can_import():
        named = everywhere()
        missing = [f"{module}.{name}" for module, name, _ in exported() if not is_in(name, named)]
        expect(missing).to_equal([])

    def it_says_where_each_class_is_described():
        modules = {owner.__module__ for cls in classes() for owner, _ in members(cls)}
        expect(sorted(modules - PAGES.keys())).to_equal([])

    def it_describes_every_public_method_and_property_on_its_page():
        missing = set()
        for cls in classes():
            for owner, name in members(cls):
                pages = PAGES.get(owner.__module__, ())
                if not any(is_in(name, code(page)) for page in pages):
                    missing.add(f"{owner.__module__}.{owner.__qualname__}.{name}")
        expect(sorted(missing)).to_equal([])

    def it_gives_every_class_a_docstring():
        missing = [
            cls.__qualname__
            for cls in classes()
            if not (cls.__doc__ or "").strip() or is_dataclasss_own(cls)
        ]
        expect(sorted(missing)).to_equal([])

    def it_gives_every_public_method_and_property_a_docstring():
        missing = {
            f"{cls.__qualname__}.{name}"
            for cls in classes()
            for _, name in members(cls)
            if not docstring(cls, name).strip()
        }
        expect(sorted(missing)).to_equal([])
