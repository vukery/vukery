"""The docs' version: the latest vukery version, where the docs name it.

The docs are read on GitHub as well as on the site, so the version is
written in the pages themselves, where it can be stamped:

- in prose, between markers: ``<!--version-->0.0.53<!--/version-->`` (the
  markers don't show, on GitHub or on the site);
- in an install pin: ``git+https://github.com/vukery/vukery@v0.0.53``.

After ``uv version --bump patch``, run ``uv run python scripts/docs_hooks.py``
to stamp the new version everywhere (the docs specs fail until it's done).

It's also MkDocs' hooks file (mkdocs.yml: ``hooks:``): pages are stamped as
the site is built, every page's footer names the version, and the API reference's pages are
written from the code (``scripts/api_reference.py``).
"""

import re
import sys
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parents[1]
MARKED = re.compile(r"(<!--version-->)[^<]*(<!--/version-->)")
PINNED = re.compile(r"(github\.com/vukery/vukery@v)\d+\.\d+\.\d+")


def version() -> str:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    return str(pyproject["project"]["version"])


def stamp(text: str, current: str | None = None, pins: bool = True) -> str:
    """The text, naming ``current`` (the version in pyproject.toml) wherever it names the latest.
    ``pins=False`` leaves install pins alone (the changelog's entries are history)."""
    current = current or version()
    text = MARKED.sub(rf"\g<1>{current}\g<2>", text)
    return PINNED.sub(rf"\g<1>{current}", text) if pins else text


def history(path: Path) -> bool:
    return path.name == "changelog.md"


def pages() -> list[Path]:
    return sorted((ROOT / "docs").rglob("*.md"))


# --- MkDocs hooks


def on_config(config: Any, **_: Any) -> Any:
    config["copyright"] = (f'vukery {version()} · <a href="https://github.com/vukery/vukery/blob/main/'
                           'docs/changelog.md">changelog</a> · MIT licensed')
    return config


def on_files(files: Any, config: Any, **_: Any) -> Any:
    """The API reference's pages, written from the code as the site's built."""
    from mkdocs.structure.files import File  # noqa: PLC0415: only as the site's built

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from scripts import api_reference, docs_coverage  # noqa: PLC0415: they import vukery

    written = api_reference.pages() | {"events.md": docs_coverage.events_page()}
    for name, text in written.items():
        files.append(File.generated(config, f"reference/api/{name}", content=text))
    return files


def on_page_markdown(markdown: str, page: Any, **_: Any) -> str:
    return stamp(markdown, pins=not history(Path(page.file.src_path)))


# --- stamping the files


def main() -> None:
    current = version()
    for path in pages():
        text = path.read_text()
        if (stamped := stamp(text, current, pins=not history(path))) != text:
            path.write_text(stamped)
            print(f"{path.relative_to(ROOT)}: {current}")


if __name__ == "__main__":
    main()
