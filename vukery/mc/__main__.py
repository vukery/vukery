"""``python -m vukery.mc GAME_DIR [--display NAME] [--windowed] [--audio]``: one game's display
windows.

``vuk us`` starts one of these per display, and the first one plays the
machine's sounds (``--audio``). A machine with sounds but no displays gets
one that only plays sound. Run it by hand to restart a display, or with
``--windowed`` to look at one at its configured size.
"""

import argparse
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any


def main(argv: list[str] | None = None) -> int:
    from vukery.media import protocol

    args = _parser().parse_args(argv)
    config = _checked(args)
    if config is None or (run := _runner()) is None:
        return 1
    port = int(config.section("media").get("port", protocol.DEFAULT_PORT))
    displays = config.section("displays")
    return run(port, {name: dict(entry or {}) for name, entry in displays.items()}, args)


def _checked(args: argparse.Namespace) -> Any:
    """The machine's config, if it has what it was asked to open (if not, it says why)."""
    from vukery.core.config import load_game_config
    from vukery.core.errors import VukeryError

    try:
        config = load_game_config(Path(args.game_dir).resolve())
    except VukeryError as e:
        return _fail(str(e))
    if problem := _problem(config.section("displays"), args):
        return _fail(problem)
    return config


def _runner() -> Callable[[int, dict[str, dict[str, Any]], argparse.Namespace], int] | None:
    """What opens the windows, if pyglet's there."""
    try:
        from vukery.mc.app import Opening, run
    except ImportError:
        return _fail("pyglet is missing: install vukery again")
    return lambda port, displays, args: run(
        port,
        displays,
        Opening(args.display, args.windowed, args.audio),
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m vukery.mc",
        description="vukery's media controller",
    )
    parser.add_argument("game_dir", help="the machine folder")
    parser.add_argument("--display", help="the display to render (default: all of them)")
    parser.add_argument(
        "--windowed",
        action="store_true",
        help="open windows at the displays' size, not full screen",
    )
    parser.add_argument(
        "--audio",
        action="store_true",
        help="play the machine's sounds too (with no displays: only that)",
    )
    return parser


def _problem(displays: dict[str, Any], args: argparse.Namespace) -> str | None:
    """What's wrong with what it was asked to open, if anything."""
    if not displays and not args.audio:
        return "this machine has no displays: section (use --audio to only play sound)"
    if args.display and args.display not in displays:
        return f"no display named {args.display!r} (displays: {', '.join(displays)})"
    return None


def _fail(problem: str) -> None:
    """Say why it can't open the windows: then it opens none."""
    print(f"vukery.mc: {problem}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
