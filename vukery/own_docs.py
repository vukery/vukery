"""``vuk what docs``: where this vukery's own docs and examples are.

They come with the package, so an agent working on a game reads the docs for the vukery the game
has, not vukery.com's, which are the latest. In a clone of vukery they're the clone's own.
"""

from pathlib import Path

import vukery

PACKAGE = Path(vukery.__file__).parent
CLONE = PACKAGE.parent       # vukery's own folder, when it's run from a clone


def folder(name: str) -> Path | None:
    """The package's copy of ``docs`` or ``examples``, or a clone's own; None if it has neither."""
    for place in (PACKAGE / name, CLONE / name):
        if place.is_dir():
            return place
    return None


def report() -> str:
    """Where they are, and where to start."""
    docs, examples = folder("docs"), folder("examples")
    if docs is None:
        return f"vukery {vukery.__version__} has no docs with it: read https://vukery.com."
    lines = [
        f"vukery {vukery.__version__}'s docs, a Markdown file a page:",
        f"  {docs}",
        "Start with index.md. Moving a game from MPF: getting-started/coming-from-mpf.md.",
        "Game code: getting-started/conventions.md, then modes/index.md.",
    ]
    if examples is not None:
        lines += ["Its examples (reference/ has every config setting):", f"  {examples}"]
    return "\n".join(lines)
