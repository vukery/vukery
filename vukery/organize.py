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
    lines = text.splitlines(keepends=True)
    kinds = [_kind(line) for line in lines]
    out: list[Segment] = []
    i = 0
    while i < len(lines):
        if kinds[i] == "key":
            match = KEY.match(lines[i])
            assert match is not None
            end = _section_end(kinds, i + 1)
            out.append(Segment(lines[i:end], match.group(1)))
            i = end
            continue
        start = i   # between sections: up to the next key, less the comments right above it
        while i < len(lines) and kinds[i] != "key":
            i += 1
        attached = start   # the comments above the next section go with it, banners and all
        while attached < i and kinds[attached] == "blank":
            attached += 1
        if i == len(lines) or start == 0:
            attached = i   # but the file's own header stays, even right above its first section
        if attached > start:
            out.append(Segment(lines[start:attached]))
        if attached < i:   # the comments above the next section go with it
            match = KEY.match(lines[i])
            assert match is not None
            end = _section_end(kinds, i + 1)
            out.append(Segment(lines[attached:end], match.group(1)))
            i = end
    return out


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
    result = Organized()
    texts = {path: path.read_text() for path in sorted(config_dir.glob("*.yaml"))}
    parsed = {path: segments(text) for path, text in texts.items()}
    has = {path: {part.section for part in parts if part.section} for path, parts in parsed.items()}
    new = dict(texts)
    for path, parts in parsed.items():
        staying: list[Segment] = []
        for part in parts:
            target_name = CONFIG_FILE.get(part.section or "")
            if part.section is None or target_name is None or target_name == path.name:
                staying.append(part)
                continue
            target = config_dir / target_name
            if part.section in has.get(target, set()):
                result.kept.append((part.section, path.name, target_name))
                staying.append(part)
                continue
            if target not in new:
                new[target] = header(target_name, name)
                result.created.append(target_name)
                has[target] = set()
            new[target] = _append(new[target], part.lines)
            has[target].add(part.section)
            result.moved.append((part.section, path.name, target_name))
        if len(staying) != len(parts):
            new[path] = render(staying)
    changes: dict[Path, str | None] = {}
    for path, text in new.items():
        if text == texts.get(path):
            continue
        if not any(part.section for part in segments(text)):
            changes[path] = None
            if path in texts:
                result.removed.append(path.name)
        else:
            changes[path] = text
    return changes, result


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
    if not changes:
        return result
    with tempfile.TemporaryDirectory(prefix="vukery-organize-") as scratch:
        copy = Path(scratch) / game_dir.name
        shutil.copytree(config_dir, copy / "config")
        for path, text in changes.items():
            target = copy / "config" / path.name
            if text is None:
                target.unlink()
            else:
                target.write_text(text)
        for env in ENVIRONMENTS:
            try:
                before = load_game_config(game_dir, env).data
            except ConfigError:
                continue   # an environment that doesn't load (production without hardware, say)
            if load_game_config(copy, env).data != before:
                raise ConfigError(
                    f"vuk it --organize: the {env} config wouldn't stay the same, "
                    "so nothing was changed. Move the sections by hand"
                )
    for path, text in changes.items():
        if text is None:
            path.unlink()
        else:
            path.write_text(text)
    return result
