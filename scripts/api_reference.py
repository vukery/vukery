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
import posixpath
import re
import sys
import textwrap
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, cast

from markdown.extensions.toc import slugify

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
from vukery.event_names import POSTS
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
    named = vars(sys.modules[part.bind.__module__])
    if returns in named:
        return named[returns]

    # a part with a type parameter (Shot[R]): what it is by default
    parameters = {parameter.__name__: parameter for parameter in part.__type_params__}
    return parameters[returns].__default__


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
        [Mystery awards](../../modes/mystery.md), [Shots](../../modes/shots.md),
        [Skill shots](../../modes/skill-shots.md),
        [Extra balls](../../modes/extra-balls.md), [Carousels](../../modes/carousels.md) and
        [Sound](../../media/sound.md) say how they're used.""",
        (
            "vukery.Bank",
            "vukery.Counter",
            "vukery.Ladder",
            "vukery.Mystery",
            "vukery.Prize",
            "vukery.Shot",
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
            "vukery.media.scenes.Shader",
            "vukery.media.scenes.Line",
            "vukery.media.scenes.Polygon",
            "vukery.media.scenes.Circle",
            "vukery.media.scenes.Arc",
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


@dataclass(frozen=True)
class Entry:
    """One block of a page: what mkdocstrings renders (``path``), and for a class, its members."""

    path: str
    cls: type | None = None
    heading: str | None = None
    extras: str = ""


def options(entry: Entry, names: list[str]) -> list[str]:
    heading = entry.heading
    chosen = [f"heading: {heading!r}", f"toc_label: {heading!r}"] if heading else []
    if entry.cls is not None:
        none = ["members: false", "inherited_members: false"]
        chosen += ["members:", *(f"  - {name}" for name in names)] if names else none
    return chosen


def directive(path: str, found: list[str]) -> str:
    lines = [f"::: {path}"]
    if found:
        lines += ["    options:", *(f"      {option}" for option in found)]
    return "\n".join(lines)


def shown_with_mode(cls: type, owner: type) -> bool:
    """A built-in mode's members that are Mode's: described once, with Mode."""
    return cls is not Mode and issubclass(cls, Mode) and owner in Mode.__mro__


def sorted_out(entry: Entry, shown: dict[tuple[type, str], str]) -> tuple[list[str], list[str]]:
    """Its members to describe, and links to those an earlier block on the page describes already
    (a ladder's, as its mode runs, are a counter's)."""
    names: list[str] = []
    also: list[str] = []
    for owner, name in members(entry.cls) if entry.cls else ():
        if (owner, name) in shown:
            also.append(f"[`{name}`](#{shown[owner, name]})")
        elif not shown_with_mode(entry.cls, owner):
            shown[owner, name] = f"{entry.path}.{name}"
            names.append(name)
    return names, also


def rendered(entry: Entry, shown: dict[tuple[type, str], str]) -> str:
    """Its block: its docstring, its extras, then its members."""
    names, also = sorted_out(entry, shown)

    blocks = [directive(entry.path, options(entry, names))]
    if entry.extras:
        blocks = [directive(entry.path, options(entry, [])), entry.extras]
        # each member on its own, a level down: the class's docstring is above already
        blocks += [directive(f"{entry.path}.{name}", ["heading_level: 3"]) for name in names]
    if also:
        blocks.append("Also, as above: " + ", ".join(also) + ".")
    return "\n\n".join(blocks)


def entries(path: str) -> Iterator[Entry]:
    value = found(path)
    if path in HEADINGS:
        yield Entry(where(type(value)), type(value), HEADINGS[path], extras(path))
    elif inspect.isclass(value):
        yield Entry(path, value, extras=extras(path))
        if issubclass(value, Part):
            as_running = f"{value.__name__}, as its mode runs"
            yield Entry(where(running(value)), running(value), as_running)
    elif path == "vukery.testing.expect":
        yield Entry(path, extras=extras(path))
        yield Entry(where(type(expect(None))), type(expect(None)), "expect(...)")
    else:
        yield Entry(path, extras=extras(path))


# --- what the guides say of each: its summary, an example, where it's described, its events

HEADING = re.compile(r"^(#{1,3}) (.+)$", re.MULTILINE)
FENCE = re.compile(r"^```python\n(.*?)^```$", re.MULTILINE | re.DOTALL)
LINK = re.compile(r"\[([^]]*)\]\(([^)]*)\)")
ANY_FENCE = re.compile(r"^```.*?^```$", re.MULTILINE | re.DOTALL)
LONGEST_EXAMPLE = 25          # lines: a longer one is left on its page


@dataclass(frozen=True)
class Section:
    """A section of a guide page: its heading and what's under it."""

    page: str
    heading: str
    text: str
    is_title: bool = False

    @property
    def link(self) -> str:
        words = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", self.heading).replace("`", "")
        anchor = "" if self.is_title else "#" + slugify(words, "-")
        return f"[{words}](../../{self.page}{anchor})"

    @property
    def summary(self) -> str:
        """Its first paragraph, if it's prose."""
        first = self.text.strip().split("\n\n")[0]
        is_prose = first and first[0] not in "`|-<!"
        return LINK.sub(self.relinked, " ".join(first.split())) if is_prose else ""

    def relinked(self, link: re.Match[str]) -> str:
        """A link in its words, from the API reference's pages: a page of the guides, there."""
        words, target = link.groups()
        if "://" in target:
            return link.group()
        page, _, anchor = target.partition("#")
        found = posixpath.normpath(posixpath.join(posixpath.dirname(self.page), page)) \
            if page else self.page
        return f"[{words}](../../{found}{'#' + anchor if anchor else ''})"


def sections(page: str) -> list[Section]:
    """Its sections, by its headings (not a ``# comment`` in its code)."""
    from scripts.docs_coverage import DOCS

    text = (DOCS / page).read_text()
    prose = ANY_FENCE.sub(lambda fence: " " * len(fence.group()), text)
    found = list(HEADING.finditer(prose))
    ends = [match.start() for match in found[1:]] + [len(text)]
    return [
        Section(page, match.group(2), text[match.end():end], is_title=len(match.group(1)) == 1)
        for match, end in zip(found, ends)
    ]


def used(name: str) -> re.Pattern[str]:
    """How an example uses it: made (``Bank(``), subclassed (``(Mode)``) or as a decorator."""
    return re.compile(rf"\b{name}\(|\({name}\)|@{name}\b")


def module_of(path: str) -> str:
    value = found(path)
    is_named = inspect.isclass(value) or inspect.isfunction(value)
    return value.__module__ if is_named else type(value).__module__


def introduced(path: str) -> tuple[Section, str] | None:
    """The first section of its guides with an example that uses it, and that example."""
    from scripts.docs_coverage import GUIDES

    name = path.rsplit(".", 1)[1]
    for page in GUIDES.get(module_of(path), ()):
        for section in sections(page):
            for code in FENCE.findall(section.text):
                if used(name).search(code):
                    return section, code
    return None


def posts(path: str) -> str:
    value = found(path)
    kind = "mode" if value is Mode else path.rsplit(".", 1)[1]
    events = [f"`{event.format('<name>')}`" for event in POSTS.get(kind, ())]
    return f"**Posts** ([events](events.md)): {', '.join(events)}." if events else ""


def extras(path: str) -> str:
    """What goes between its docstring and its members: an example, and its events."""
    found_at = introduced(path)
    section = found_at[0] if found_at else about(path)
    blocks = [f"Described in {section.link}."] if section else []
    if found_at and found_at[1].count("\n") <= LONGEST_EXAMPLE:
        blocks.append(f"```python\n{found_at[1]}```")
    blocks.append(posts(path))
    return "\n\n".join(block for block in blocks if block)


def name_of(path: str) -> str:
    return HEADINGS.get(path, path.rsplit(".", 1)[1])


def is_about(section: Section, path: str) -> bool:
    """Its heading names a class: "Banks" a ``Bank``, "Skill shots" a ``SkillShot``."""
    heading = re.sub(r"\W", "", section.heading.lower())
    name = name_of(path).lower()
    return inspect.isclass(found(path)) and heading in (name, name + "s", name + "es")


def about(path: str) -> Section | None:
    """The first section of its guides that's about it, and says so in words."""
    from scripts.docs_coverage import GUIDES

    for page in GUIDES.get(module_of(path), ()):
        for section in sections(page):
            if is_about(section, path) and section.summary:
                return section
    return None


def docstring(path: str) -> str:
    """Its own; ``on``'s and ``BLOCK``'s, their class's; a number's, the one under it."""
    from scripts.docs_coverage import source

    value = found(path)
    if inspect.isclass(value) or inspect.isfunction(value) or path in HEADINGS:
        return inspect.getdoc(value) or ""
    own = source()[path.removeprefix("vukery.")].docstring
    return own.value if own else ""


def first_sentence(text: str) -> str:
    paragraph = " ".join(text.split("\n\n")[0].split()).replace("``", "`")
    paragraph = paragraph.replace(" (see the module's docstring)", "")
    first = re.split(r"(?<=[.!?])\s", paragraph, maxsplit=1)[0]
    return first.removesuffix(":") + "." if first.endswith(":") else first


def summary(path: str) -> str:
    """One line for the page's table: the first words of its guide's section, if that's about
    it, or of its docstring."""
    section = about(path)
    said = section.summary if section else ""
    anchor = where(type(found(path))) if path in HEADINGS else path
    return f"| [`{name_of(path)}`](#{anchor}) | {first_sentence(said or docstring(path))} |"


def page(title: str, intro: str, paths: tuple[str, ...]) -> str:
    shown: dict[tuple[type, str], str] = {}
    table = ["| | |", "|---|---|", *(summary(path) for path in paths)]
    found = [rendered(entry, shown) for path in paths for entry in entries(path)]
    blocks = [f"# {title}", textwrap.fill(" ".join(intro.split()), 100), "\n".join(table), *found]
    return "\n\n".join(blocks) + "\n"


def pages() -> dict[str, str]:
    """Each page, by its name in ``reference/api/``."""
    return {name: page(*parts) for name, parts in PAGES.items()}


# --- the same pages as text, for llms-full.txt: what mkdocstrings renders, without the HTML


def signature(name: str, value: object) -> str:
    """How it's called (a class: how it's made), or its type and default: a setting's."""
    try:
        called = inspect.signature(
            cast(Any, value),
            annotation_format=annotationlib.Format.STRING,
        )
    except (TypeError, ValueError, NameError):
        return name
    shown = str(called).replace("(self, ", "(").replace("(self)", "()")
    # an annotation's quotes (Python's, as it's read as a string), not a default's
    shown = re.sub(r"(: |-> )'([^']*)'", r"\1\2", shown.removesuffix(" -> 'None'"))
    return f"{name}{shown}"


def member_text(cls: type, name: str) -> str:
    """One member: its signature and its docstring."""
    from scripts.docs_coverage import setting_docstring

    value = inspect.getattr_static(cls, name)
    if name in settings_of(cls):
        default = getattr(cls, name, None)
        return f"`{name} = {default!r}`\n\n{setting_docstring(cls, name)}".rstrip()
    shown = value.fget if isinstance(value, property) else getattr(value, "__func__", value)
    head = name if isinstance(value, property) else signature(name, shown)
    return f"`{head}`\n\n{inspect.getdoc(shown) or ''}".rstrip()


def settings_of(cls: type) -> set[str]:
    return {name for owner in cls.__mro__ if owner.__module__.startswith("vukery")
            for name in settings(owner)}


def entry_text(entry: Entry, shown: dict[tuple[type, str], str]) -> str:
    """One block: its heading, signature and docstring, then each member's."""
    value = found(entry.path)
    names, also = sorted_out(entry, shown)
    name = entry.heading or entry.path.rsplit(".", 1)[1]

    # a part as its mode runs is vukery's to make: its signature is no use to a game
    called = "" if entry.heading else f"```python\n{signature(name, value)}\n```"
    blocks = [f"## {name}", called]
    blocks += [inspect.getdoc(value) or "", entry.extras]
    blocks += [f"### {member}\n\n{member_text(cast(type, entry.cls), member)}" for member in names]
    if also:
        blocks.append("Also, as above: " + ", ".join(re.sub(r"\]\(#[^)]*\)", "]", link)
                                                    for link in also) + ".")
    return "\n\n".join(block for block in blocks if block)


def text_page(title: str, intro: str, paths: tuple[str, ...]) -> str:
    shown: dict[tuple[type, str], str] = {}
    found_text = [entry_text(entry, shown) for path in paths for entry in entries(path)]
    return "\n\n".join([f"# {title}", " ".join(intro.split()), *found_text]) + "\n"


def text_pages() -> dict[str, str]:
    """Each page as text, by its name in ``reference/api/``."""
    return {name: text_page(*parts) for name, parts in PAGES.items()}
