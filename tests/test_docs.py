"""The docs site's config (mkdocs.yml)."""

import ast
import inspect
import re
import textwrap
from pathlib import Path
from typing import Any

import yaml

from scripts import docs_hooks
from vukery import modes
from vukery.core.config import CONFIG_FILES
from vukery.testing import expect

ROOT = Path(__file__).parents[1]
DOCS = ROOT / "docs"


class _IgnoreTags(yaml.SafeLoader):
    """mkdocs.yml has !!python/name tags (for mermaid); they don't matter here."""


_IgnoreTags.add_multi_constructor("tag:yaml.org,2002:python/", lambda *_: None)


def url(page: str) -> str:
    """Where mkdocs serves a page: modes.md and modes/index.md are both modes/."""
    path = page.removesuffix(".md")
    return "" if path == "index" else path.removesuffix("/index").removesuffix("index") + "/"


def redirects() -> dict[str, str]:
    config: Any = yaml.load((ROOT / "mkdocs.yml").read_text(), Loader=_IgnoreTags)  # a SafeLoader
    for plugin in config["plugins"]:
        if isinstance(plugin, dict) and "redirects" in plugin:
            return dict(plugin["redirects"]["redirect_maps"])
    return {}


def describe_the_docs_redirects():
    def it_never_redirects_from_a_page_that_exists():   # it would replace the page with a loop
        pages = {url(str(path.relative_to(DOCS))) for path in DOCS.rglob("*.md")}
        expect(sorted(old for old in redirects() if url(old) in pages)).to_equal([])

    def it_redirects_to_pages_that_exist():
        expect(sorted(new for new in redirects().values() if not (DOCS / new).is_file())).to_equal(
            []
        )


COMBAT = "https://github.com/deathsave/combat"


def prose(text: str) -> str:
    """A page without its code blocks and inline code."""
    outside = text.split("```")[::2]
    return "\n".join(re.sub(r"`[^`]*`", "", part) for part in outside)


def describe_the_docs_version():
    def it_names_the_version_in_pyproject_everywhere_it_names_the_latest():
        stale = [
            str(path.relative_to(DOCS))
            for path in docs_hooks.pages()
            if docs_hooks.stamp(text := path.read_text(), pins=not docs_hooks.history(path)) != text
        ]
        expect(stale).to_equal([])   # run: uv run python scripts/docs_hooks.py

    def it_stamps_markers_and_install_pins():
        text = (
            "**<!--version-->0.0.1<!--/version-->** `vukery@v0.0.1` github.com/vukery/vukery@v0.0.1"
        )
        expect(docs_hooks.stamp(text, "0.0.9")).to_equal(
            "**<!--version-->0.0.9<!--/version-->** `vukery@v0.0.1` github.com/vukery/vukery@v0.0.9"
        )

    def it_leaves_the_changelogs_pins_alone():
        expect(docs_hooks.stamp("github.com/vukery/vukery@v0.0.1", "0.0.9", pins=False)).to_equal(
            "github.com/vukery/vukery@v0.0.1"
        )


def describe_the_config_files_table():
    def it_lists_each_conventional_file_and_its_sections():
        page = (DOCS / "getting-started" / "writing-a-game.md").read_text()
        for file, (_, sections) in CONFIG_FILES.items():
            row = next((line for line in page.splitlines() if line.startswith(f"| `{file}` |")), "")
            expect(row).not_to_equal("")
            expect(re.findall(r"`(\w+)`", row.split("|")[3])).to_equal(sections.split())


def python_blocks(path: Path) -> list[str]:
    """Each ```python block on a page, dedented: a method shown alone is still Python."""
    found = re.finditer(r"^( *)```python\n(.*?)^\1```", path.read_text(), re.DOTALL | re.MULTILINE)
    return [textwrap.dedent(block.group(2)) for block in found]


def parses(code: str) -> bool:
    try:
        ast.parse(code)
    except SyntaxError:
        return False
    return True


def describe_the_docs_pages():
    def it_shows_python_that_parses():
        broken = [
            f"{path.relative_to(DOCS)}: {code.splitlines()[0]}"
            for path in sorted(DOCS.rglob("*.md"))
            for code in python_blocks(path)
            if not parses(code)
        ]
        expect(broken).to_equal([])

    def it_links_every_mention_of_combat_to_its_repo():
        unlinked = [
            str(path.relative_to(DOCS))
            for path in sorted(DOCS.rglob("*.md"))
            if re.search(r"COMBAT(?!\]\(" + re.escape(COMBAT) + r"[/)])", prose(path.read_text()))
        ]
        expect(unlinked).to_equal([])


def describe_the_built_in_modes_pages():
    # each built-in mode's page; a public name is a step, a decision or what it tells
    PAGES = {
        "Attract": "attract-and-game",
        "Game": "attract-and-game",
        "Bonus": "bonus",
        "Credits": "credits",
        "HighScore": "high-score",
        "Maintenance": "maintenance",
        "Match": "match",
        "Replay": "replay",
        "Tilt": "tilt",
    }
    # Mode's own, documented on the modes page
    INHERITED = {"mode_start", "mode_stop", "scene_functions", "player"}

    def _public(name):
        mode = getattr(modes, name)
        found = {}
        for attribute, value in vars(mode).items():
            is_public = not attribute.startswith("_") and attribute not in INHERITED
            if is_public and (inspect.isfunction(value) or isinstance(value, property)):
                found[attribute] = value
        return found

    def it_lists_every_public_step_and_decision_on_its_page():
        for name, page in PAGES.items():
            text = (DOCS / "modes" / "built-in" / f"{page}.md").read_text()
            missing = [attribute for attribute in _public(name) if f"`{attribute}" not in text]
            expect((name, missing)).to_equal((name, []))

    def it_gives_every_one_a_docstring():
        for name in PAGES:
            found = _public(name).items()
            missing = [attribute for attribute, value in found if not (value.__doc__ or "").strip()]
            expect((name, missing)).to_equal((name, []))


def describe_the_coming_from_mpf_page():
    PAGE = DOCS / "getting-started" / "coming-from-mpf.md"

    def it_lists_every_renamed_setting_and_key():
        from vukery.core.errors import RENAMED_SETTINGS
        from vukery.core.modes import RENAMED

        text = PAGE.read_text()
        names = {*RENAMED.values(), *RENAMED_SETTINGS.values()}
        missing = sorted(name for name in names if f"`{name}" not in text)

        expect(missing).to_equal([])

    def it_is_linked_from_every_coming_from_mpf_section():
        unlinked = [
            str(page.relative_to(DOCS))
            for page in DOCS.rglob("*.md")
            if "## Coming from MPF" in page.read_text()
            and "coming-from-mpf.md" not in page.read_text().split("## Coming from MPF")[1]
        ]

        expect(unlinked).to_equal([])
