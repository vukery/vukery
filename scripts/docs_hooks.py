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

import posixpath
import re
import sys
import tomllib
from pathlib import Path
from typing import Any, cast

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
    from mkdocs.structure.files import File  # only as the site's built

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from scripts import api_reference, docs_coverage  # they import vukery

    written = api_reference.pages() | {"events.md": docs_coverage.events_page()}
    for name, text in written.items():
        files.append(File.generated(config, f"reference/api/{name}", content=text))
    return files


def on_page_markdown(markdown: str, page: Any, **_: Any) -> str:
    stamped = stamp(markdown, pins=not history(Path(page.file.src_path)))
    MARKDOWN[page.file.src_uri] = stamped
    return stamped


def on_post_build(config: Any, **_: Any) -> None:
    """``llms.txt`` and ``llms-full.txt``, for agents: every page, in the nav's order, as one
    text (the API reference's as text, from the code), and an index of them."""
    from scripts import api_reference

    api = {f"reference/api/{name}": text for name, text in api_reference.text_pages().items()}
    site = Path(config["site_dir"])
    pages = list(ordered(config["nav"]))
    (site / "llms.txt").write_text(llms_index(pages))
    (site / "llms-full.txt").write_text(llms_full(pages, MARKDOWN | api))


# --- llms.txt and llms-full.txt

SITE = "https://vukery.com/"
MARKDOWN: dict[str, str] = {}          # each page's, as the site's built
LEFT_OUT = {"changelog.md"}            # history: on the site, and linked from the index
RELATIVE = re.compile(r"\]\((?!https?:|#|mailto:)([^)#\s]+\.md)(#[^)\s]*)?\)")


def ordered(nav: list[Any], title: str = "") -> Any:
    """Each page in the nav, in order: its title and its file."""
    for item in nav:
        match item:
            case str():
                yield title, item
            case dict():
                for name, inside in cast(dict[str, Any], item).items():
                    if isinstance(inside, str):
                        yield name, inside
                    else:
                        yield from ordered(inside, name)


def url(page: str) -> str:
    """A page's address on the site."""
    path = page.removesuffix(".md").removesuffix("index").removesuffix("/")
    return SITE + (f"{path}/" if path else "")


def absolute(markdown: str, page: str) -> str:
    """Its links to other pages, as the site's addresses: they're read out of place."""
    def linked(found: re.Match[str]) -> str:
        target = posixpath.normpath(posixpath.join(posixpath.dirname(page), found[1]))
        return f"]({url(target)}{found[2] or ''})"

    return RELATIVE.sub(linked, markdown)


def llms_index(pages: list[tuple[str, str]]) -> str:
    lines = [f"- [{title or page}]({url(page)})" for title, page in pages]
    full = f"Everything, in one file: {SITE}llms-full.txt. Changes: {url('changelog.md')}"
    return "\n".join(["# vukery", "", "> " + INTRO, "", full, "", *lines]) + "\n"


def llms_full(pages: list[tuple[str, str]], markdown: dict[str, str]) -> str:
    texts = [
        f"<!-- {url(page)} -->\n\n{absolute(markdown[page], page).strip()}"
        for _, page in pages
        if page in markdown and page not in LEFT_OUT
    ]
    return "\n\n---\n\n".join([f"# vukery\n\n> {INTRO}", *texts]) + "\n"


INTRO = (
    "A very opinionated pinball framework, based on the Mission Pinball Framework (MPF) 0.57: a "
    "game is Python modes, with YAML only for the hardware and settings."
)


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
