"""``vuk it NAME``: create a new machine folder, ready to play and test (like ``rails new``).

The files come from ``vukery/templates/machine/``. Each template ends in
``.tmpl`` (so vukery's own tools don't treat it as vukery code) and may use:

- ``{{name}}``: the machine's folder name;
- ``{{module}}``: the same, as a Python identifier (for the spec file);
- ``{{version}}``: the vukery version that made the machine, which its
  ``pyproject.toml`` pins.

``gitignore`` and ``python-version`` become dotfiles. The asset folders are
created empty, with a ``.gitkeep`` so git keeps them. ``CLAUDE.md`` is a link to
``AGENTS.md``, for agents that read only their own file.
"""

import re
from pathlib import Path
from typing import Any, cast

from vukery import __version__
from vukery.core.config import CONFIG_FILE
from vukery.core.errors import ConfigError

TEMPLATE = Path(__file__).parent / "templates" / "machine"
DOTFILES = {"gitignore", "python-version"}
ASSET_FOLDERS = ("sounds", "images", "videos", "fonts")
LINKS = {"CLAUDE.md": "AGENTS.md"}      # a file, and the one it links to
NAME = re.compile(r"[a-z][a-z0-9_-]*")


def create_machine(folder: Path) -> list[Path]:
    """Create a machine in ``folder`` (new or empty). Returns the files created, relative to it."""
    from vukery.organize import organize

    _check_new(folder)
    created = [*_from_templates(folder), *_asset_folders(folder), *_links(folder)]
    # the template is one file: each section goes to its own, by convention
    organized = organize(folder)
    created += [Path("config") / file for file in organized.created]
    return sorted(set(created))


def _check_new(folder: Path) -> None:
    if not NAME.fullmatch(folder.name):
        raise ConfigError(
            f"{folder.name!r} isn't a good machine name: use lowercase letters, digits, - and _, "
            "starting with a letter (e.g. combat, grand-prix)"
        )
    if folder.exists() and any(folder.iterdir()):
        raise ConfigError(f"{folder} already exists and isn't empty")


def _from_templates(folder: Path) -> list[Path]:
    """Each template, filled in, in its place."""
    name = folder.name
    values = {"{{name}}": name, "{{module}}": name.replace("-", "_"), "{{version}}": __version__}
    created: list[Path] = []
    for template in sorted(TEMPLATE.rglob("*.tmpl")):
        relative = _made_from(template, values)
        target = folder / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(_filled(template.read_text(), values))
        created.append(relative)
    return created


def _links(folder: Path) -> list[Path]:
    """Each of ``LINKS``, a link to its file."""
    for link, target in LINKS.items():
        (folder / link).symlink_to(target)
    return [Path(link) for link in LINKS]


def _made_from(template: Path, values: dict[str, str]) -> Path:
    """Where a template's file goes in the machine: dotfiles with their dot."""
    relative = Path(_filled(str(template.relative_to(TEMPLATE).with_suffix("")), values))
    return relative.with_name("." + relative.name) if relative.name in DOTFILES else relative


def _filled(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace(key, value)
    return text


def _asset_folders(folder: Path) -> list[Path]:
    """The asset folders, each with a ``.gitkeep`` so git keeps it."""
    created: list[Path] = []
    for asset in ASSET_FOLDERS:
        keep = Path("assets") / asset / ".gitkeep"
        (folder / keep).parent.mkdir(parents=True, exist_ok=True)
        (folder / keep).touch()
        created.append(keep)
    return created


TOP_LEVEL = re.compile(r"[^\s#]")


def set_font(game_dir: Path, font: str, system: list[str] | None = None) -> tuple[Path, list[Path]]:
    """``vuk it --font NAME``: make ``font`` every text's font (``media: font:``, in the config file
    that has ``media:``, or config/media.yaml by convention).

    Only that line changes (or the section is added), so the file's comments and layout stay.
    The name must be one ``vuk what fonts`` lists. Returns the file changed, and the other config
    files whose own ``media: font:`` overrides it.
    """
    config = game_dir / "config"
    if not (config / "machine.yaml").is_file():
        raise ConfigError(
            f"{game_dir.resolve()} isn't a machine folder (no config/machine.yaml): cd into one, "
            "or give it with -C DIR"
        )
    path = _media_file(config)
    _check_font(game_dir, font, system)
    _font_set(path, game_dir, font)
    return path, _overriding(config, path)


def _media_file(config: Path) -> Path:
    """The config file with ``media:`` in it, or config/media.yaml by convention."""
    with_media = [
        file
        for file in sorted(config.glob("*.yaml"))
        if any(re.match(r"media:", line) for line in file.read_text().splitlines())
    ]
    return with_media[0] if with_media else config / CONFIG_FILE["media"]


def _check_font(game_dir: Path, font: str, system: list[str] | None) -> None:
    """A font the machine has, or this computer: ``system``'s, if given."""
    from vukery.media import fonts

    known = [*fonts.machine_fonts(game_dir), *(fonts.system_fonts() if system is None else system)]
    if font not in known:
        close = [name for name in known if name.casefold() == font.casefold()]
        hint = (
            f" Did you mean {close[0]!r}?"
            if close
            else " vuk what fonts lists the ones it can use."
        )
        raise ConfigError(f"{font!r} isn't in assets/fonts/ or on this computer.{hint}")


def _yaml_value(font: str) -> str:
    """The font's name as YAML says it: in quotes, unless it reads the same without."""
    import yaml

    try:
        bare = yaml.safe_load(f"font: {font}") == {"font": font}
    except yaml.YAMLError:
        bare = False
    return font if bare else '"' + font.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _font_set(path: Path, game_dir: Path, font: str) -> None:
    """``media: font:`` set in ``path``, if YAML reads it back as that font."""
    import yaml

    text = path.read_text() if path.is_file() else _header_for(path, game_dir)
    changed = _with_font(text, _yaml_value(font))
    data: Any = yaml.safe_load(changed)
    if _media(data).get("font") != font:
        raise ConfigError(f"couldn't set media: font: in {path}: edit it by hand")
    path.write_text(changed)


def _overriding(config: Path, path: Path) -> list[Path]:
    """The other config files with a ``media: font:`` of their own."""
    import yaml

    return [
        other
        for other in sorted(config.rglob("*.yaml"))
        if other != path and "font" in _media(yaml.safe_load(other.read_text()))
    ]


def _header_for(path: Path, game_dir: Path) -> str:
    from vukery.organize import header

    return header(path.name, game_dir.resolve().name)


def _media(data: Any) -> dict[str, Any]:
    """A config file's ``media:`` section, or nothing."""
    media: Any = cast(Any, data).get("media") if isinstance(data, dict) else None
    return cast(dict[str, Any], media) if isinstance(media, dict) else {}


def _with_font(text: str, value: str) -> str:
    """``text`` (a machine.yaml) with ``media: font: value``, changing as little as it can."""
    lines = text.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if re.match(r"media:\s*(#.*)?$", line)), None)
    if start is None:
        return _with_media(text, lines, value)
    end = next((i for i in range(start + 1, len(lines)) if TOP_LEVEL.match(lines[i])), len(lines))
    section = [
        i
        for i in range(start + 1, end)
        if lines[i].strip() and not lines[i].lstrip().startswith("#")
    ]
    indent = _indent(lines, section)
    if not _replaced(lines, section, indent, value):
        lines.insert(start + 1, f"{indent}font: {value}\n")
    return "".join(lines)


def _with_media(text: str, lines: list[str], value: str) -> str:
    """A ``media:`` section, added at the end, with the font."""
    if any(line.startswith("media:") for line in lines):
        raise ConfigError("media: is written on one line: edit it by hand")
    return text + ("" if text.endswith("\n") or not text else "\n") + f"\nmedia:\n  font: {value}\n"


def _indent(lines: list[str], section: list[int]) -> str:
    """How far in the section's settings are (two spaces, in an empty one)."""
    if not section:
        return "  "
    first = lines[section[0]]
    return first[: len(first) - len(first.lstrip())]


def _replaced(lines: list[str], section: list[int], indent: str, value: str) -> bool:
    """The section's ``font:`` changed to ``value``, keeping its comment, if it has one."""
    for i in section:
        if match := re.match(rf"{indent}font:\s*([^#\n]*?)(\s*#.*)?$", lines[i].rstrip("\n")):
            lines[i] = f"{indent}font: {value}{match.group(2) or ''}\n"
            return True
    return False
