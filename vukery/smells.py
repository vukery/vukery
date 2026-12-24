"""``vuk what smells``: what's drifting in a game's code, before it's a mess.

It reads the machine folder and runs nothing. Each smell is something to look at, not an error:
some are there on purpose. A line with the comment ``# smells fine`` is left out from then on.

It finds:

- names that look misspelled, and events nobody posts;
- switches, coils, lights, player variables, scenes, shows, sounds and pictures nothing uses;
- display text kept in player variables;
- a color typed in file after file, and the same function written twice;
- classes, functions and lists of parameters past Sandi Metz's rules (``vukery.sizes``);
- modes that name many others, or import from one;
- elevated modes with no cue, which ``vuk me`` can't get to;
- chance that specs can't fix (``import random``).
"""

import ast
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, cast

from vukery.core.config import GameConfig, load_game_config
from vukery.core.cue import elevated
from vukery.core.mode_loading import BUILT_IN_MODES, NOT_MODES, OPTIONAL_MODES, game_modes
from vukery.core.yaml_values import mapping, names
from vukery.devices.color_names import NAMED_RGB_COLORS
from vukery.modes.maintenance import Maintenance
from vukery.sizes import too_big

FINE = re.compile(r"#.*\bsmells fine\b")
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
COLOR = re.compile(r"#?[0-9a-fA-F]{6}")
MODE_EVENT = re.compile(r"mode_(\w+?)_(?:will_start|starting|started|will_stop|stopping|stopped)")

MANY_MODES = 5          # other modes one names
COLOR_FILES = 3         # files that type the same color
COPIED_STEPS = 3        # statements in a function worth sharing
SHORTEST_WORD = 4       # for a misspelling

# what each section's devices are called, and which sections only say where they are
DEVICES = {"switches": "switch", "coils": "coil", "lights": "light"}
NAMES_OF_COLORS = {bytes(rgb).hex(): name for name, rgb in NAMED_RGB_COLORS.items()}
PLACES = ("dashboard", "keyboard")
ASSETS = {
    "sounds": ("sound", (".wav", ".ogg", ".mp3", ".flac", ".m4a")),
    "images": ("picture", (".png", ".jpg", ".jpeg")),
    "videos": ("video", (".mp4", ".mov")),
}


@dataclass(frozen=True)
class Smell:
    kind: str       # the heading it's under
    where: str      # config/lights.yaml:12
    says: str


@dataclass(frozen=True)
class Use:
    """A name in the code: an identifier, or a word in a string."""

    name: str
    path: Path
    line: int
    reads: bool = True      # false: only sets it


@dataclass(frozen=True)
class Text:
    """A string in the code, whole. ``listens``: it's an event something waits for."""

    value: str
    path: Path
    line: int
    listens: bool = False


class Source:
    """One of the game's Python files."""

    def __init__(self, path: Path):
        self.path = path
        self.text = path.read_text()
        self.lines = self.text.splitlines()
        self.tree = ast.parse(self.text, str(path))
        self.mode = path.parent.name          # the folder in modes/ it's in

        self.declared: list[tuple[ast.Constant, ast.expr]] = []   # player_vars: name, start
        self.listed_scenes: set[int] = set()                      # nodes in scenes = (...)
        self.picks_scenes = False           # self.scenes[1]: being listed is being used
        self._listens: set[int] = set()
        self._docstrings: set[int] = set()
        for node in ast.walk(self.tree):
            self._notice(node)

    def _notice(self, node: ast.AST) -> None:
        """Remember the parts that mean something by where they are."""
        match node:
            case ast.Assign(targets=[ast.Name(id="player_vars")], value=ast.Dict(keys, values)):
                for key, value in zip(keys, values, strict=True):
                    if isinstance(key, ast.Constant):
                        self.declared.append((key, value))
            case ast.Assign(targets=[ast.Name(id="scenes")], value=value):
                self.listed_scenes |= {id(part) for part in ast.walk(value)}
            case ast.Subscript(value=ast.Attribute(attr="scenes")):
                self.picks_scenes = True
            case ast.Assign(targets=[ast.Name(id="start_on" | "stop_on")], value=value):
                self._listens |= {id(part) for part in ast.walk(value)}
            case ast.Call(func=ast.Attribute(value=ast.Name(id="on"), attr="event"), args=args):
                self._listens |= {id(arg) for arg in args}
            case ast.Expr(value=ast.Constant(value=str()) as docstring):
                self._docstrings.add(id(docstring))
            case _:
                pass

    def texts(self) -> Iterator[Text]:
        for node in ast.walk(self.tree):
            match node:
                case ast.Constant(value=str() as value) if id(node) not in self._docstrings:
                    if any(node is key for key, _ in self.declared):
                        continue
                    yield Text(value, self.path, node.lineno, id(node) in self._listens)
                case _:
                    pass

    def uses(self) -> Iterator[Use]:
        for node in ast.walk(self.tree):
            match node:
                case ast.Name(id=name) if id(node) not in self.listed_scenes:
                    yield Use(name, self.path, node.lineno)
                case ast.Attribute(attr=name, ctx=ctx):
                    yield Use(name, self.path, node.lineno, isinstance(ctx, ast.Load))
                case ast.keyword(arg=str() as name):      # Award(multiball_score=…)
                    yield Use(name, self.path, node.value.lineno)
                case _:
                    pass
        for text in self.texts():
            for word in WORD.findall(text.value):
                yield Use(word, self.path, text.line)

    def scene_names(self) -> Iterator[str]:
        """The scenes in a mode's ``scenes = (...)``."""
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Name) and id(node) in self.listed_scenes:
                yield node.id

    def named_modes(self) -> Iterator[str]:
        """The modes it asks about, calls or waits for, by name."""
        for node in ast.walk(self.tree):
            match node:
                case ast.Call(func=ast.Attribute(attr="is_running"), args=args):
                    asked = args
                case ast.Subscript(value=ast.Attribute(attr="modes"), slice=name):
                    asked = [name]
                case _:
                    continue
            for arg in asked:
                if isinstance(arg, ast.Constant):
                    yield str(arg.value)
        for text in self.texts():
            yield from MODE_EVENT.findall(text.value)

    def patterns(self) -> Iterator[str]:
        """Each f-string as a regular expression: ``f"is_{name}_super"`` names many things."""
        for node in ast.walk(self.tree):
            if isinstance(node, ast.JoinedStr) and (pattern := _pattern(node)):
                yield pattern

    def functions(self) -> Iterator[ast.FunctionDef]:
        for node in ast.walk(self.tree):
            if isinstance(node, ast.FunctionDef):
                yield node


def _pattern(node: ast.JoinedStr) -> str | None:
    """None when it's nearly all values: ``f"{a}_{b}"`` would fit anything."""
    fixed = [str(part.value) if isinstance(part, ast.Constant) else None for part in node.values]
    parts = [r"\w+" if text is None else re.escape(text) for text in fixed]
    said = "".join(text or "" for text in fixed).strip("_ ")
    return "".join(parts) if len(said) >= 3 else None


class Game:
    """A machine folder, read once."""

    def __init__(self, folder: Path):
        self.folder = folder.resolve()
        self.config: GameConfig = load_game_config(self.folder, "test")
        self.modes = set(game_modes(self.folder))
        paths = sorted((self.folder / "modes").rglob("*.py"))
        self.sources = [Source(path) for path in paths if "__pycache__" not in path.parts]

        self.uses = [use for source in self.sources for use in source.uses()]
        self.texts = [text for source in self.sources for text in source.texts()]
        self.patterns = {pattern for source in self.sources for pattern in source.patterns()}
        self.read = {use.name for use in self.uses if use.reads}
        if any(source.picks_scenes for source in self.sources):
            self.read |= {name for source in self.sources for name in source.scene_names()}
        self.words = {
            section: set(_words(value)) for section, value in self.config.data.items()
        }

    def where(self, path: Path, line: int) -> str:
        return f"{path.relative_to(self.folder)}:{line}"

    def in_config(self, name: str) -> tuple[Path, int]:
        """The line that declares a device."""
        declares = re.compile(rf"\s+['\"]?{re.escape(name)}['\"]?:")
        for path in sorted((self.folder / "config").rglob("*.yaml")):
            if path.stem in PLACES:
                continue
            for number, line in enumerate(path.read_text().splitlines(), start=1):
                if declares.match(line):
                    return path, number
        return self.folder / "config", 0

    def is_mentioned(self, name: str, *, outside: Iterable[str] = ()) -> bool:
        """Does the code, or a config section other than these, use this name?"""
        if name in self.read or self.is_built(name):
            return True
        sections = set(self.words) - set(outside) - set(PLACES)
        return any(name in self.words[section] for section in sections)

    def is_built(self, name: str) -> bool:
        """Is it a name some f-string makes?"""
        return any(re.fullmatch(pattern, name) for pattern in self.patterns)


def _words(value: Any) -> Iterator[str]:
    match value:
        case dict():
            for key, item in cast(dict[Any, Any], value).items():
                yield from _words(key)
                yield from _words(item)
        case list() | tuple():
            for item in cast(list[Any], value):
                yield from _words(item)
        case str():
            yield value
            yield from WORD.findall(value)
        case _:
            pass


# --- the smells


def misspelled(game: Game) -> Iterator[Smell]:
    """A word used once in the config's names, a letter off one that's used more."""
    standard, _ = _engine_events()
    named: dict[str, list[tuple[str, str]]] = defaultdict(list)     # word -> (what, device)
    for section in (*DEVICES, "switch_groups", "light_groups", "ball_devices"):
        for device, entry in game.config.section(section).items():
            for word in _parts(device):
                named[word].append((device, device))
            for tag in _tags(entry):
                if tag in standard:
                    continue      # vukery's own: home, trough, start…
                for word in _parts(tag):
                    named[word].append((f"the tag {tag}", device))

    for word, found in named.items():
        if len(found) > 1 or len(word) < SHORTEST_WORD:
            continue
        shared = [other for other in named if len(named[other]) > 1]
        meant = [other for other in shared if _is_a_letter_off(word, other)]
        if meant:
            what, device = found[0]
            likely = max(meant, key=lambda other: len(named[other]))
            yield Smell(
                "Names that look misspelled",
                game.where(*game.in_config(device)),
                f"{what}: is {word!r} meant to be {likely!r}?",
            )


def _tags(entry: Any) -> tuple[str, ...]:
    return names(mapping(entry).get("tags")) if isinstance(entry, dict) else ()


def _parts(name: str) -> list[str]:
    return [part.lower() for part in re.split(r"[_\d\W]+", name) if part]


def _is_a_letter_off(word: str, other: str) -> bool:
    """One letter wrong, missing or extra, or two swapped. Not a plural."""
    if word == other or len(other) < SHORTEST_WORD:
        return False
    if word.startswith(other) or other.startswith(word):
        return False
    match len(word) - len(other):
        case 0:
            off = [i for i in range(len(word)) if word[i] != other[i]]
            swapped = len(off) == 2 and off[1] == off[0] + 1
            return len(off) == 1 or (
                swapped and word[off[0]] == other[off[1]] and word[off[1]] == other[off[0]]
            )
        case 1:
            return any(word[:i] + word[i + 1 :] == other for i in range(len(word)))
        case -1:
            return any(other[:i] + other[i + 1 :] == word for i in range(len(other)))
        case _:
            return False


@cache
def _engine_events() -> tuple[frozenset[str], tuple[str, ...]]:
    """The events vukery posts, read from its own code: names, and patterns (``mode_\\w+_started``).
    Ones that start with a name (a bank's ``lanes_complete``) are the game's to check."""
    exact: set[str] = set()
    patterns: set[str] = set()
    for path in Path(__file__).parent.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            match node:
                case ast.Constant(value=str() as value) if WORD.fullmatch(value):
                    exact.add(value)
                case ast.JoinedStr(values=[ast.Constant(), *_]) if pattern := _pattern(node):
                    patterns.add(pattern)
                case _:
                    pass
    return frozenset(exact), tuple(patterns)


def unposted(game: Game) -> Iterator[Smell]:
    """Events something waits for that nothing posts."""
    exact, patterns = _engine_events()
    posted = {text.value for text in game.texts if not text.listens}
    config = {word for words in game.words.values() for word in words}
    devices = [name for section in DEVICES for name in game.config.section(section)]
    tags = {
        f"sw_{tag}"
        for entry in game.config.section("switches").values()
        for tag in _tags(entry)
    }
    attributes = {use.name for use in game.uses if not use.reads} | {
        node.id
        for source in game.sources
        for node in ast.walk(source.tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    }

    def is_known(event: str) -> bool:
        name = event.partition("{")[0].partition("|")[0].strip()
        owner = name.rpartition("_")[0]        # a switch's, a bank's or a ladder's
        if name.startswith("player_"):
            return True
        return (
            name in exact
            or name in posted
            or name in config
            or game.is_built(name)
            or name.removesuffix("_active").removesuffix("_inactive") in tags
            or owner in devices
            or owner in attributes
            or any(re.fullmatch(pattern, name) for pattern in patterns)
        )

    for text in game.texts:
        if text.listens and not is_known(text.value):
            yield Smell(
                "Events nobody posts",
                game.where(text.path, text.line),
                f"{text.value!r}: nothing in the game or in vukery posts it",
            )


def unused_devices(game: Game) -> Iterator[Smell]:
    for section, kind in DEVICES.items():
        for name, entry in game.config.section(section).items():
            if _tags(entry):
                continue       # what it means is in its tags
            events = [f"{name}_active", f"{name}_inactive"] if section == "switches" else []
            if any(game.is_mentioned(word, outside=(section,)) for word in (name, *events)):
                continue
            yield Smell(
                "Nothing uses",
                game.where(*game.in_config(name)),
                f"{name}: no mode, device or group uses this {kind}",
            )


def player_variables(game: Game) -> Iterator[Smell]:
    for source in game.sources:
        for key, start in source.declared:
            name, where = str(key.value), game.where(source.path, key.lineno)
            if not (game.is_mentioned(name) or game.is_mentioned(f"player_{name}")):
                yield Smell("Nothing uses", where, f"player variable {name}: nothing reads it")
            if isinstance(start, ast.Constant) and isinstance(start.value, str):
                yield Smell(
                    "Display text in player variables",
                    where,
                    f"{name}: if it's only for a scene, self.publish({name}=…) and leave it out",
                )


def unused_scenes_and_shows(game: Game) -> Iterator[Smell]:
    for source in game.sources:
        for function in source.functions():
            kinds = [d.id for d in function.decorator_list if isinstance(d, ast.Name)]
            kind = next((name for name in kinds if name in ("scene", "show")), None)
            if kind is None or game.is_mentioned(function.name):
                continue
            yield Smell(
                "Nothing uses",
                game.where(source.path, function.lineno),
                f"{function.name}: this {kind} is never {'shown' if kind == 'scene' else 'played'}",
            )


def unused_assets(game: Game) -> Iterator[Smell]:
    said = {text.value for text in game.texts}
    config = {word for words in game.words.values() for word in words}
    dashboard = set(_words(game.config.data.get("dashboard")))

    def is_used(name: str) -> bool:
        pool = name.rstrip("0123456789")       # rev1 and rev2 are the pool rev
        mine = {name, pool}
        return bool(mine & said or mine & config or mine & dashboard) or any(
            re.fullmatch(_loosely(pattern), name) for pattern in game.patterns
        )

    templates = [re.sub(r"\\\{.*?\\\}", ".+", re.escape(text)) for text in said if "{" in text]
    for folder, (kind, endings) in ASSETS.items():
        unused = [
            path
            for path in sorted((game.folder / "assets" / folder).rglob("*"))
            if path.suffix.lower() in endings
            and not is_used(path.stem)
            and not any(re.fullmatch(template, path.stem) for template in templates)
        ]
        for path in unused:
            size = path.stat().st_size / 1_000_000
            yield Smell(
                "Nothing uses",
                str(path.relative_to(game.folder)),
                f"this {kind} isn't named anywhere ({size:.1f} MB)",
            )


def _loosely(pattern: str) -> str:
    """An asset's name can have dashes and spaces where a variable's can't."""
    return pattern.replace(r"\w+", ".+")


def typed_colors(game: Game) -> Iterator[Smell]:
    found: dict[str, list[Text]] = defaultdict(list)
    for text in game.texts:
        if COLOR.fullmatch(text.value):
            found[text.value.removeprefix("#").lower()].append(text)
    for color, texts in found.items():
        files = {text.path for text in texts}
        if len(files) >= COLOR_FILES:
            known = NAMES_OF_COLORS.get(color)
            better = f'write "{known}"' if known else "name it in modes/shared/theme.py"
            yield Smell(
                "Colors without a name",
                game.where(texts[0].path, texts[0].line),
                f"{color} is typed {len(texts)} times in {len(files)} files: {better}",
            )


def copies(game: Game) -> Iterator[Smell]:
    """The same steps in two functions, whatever text and numbers they're about."""
    found: dict[str, list[tuple[Source, ast.FunctionDef]]] = defaultdict(list)
    for source in game.sources:
        for function in source.functions():
            steps = [
                step
                for step in function.body
                if not (isinstance(step, ast.Expr) and isinstance(step.value, ast.Constant))
            ]
            if len(steps) >= COPIED_STEPS:
                found[_shape(steps)].append((source, function))

    for same in found.values():
        (first, function), *others = same
        if others:
            places = ", ".join(game.where(s.path, f.lineno) for s, f in others)
            yield Smell(
                "Written twice",
                game.where(first.path, function.lineno),
                f"{function.name} does the same as {places}: share it from modes/shared/",
            )


def _shape(steps: list[ast.stmt]) -> str:
    """What the steps are, whatever text and numbers are in them."""
    dumped = "".join(ast.dump(step) for step in steps)
    return re.sub(r"Constant\(value=(?:'[^']*'|\"[^\"]*\"|[^'\"),]+)", "Constant(", dumped)


def _class_line(source: Any) -> int:
    """Where a smell about a whole file points: its first class (a mode's), so ``# smells fine``
    has a line to go on. Line 1 without one."""
    classes = [node.lineno for node in source.tree.body if isinstance(node, ast.ClassDef)]
    return classes[0] if classes else 1


TOO_BIG = {
    "class": (
        "Classes doing too much",
        (
            "{name}: {size} lines of code ({most} at most): a part of it may be a class, or a "
            "mode, of its own"
        ),
    ),
    "function": (
        "Functions doing too much",
        "{name}: {size} steps ({most} at most): name some of them, as functions of their own",
    ),
    "parameters": (
        "Too many parameters",
        "{name} takes {size} ({most} at most): some may belong together, as an object",
    ),
}


def too_big_code(game: Game) -> Iterator[Smell]:
    """Sandi Metz's rules: classes, functions and lists of parameters past them."""
    for source in game.sources:
        for found in too_big(source.tree, source.lines):
            kind, says = TOO_BIG[found.kind]
            yield Smell(
                kind,
                game.where(source.path, found.line),
                says.format(name=found.name, size=found.size, most=found.most),
            )


def tangled_modes(game: Game) -> Iterator[Smell]:
    for source in game.sources:
        others = {
            name for name in source.named_modes() if name in game.modes and name != source.mode
        }
        if len(others) >= MANY_MODES and source.mode != "shared":
            yield Smell(
                "Modes doing too much",
                game.where(source.path, _class_line(source)),
                f"it names {len(others)} other modes ({', '.join(sorted(others))}): "
                "tags on those may say what it's after",
            )
        for node in ast.walk(source.tree):
            match node:
                case ast.ImportFrom(module=str() as module, level=level) if level > 1:
                    other = module.partition(".")[0]
                    if other in game.modes and other not in NOT_MODES:
                        yield Smell(
                            "Modes doing too much",
                            game.where(source.path, node.lineno),
                            f"imports from the {other} mode: what both use goes in modes/shared/",
                        )
                case _:
                    pass


def _strings(node: ast.expr | None) -> tuple[str, ...]:
    """A ``start_on`` or ``tags`` written as a string or a tuple (or list) of them."""
    match node:
        case ast.Constant(value=str() as value):
            return (value,)
        case ast.Tuple(elts=parts) | ast.List(elts=parts):
            return tuple(
                p.value for p in parts if isinstance(p, ast.Constant) and isinstance(p.value, str)
            )
        case _:
            return ()


def _mode_class(source: Source) -> ast.ClassDef | None:
    """The mode in a ``mode.py``: its first class, or the first that says when it starts."""
    classes = [node for node in source.tree.body if isinstance(node, ast.ClassDef)]
    starting = [c for c in classes if _assigned(c, "start_on") is not None]
    return (starting or classes or [None])[0]


def _assigned(cls: ast.ClassDef, name: str) -> ast.expr | None:
    for node in cls.body:
        match node:
            case ast.Assign(targets=[ast.Name(id=target)], value=value) if target == name:
                return value
            case _:
                pass
    return None


def _does_define(cls: ast.ClassDef, method: str) -> bool:
    return any(isinstance(node, ast.FunctionDef) and node.name == method for node in cls.body)


def cueless(game: Game) -> Iterator[Smell]:
    """The game's elevated modes with no cue: ``vuk me`` can't start them, nor ``game.cue``."""
    built_ins = {mode.name: mode for mode in (*BUILT_IN_MODES, Maintenance)}
    listed = [name for name in game.config.modes if name in OPTIONAL_MODES]
    built_ins |= {name: OPTIONAL_MODES[name] for name in listed}
    starts: dict[str, tuple[str, ...]] = {}
    tags: dict[str, tuple[str, ...]] = {}
    for name, built_in in built_ins.items():
        start_on = built_in.start_on
        starts[name] = (start_on,) if isinstance(start_on, str) else tuple(start_on)
        tags[name] = (built_in.tags,) if isinstance(built_in.tags, str) else tuple(built_in.tags)

    # a cue can come from a class in the game the mode is built on (modes/shared/)
    cued_bases = {
        node.name
        for source in game.sources
        for node in ast.walk(source.tree)
        if isinstance(node, ast.ClassDef) and _does_define(node, "cue")
    }
    own: dict[str, tuple[Source, ast.ClassDef]] = {}
    for source in game.sources:
        if source.path.name != "mode.py" or source.mode not in game.modes:
            continue
        if source.mode in built_ins or (cls := _mode_class(source)) is None:
            continue
        own[source.mode] = (source, cls)
        starts[source.mode] = _strings(_assigned(cls, "start_on"))
        tags[source.mode] = _strings(_assigned(cls, "tags"))

    for name in sorted(elevated(starts, tags) & set(own)):
        source, cls = own[name]
        bases = {base.id for base in cls.bases if isinstance(base, ast.Name)}
        if _does_define(cls, "cue") or bases & cued_bases:
            continue
        events = ", ".join(starts[name]) or "what its code says"
        yield Smell(
            "Modes vuk me can't cue",
            game.where(source.path, cls.lineno),
            f"{name} starts on {events}: a cue (def cue) says how a player gets there",
        )


def own_chance(game: Game) -> Iterator[Smell]:
    for source in game.sources:
        for node in ast.walk(source.tree):
            match node:
                case ast.Import(names=imported) if any(n.name == "random" for n in imported):
                    pass
                case ast.ImportFrom(module="random"):
                    pass
                case _:
                    continue
            yield Smell(
                "Chance specs can't fix",
                game.where(source.path, node.lineno),
                "import random: use self.machine.random, and a spec can pick with game.random(…)",
            )


CHECKS = (
    misspelled,
    unposted,
    unused_devices,
    player_variables,
    unused_scenes_and_shows,
    unused_assets,
    typed_colors,
    copies,
    too_big_code,
    tangled_modes,
    cueless,
    own_chance,
)


def smells(folder: Path) -> list[Smell]:
    """Every smell in a machine folder, but for the lines that say ``# smells fine``."""
    game = Game(folder)
    return [smell for check in CHECKS for smell in check(game) if not _is_fine(game, smell)]


def _is_fine(game: Game, smell: Smell) -> bool:
    file, _, line = smell.where.partition(":")
    if not line.isdigit() or int(line) == 0:
        return False
    lines = (game.folder / file).read_text().splitlines()
    return bool(FINE.search(lines[int(line) - 1]))


def report(found: list[Smell]) -> str:
    if not found:
        return "Nothing smells."
    kinds = Counter(smell.kind for smell in found)
    lines: list[str] = []
    for kind in kinds:
        lines += [f"{kind}:", ""]
        lines += [f"  {smell.where}\n      {smell.says}" for smell in found if smell.kind == kind]
        lines.append("")
    count = f"{len(found)} thing{'' if len(found) == 1 else 's'} to look at."
    return "\n".join([*lines, f"{count} On purpose? Say so on its line: # smells fine"])
