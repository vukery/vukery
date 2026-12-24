"""``vuk it --organize``: put each config section in its conventional file.

vukery merges every ``config/*.yaml``, so a section works in any of them. By
convention each has its place (``CONFIG_FILES`` in ``vukery.core.config``):
switches in ``switches.yaml``, lights in ``lights.yaml``, and so on. This
moves the ones that aren't there, as text, so comments and layout stay:

- a section is its top-level key and everything under it, including
  comments at the start of a line that are followed by more of the section;
- the comments above a section move with it (a banner too); the comments a
  file starts with, its header, stay;
- a section the target file already has isn't moved (it's reported: merge
  the two by hand);
- a file left with no sections is removed; a new file gets a header that
  says what goes in it.

The config is loaded before and after (in a copy), and nothing is written
unless it's the same. ``config/environments/`` isn't touched: those files
override any section.
"""

import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from vukery.core.config import CONFIG_FILE, CONFIG_FILES, ENVIRONMENTS, load_game_config
from vukery.core.errors import ConfigError

KEY = re.compile(r"([A-Za-z_]\w*)\s*:")


@dataclass
class Segment:
    lines: list[str]
    section: str | None = None   # None: lines between sections (a header, a banner, blank lines)


@dataclass
class Organized:
    # section, from, to
    moved: list[tuple[str, str, str]] = field(default_factory=list[tuple[str, str, str]])
    # the target has one
    kept: list[tuple[str, str, str]] = field(default_factory=list[tuple[str, str, str]])
    created: list[str] = field(default_factory=list[str])
    removed: list[str] = field(default_factory=list[str])


def segments(text: str) -> list[Segment]:
    """A config file as sections and the lines between them."""
    return _Segmenter(text.splitlines(keepends=True)).segments()


@dataclass
class _Segmenter:
    """A config file's lines, read a section at a time."""

    lines: list[str]
    kinds: list[str] = field(init=False)
    out: list[Segment] = field(default_factory=list[Segment])

    def __post_init__(self) -> None:
        self.kinds = [_kind(line) for line in self.lines]

    def segments(self) -> list[Segment]:
        i = 0
        while i < len(self.lines):
            i = self._section(i, i) if self.kinds[i] == "key" else self._between(i)
        return self.out

    def _section(self, start: int, at: int) -> int:
        """The section whose key is at ``at``, from ``start`` (the comments above it): where it
        ends."""
        match = KEY.match(self.lines[at])
        assert match is not None
        end = _section_end(self.kinds, at + 1)
        self.out.append(Segment(self.lines[start:end], match.group(1)))
        return end

    def _between(self, start: int) -> int:
        """Between sections: up to the next key, less the comments right above it, which go with
        that section, banners and all. Where it ends."""
        i = self._next_key(start)
        attached = start
        while attached < i and self.kinds[attached] == "blank":
            attached += 1
        if i == len(self.lines) or start == 0:
            attached = i   # but the file's own header stays, even right above its first section
        if attached > start:
            self.out.append(Segment(self.lines[start:attached]))
        return self._section(attached, i) if attached < i else i

    def _next_key(self, start: int) -> int:
        keys = (i for i in range(start, len(self.kinds)) if self.kinds[i] == "key")
        return next(keys, len(self.kinds))


def _kind(line: str) -> str:
    if not line.strip():
        return "blank"
    if line[0] in " \t":
        return "inside"
    if line.startswith("#"):
        return "comment"
    return "key" if KEY.match(line) else "other"


def _section_end(kinds: list[str], i: int) -> int:
    """Where a section that goes on from ``i`` ends: before the next key, and before any blank lines
    and comments that come before it (those are between sections, or above the next one)."""
    last = i - 1   # the last line that's surely the section's
    while i < len(kinds) and kinds[i] not in ("key", "other"):
        if kinds[i] == "inside":
            last = i   # anything up to here (blank lines, comments) is inside the section
        i += 1
    return last + 1


def render(parts: list[Segment]) -> str:
    text = "".join("".join(part.lines) for part in parts)
    text = re.sub(r"\n{3,}", "\n\n", text)   # at most one blank line where a section left
    return text.strip("\n") + "\n" if text.strip() else ""


def _append(text: str, section: list[str]) -> str:
    block = "".join(section).strip("\n") + "\n"
    return (text.rstrip("\n") + "\n\n" + block) if text.strip() else block


def header(file: str, name: str) -> str:
    about = CONFIG_FILES[file][0]
    return f"# {name}: {about}.\n# vuk it --organize keeps each config section in its file.\n"


def plan(config_dir: Path, name: str) -> tuple[dict[Path, str | None], Organized]:
    """The new text of every file that changes (None: removed), and what moves."""
    return _Plan(config_dir, name).made()


class _Plan:
    """The config's files as they are, and as they'll be, with each section in its own."""

    def __init__(self, config_dir: Path, name: str):
        self.config_dir, self.name = config_dir, name
        self.result = Organized()
        self.texts = {path: path.read_text() for path in sorted(config_dir.glob("*.yaml"))}
        self.parsed = {path: segments(text) for path, text in self.texts.items()}
        self.has = {
            path: {part.section for part in parts if part.section}
            for path, parts in self.parsed.items()
        }
        self.new: dict[Path, str] = dict(self.texts)

    def made(self) -> tuple[dict[Path, str | None], Organized]:
        for path, parts in self.parsed.items():
            staying = [part for part in parts if not self._moved(path, part)]
            if len(staying) != len(parts):
                self.new[path] = render(staying)
        return self._changes(), self.result

    def _moved(self, path: Path, part: Segment) -> bool:
        """A section, moved to its file if it isn't there, and that file hasn't one too."""
        target_name = CONFIG_FILE.get(part.section or "")
        if part.section is None or target_name is None or target_name == path.name:
            return False
        if part.section in self.has.get(self.config_dir / target_name, set()):
            self.result.kept.append((part.section, path.name, target_name))
            return False
        self._move(path, part, part.section, target_name)
        return True

    def _move(self, path: Path, part: Segment, section: str, target_name: str) -> None:
        target = self.config_dir / target_name
        if target not in self.new:
            self.new[target] = header(target_name, self.name)
            self.result.created.append(target_name)
            self.has[target] = set()
        self.new[target] = _append(self.new[target], part.lines)
        self.has[target].add(section)
        self.result.moved.append((section, path.name, target_name))

    def _changes(self) -> dict[Path, str | None]:
        """Each file's new text, or None for one left with no sections."""
        changes: dict[Path, str | None] = {}
        for path, text in self.new.items():
            if text == self.texts.get(path):
                continue
            changes[path] = text if any(part.section for part in segments(text)) else None
            if changes[path] is None and path in self.texts:
                self.result.removed.append(path.name)
        return changes


def organize(game_dir: Path) -> Organized:
    """Move every section in ``config/*.yaml`` to its file. Nothing is written unless the merged
    config comes out the same, in every environment that loads."""
    game_dir = game_dir.resolve()
    config_dir = game_dir / "config"
    if not (config_dir / "machine.yaml").is_file():
        raise ConfigError(
            f"{game_dir} isn't a machine folder (no config/machine.yaml): cd into one, "
            "or give it with -C DIR"
        )
    changes, result = plan(config_dir, game_dir.name)
    if changes:
        _check(game_dir, changes)
        _write(changes)
    return result


Changes = dict[Path, str | None]


def _check(game_dir: Path, changes: Changes) -> None:
    """Make the changes in a copy, and make sure every environment's config stays the same."""
    with tempfile.TemporaryDirectory(prefix="vukery-organize-") as scratch:
        copy = Path(scratch) / game_dir.name
        shutil.copytree(game_dir / "config", copy / "config")
        _write(changes, copy / "config")
        for env in ENVIRONMENTS:
            _check_environment(game_dir, copy, env)


def _check_environment(game_dir: Path, copy: Path, env: str) -> None:
    try:
        before = load_game_config(game_dir, env).data
    except ConfigError:
        return   # an environment that doesn't load (production without hardware, say)
    if load_game_config(copy, env).data != before:
        raise ConfigError(
            f"vuk it --organize: the {env} config wouldn't stay the same, "
            "so nothing was changed. Move the sections by hand"
        )


def _write(changes: Changes, folder: Path | None = None) -> None:
    """Each changed file written (or removed), where it is or in ``folder``."""
    for path, text in changes.items():
        target = folder / path.name if folder is not None else path
        if text is None:
            target.unlink()
        else:
            target.write_text(text)
