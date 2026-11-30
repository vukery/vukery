"""``vuk it NAME``: create a new machine folder, ready to play and test (like ``rails new``).

The files come from ``vukery/templates/machine/``. Each template ends in
``.tmpl`` (so vukery's own tools don't treat it as vukery code) and may use:

- ``{{name}}``: the machine's folder name;
- ``{{module}}``: the same, as a Python identifier (for the spec file);
- ``{{version}}``: the vukery version that made the machine, which its
  ``pyproject.toml`` pins.

``gitignore`` and ``python-version`` become dotfiles. The asset folders are
created empty, with a ``.gitkeep`` so git keeps them.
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
NAME = re.compile(r"[a-z][a-z0-9_-]*")


def create_machine(folder: Path) -> list[Path]:
    """Create a machine in ``folder`` (new or empty). Returns the files created, relative to it."""
    name = folder.name
    if not NAME.fullmatch(name):
        raise ConfigError(
            f"{name!r} isn't a good machine name: use lowercase letters, digits, - and _, "
            "starting with a letter (e.g. combat, grand-prix)"
        )
    if folder.exists() and any(folder.iterdir()):
        raise ConfigError(f"{folder} already exists and isn't empty")
    values = {"{{name}}": name, "{{module}}": name.replace("-", "_"), "{{version}}": __version__}

    def fill(text: str) -> str:
        for key, value in values.items():
            text = text.replace(key, value)
        return text

    created: list[Path] = []
    for template in sorted(TEMPLATE.rglob("*.tmpl")):
        relative = Path(fill(str(template.relative_to(TEMPLATE).with_suffix(""))))
        if relative.name in DOTFILES:
            relative = relative.with_name("." + relative.name)
        target = folder / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(fill(template.read_text()))
        created.append(relative)
    for asset in ASSET_FOLDERS:
        keep = Path("assets") / asset / ".gitkeep"
        (folder / keep).parent.mkdir(parents=True, exist_ok=True)
        (folder / keep).touch()
        created.append(keep)
    from vukery.organize import organize

    # the template is one file: each section goes to its own, by convention
    organized = organize(folder)
    created += [Path("config") / file for file in organized.created]
    return sorted(set(created))


TOP_LEVEL = re.compile(r"[^\s#]")


def set_font(game_dir: Path, font: str, system: list[str] | None = None) -> tuple[Path, list[Path]]:
    """``vuk it --font NAME``: make ``font`` every text's font (``media: font:``, in the config file
    that has ``media:``, or config/media.yaml by convention).

    Only that line changes (or the section is added), so the file's comments and layout stay.
    The name must be one ``vuk what fonts`` lists. Returns the file changed, and the other config
    files whose own ``media: font:`` overrides it.
    """
    import yaml

    from vukery.media import fonts

    config = game_dir / "config"
    if not (config / "machine.yaml").is_file():
        raise ConfigError(
            f"{game_dir.resolve()} isn't a machine folder (no config/machine.yaml): cd into one, "
            "or give it with -C DIR"
        )
    with_media = [
        file
        for file in sorted(config.glob("*.yaml"))
        if any(re.match(r"media:", line) for line in file.read_text().splitlines())
    ]
    path = with_media[0] if with_media else config / CONFIG_FILE["media"]
    known = [*fonts.machine_fonts(game_dir), *(fonts.system_fonts() if system is None else system)]
    if font not in known:
        close = [name for name in known if name.casefold() == font.casefold()]
        hint = (
            f" Did you mean {close[0]!r}?"
            if close
            else " vuk what fonts lists the ones it can use."
        )
        raise ConfigError(f"{font!r} isn't in assets/fonts/ or on this computer.{hint}")
    try:
        bare = yaml.safe_load(f"font: {font}") == {"font": font}
    except yaml.YAMLError:
        bare = False
    value = font if bare else '"' + font.replace("\\", "\\\\").replace('"', '\\"') + '"'
    text = path.read_text() if path.is_file() else _header_for(path, game_dir)
    changed = _with_font(text, value)
    data: Any = yaml.safe_load(changed)
    if _media(data).get("font") != font:
        raise ConfigError(f"couldn't set media: font: in {path}: edit it by hand")
    path.write_text(changed)
    return path, [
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
        if any(line.startswith("media:") for line in lines):
            raise ConfigError("media: is written on one line: edit it by hand")
        return (
            text
            + ("" if text.endswith("\n") or not text else "\n")
            + f"\nmedia:\n  font: {value}\n"
        )
    end = next((i for i in range(start + 1, len(lines)) if TOP_LEVEL.match(lines[i])), len(lines))
    section = [
        i
        for i in range(start + 1, end)
        if lines[i].strip() and not lines[i].lstrip().startswith("#")
    ]
    indent = (
        lines[section[0]][: len(lines[section[0]]) - len(lines[section[0]].lstrip())]
        if section
        else "  "
    )
    for i in section:
        if match := re.match(rf"{indent}font:\s*([^#\n]*?)(\s*#.*)?$", lines[i].rstrip("\n")):
            comment = match.group(2) or ""
            lines[i] = f"{indent}font: {value}{comment}\n"
            return "".join(lines)
    lines.insert(start + 1, f"{indent}font: {value}\n")
    return "".join(lines)
