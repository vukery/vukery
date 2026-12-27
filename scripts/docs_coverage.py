"""How much of vukery the docs cover, as code coverage says how much the specs run.

    uv run python scripts/docs_coverage.py      # the report; it fails below a line's floor

Each line counts what should be described and what is:

- what a game imports (``scripts/api_reference.py``), each class, and each public method,
  property, setting and class of them: a docstring each, and named on its page in the guides;
- the events vukery posts: each named in the docs (``multiball_<name>_started``);
- the changelog: changes to ``vukery/`` since the last tag have an entry under Unreleased;
- all of the code, private too: a docstring for each module, class and function.

Everything public is at 100% and stays there. All the code's docstrings have a floor
(``AT_LEAST``) that only goes up: raise it as the share does. The specs
(``tests/test_public_api.py``) and CI (``.github/workflows/docs.yml``) run it.
"""

import ast
import inspect
import re
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cache
from itertools import product
from pathlib import Path

import griffe

ROOT = Path(__file__).parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.api_reference import classes, exported, members, settings, where

DOCS = ROOT / "docs"
CODE = ROOT / "vukery"

# all of the code's docstrings, in percent: raise it as it goes up, never lower it
AT_LEAST = 55.0

# where each module's members are described
GUIDES = {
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
    "vukery.core.events": ("modes/scoring.md", "modes/index.md"),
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


@dataclass
class Line:
    """One line of the report: what it counts, how many there are, and which are missing."""

    name: str
    total: int
    missing: list[str] = field(default_factory=list)
    floor: float = 100.0

    @property
    def share(self) -> float:
        return 100.0 if not self.total else 100 * (self.total - len(self.missing)) / self.total

    @property
    def is_covered(self) -> bool:
        return self.share >= self.floor


# --- the docs, as code

BLOCK = re.compile(r"^ *```.*?^ *```", re.DOTALL | re.MULTILINE)
SLOT = re.compile(r"<[^>]*>|\{[^}]*\}")


def code(page: str) -> str:
    """What a page shows in code: its code blocks and its `spans`."""
    text = (DOCS / page).read_text()
    spans = re.findall(r"`([^`\n]+)`", BLOCK.sub("", text))
    return "\n".join(BLOCK.findall(text) + spans)


def guides() -> list[str]:
    """Every page but the changelog (history, not a description) and the API reference."""
    return sorted(
        str(path.relative_to(DOCS))
        for path in DOCS.rglob("*.md")
        if path.name != "changelog.md" and "reference/api" not in str(path)
    )


@cache
def everywhere() -> str:
    return "\n".join(code(page) for page in guides())


def is_in(name: str, text: str) -> bool:
    return re.search(rf"\b{re.escape(name)}\b", text) is not None


# --- docstrings


@cache
def source() -> griffe.Module:
    """vukery as mkdocstrings reads it: a setting's docstring is only there."""
    return griffe.load("vukery", resolve_aliases=False)


def setting_docstring(cls: type, name: str) -> str:
    """The nearest one: a mixin can declare a setting that the class it's for sets."""
    for owner in cls.__mro__:
        is_there = name in vars(owner) or name in settings(owner)
        if owner.__module__.startswith("vukery.") and is_there:
            found = source()[f"{where(owner).removeprefix('vukery.')}.{name}"].docstring
            if found:
                return found.value
    return ""


def is_dataclasss_own(cls: type) -> bool:
    """A dataclass without one gets its signature as its docstring."""
    return (cls.__doc__ or "").startswith(f"{cls.__name__}(")


def docstring(cls: type, name: str) -> str:
    """Its own, or what it overrides' (``inspect.getdoc`` looks there); a setting's, where it's
    first set."""
    value = inspect.getattr_static(cls, name)
    if inspect.isclass(value):
        return "" if is_dataclasss_own(value) else inspect.getdoc(value) or ""
    if not inspect.isfunction(value) and not isinstance(value, property | classmethod):
        return setting_docstring(cls, name)
    value = value.fget if isinstance(value, property) else getattr(cls, name)
    return inspect.getdoc(value) or ""


def is_described(module: str, name: str, value: object) -> bool:
    """A function or class has its docstring; ``on`` and ``BLOCK``, their class's; a number, its
    own, under it."""
    if inspect.isfunction(value) or inspect.isclass(value) or type(value) in classes():
        return bool(inspect.getdoc(value))
    found = source()[f"{module.removeprefix('vukery').removeprefix('.')}.{name}".strip(".")]
    return found.docstring is not None


# --- the public API


def imports_named() -> Line:
    found = list(exported())
    missing = [f"{module}.{name}" for module, name, _ in found if not is_in(name, everywhere())]
    return Line("Imports named in the docs", len(found), missing)


def imports_described() -> Line:
    found = list(exported())
    missing = [f"{module}.{name}" for module, name, value in found
               if not is_described(module, name, value)]
    return Line("Imports with a docstring", len(found), missing)


def classes_described() -> Line:
    found = classes()
    missing = [where(cls) for cls in found
               if not (cls.__doc__ or "").strip() or is_dataclasss_own(cls)]
    return Line("Classes with a docstring", len(found), sorted(missing))


def public_members() -> set[tuple[type, type, str]]:
    return {(cls, owner, name) for cls in classes() for owner, name in members(cls)}


def members_on_their_page() -> Line:
    found = {(owner, name) for _, owner, name in public_members()}
    missing = {
        f"{where(owner)}.{name}"
        for owner, name in found
        if not any(is_in(name, code(page)) for page in GUIDES.get(owner.__module__, ()))
    }
    return Line("Members named on their page", len(found), sorted(missing))


def members_described() -> Line:
    found = public_members()
    missing = {f"{where(cls)}.{name}" for cls, _, name in found if not docstring(cls, name).strip()}
    return Line("Members with a docstring", len(found), sorted(missing))


# --- events


POSTING = {"post", "post_boolean", "post_relay", "post_queue", "post_async", "post_queue_async",
           "post_relay_async"}


def strings(node: ast.expr, known: dict[str, set[str]]) -> set[str] | None:
    """The names an expression can be, ``{}`` for what's only known as it runs; ``None`` for a
    name that's the game's own (an entry's event, a prize's)."""
    match node:
        case ast.Constant(value=str(value)):
            return {value}
        case ast.Name(id=name) if name in known:
            return known[name]
        case ast.IfExp(body=body, orelse=orelse):
            either = strings(body, known), strings(orelse, known)
            return either[0] | either[1] if None not in either else None
        case ast.JoinedStr(values=values):
            parts = [strings(value, known) or {"{}"} for value in values]
            return {"".join(choice) for choice in product(*parts)}
        case ast.FormattedValue(value=value):
            return strings(value, known)
        case ast.BinOp(op=ast.Add(), left=left, right=right):
            parts = [strings(left, known) or {"{}"}, strings(right, known) or {"{}"}]
            return {"".join(choice) for choice in product(*parts)}
    return None


def calls(tree: ast.Module) -> dict[str, list[ast.Call]]:
    """Each method or function a file calls by name (``self._post_tags("started")``)."""
    found: dict[str, list[ast.Call]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(
                node.func, "id", None)
            if name:
                found.setdefault(name, []).append(node)
    return found


def given(function: ast.FunctionDef | ast.AsyncFunctionDef, called: list[ast.Call]) -> dict:
    """What a function's parameters are given where it's called, when that's always a string."""
    known = {}
    names = [arg.arg for arg in function.args.args if arg.arg not in ("self", "cls")]
    for index, name in enumerate(names):
        values = [strings(call.args[index], {}) if len(call.args) > index else None
                  for call in called]
        if values and None not in values:
            known[name] = set().union(*values)
    return known


def assigned(function: ast.FunctionDef | ast.AsyncFunctionDef, known: dict) -> dict:
    """Its local names set once to a string, or to one of two (``"active" if state else …``)."""
    for node in ast.walk(function):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and (found := strings(node.value, known)):
                known = known | {target.id: found}
    return known


def posted_in(path: Path) -> Iterator[str]:
    tree = ast.parse(path.read_text())
    called = calls(tree)
    for function in ast.walk(tree):
        if isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
            known = assigned(function, given(function, called.get(function.name, [])))
            for node in ast.walk(function):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr in POSTING and node.args):
                    yield from strings(node.args[0], known) or ()


@cache
def events() -> frozenset[str]:
    """Every event vukery posts, ``{}`` where a name goes (``multiball_{}_started``)."""
    return frozenset(event for path in CODE.rglob("*.py") for event in posted_in(path))


@cache
def event_pages() -> dict[str, list[tuple[str, str]]]:
    """Each event, and the pages that name it: each page, and how it writes it."""
    found: dict[str, list[tuple[str, str]]] = {}
    for page in guides():
        for word in re.findall(r"[\w]*(?:<[^>]*>[\w]*)+|[\w]+", code(page)):
            event = SLOT.sub("{}", word)
            if event in events():
                found.setdefault(event, []).append((page, word))
    return found


def title(page: str) -> str:
    found = re.search(r"^# (.+)$", (DOCS / page).read_text(), re.MULTILINE)
    return found.group(1) if found else page


def events_page() -> str:
    """The API reference's Events page: each event, and the pages that describe it."""
    rows = []
    for event, named in sorted(event_pages().items()):
        forms = [word for _, word in named]
        written_as = max(set(forms), key=forms.count)
        links = ", ".join(f"[{title(page)}](../../{page})" for page in dict.fromkeys(
            page for page, _ in named))
        rows.append(f"| `{written_as}` | {links} |")
    intro = ("Every event vukery posts, and the pages that say when, and what it passes. "
             "`<name>` is a device's or a mode's name, `<n>` a number.")
    return "\n".join(["# Events", "", intro, "", "| Event | Described in |", "|---|---|", *rows])


def events_named() -> Line:
    missing = sorted(event for event in events() if event not in event_pages())
    return Line("Events named in the docs", len(events()), missing)


# --- the changelog


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else ""


def unreleased() -> str:
    """What's under ``## Unreleased``, if there is one."""
    text = (DOCS / "changelog.md").read_text()
    found = re.search(r"^## Unreleased\n(.*?)(?=^## )", text, re.DOTALL | re.MULTILINE)
    return found.group(1).strip() if found else ""


def changelog_kept() -> Line:
    """Changes to vukery since the last tag have an entry under Unreleased: unless the version's
    been bumped, when its own section has them. Without the tags (a shallow clone), it can't say."""
    tag = git("describe", "--tags", "--abbrev=0", "--match", "v*")
    from scripts.docs_hooks import version  # noqa: PLC0415: the version's kept there
    if not tag or tag != f"v{version()}":
        return Line("Changes with a changelog entry", 0)
    changed = git("diff", "--name-only", tag, "--", "vukery").splitlines()
    changed += git("ls-files", "--others", "--exclude-standard", "--", "vukery").splitlines()
    missing = changed if changed and not unreleased() else []
    return Line("Changes with a changelog entry", len(changed), missing)


# --- all of the code


def all_code_described() -> Line:
    missing = []
    total = 0
    for path in sorted(CODE.rglob("*.py")):
        tree = ast.parse(path.read_text())
        found = [tree, *(node for node in ast.walk(tree) if isinstance(
            node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef))]
        total += len(found)
        name = str(path.relative_to(ROOT))
        missing += [f"{name}:{getattr(node, 'lineno', 1)}" for node in found
                    if not ast.get_docstring(node)]
    return Line("All the code with a docstring", total, missing, AT_LEAST)


def report() -> list[Line]:
    return [
        imports_named(),
        imports_described(),
        classes_described(),
        members_on_their_page(),
        members_described(),
        events_named(),
        changelog_kept(),
        all_code_described(),
    ]


def main() -> int:
    lines = report()
    width = max(len(line.name) for line in lines)
    print(f"{'What':<{width}}  {'Covered':>9}  {'Of':>5}  {'Floor':>5}")
    for line in lines:
        mark = "" if line.is_covered else "  < floor"
        covered = line.total - len(line.missing)
        print(f"{line.name:<{width}}  {line.share:>8.1f}%  {line.total:>5}  "
              f"{line.floor:>4.0f}%{mark}  ({covered} covered)")
    for line in lines:
        if not line.is_covered:
            print(f"\n{line.name}, missing:", *(f"  {missing}" for missing in line.missing),
                  sep="\n")
    return 0 if all(line.is_covered for line in lines) else 1


if __name__ == "__main__":
    sys.exit(main())
