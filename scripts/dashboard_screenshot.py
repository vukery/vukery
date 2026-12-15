"""A screenshot of a machine's ``vuk me`` dashboard, for the docs.

Runs the machine in the test environment, starts a game, and draws the
dashboard with its own drawing code into a PNG, as ``vuk me`` shows it.

    uv run --with pillow python scripts/dashboard_screenshot.py GAME_DIR OUT.png \\
        [--size 1280x800] [--seconds 6] [--hold s_shooter_lane] [--tap s_spinner] \\
        [--font Quicksand-Regular.ttf]

``--hold`` closes a switch for the picture (shown green); ``--tap`` hits one
once, after the game starts; ``--seconds`` is how long the game runs before
the picture; ``--font`` adds a font file the machine has installed and this
computer doesn't (for this run only: nothing is installed).
"""

import argparse
import shutil
import tempfile
from pathlib import Path
from typing import Any

from vukery.dashboard.app import WINDOW, DashboardView
from vukery.dashboard.state import DashboardState
from vukery.testing import GameRig


def _copy(game_dir: Path, folder: Path) -> Path:
    copy = folder / "machine"
    shutil.copytree(
        game_dir,
        copy,
        ignore=shutil.ignore_patterns(".venv", ".git", "data", "log", "logs", "__pycache__"),
    )
    return copy


def _play(game: GameRig, taps: list[str], holds: list[str], seconds: float) -> None:
    """Start a game, plunge the ball if it waits in a plunger lane, hit what's asked, and let it
    run."""
    game.start_game()
    game.settle()
    if game.machine.ball_devices and _waiting_to_plunge(game):
        game.plunge()

    for name in taps:
        game.switch(name)
        game.advance(0.5)
    game.advance(seconds)
    for name in holds:
        game.switch(name, state="active")
    game.advance(0.2)


def _waiting_to_plunge(game: GameRig) -> bool:
    lanes = [d for d in game.machine.ball_devices.values() if d.config.mechanical_eject]
    return any(lane.counted for lane in lanes)


def shoot(game: GameRig, out: Path, size: tuple[int, int], fonts: list[Path]) -> None:
    import pyglet
    from PIL import Image

    for font in fonts:
        pyglet.font.add_file(str(font))

    clock = game.machine.clock
    state = DashboardState(now=clock.now)
    game.machine.media.attach(state.apply, dashboard=True)
    game.advance(0.2)                       # the welcome, and the first state

    window = pyglet.window.Window(*size, visible=False)
    view = DashboardView(window, state, send=_ignore, now=clock.now)
    window.dispatch_events()
    view.draw()
    buffer: Any = pyglet.image.get_buffer_manager().get_color_buffer()
    buffer.save(str(out))
    window.close()

    # a HiDPI screen (a Mac's) draws twice the pixels: back to the window's size
    with Image.open(out) as picture:
        if picture.size != size:
            picture.resize(size, Image.Resampling.LANCZOS).save(out)
    print(out)


def _ignore(_message: dict[str, Any]) -> None:
    pass                                    # nothing here presses a switch


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("game_dir", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--size", default=f"{WINDOW[0]}x{WINDOW[1]}", help="as 1280x800")
    parser.add_argument("--seconds", type=float, default=6.0, help="the game runs this long")
    parser.add_argument("--tap", action="append", default=[], help="a switch to hit once")
    parser.add_argument("--hold", action="append", default=[], help="a switch held closed")
    parser.add_argument("--font", type=Path, action="append", default=[], help="a font file")
    args = parser.parse_args()

    width, height = (int(n) for n in args.size.split("x"))
    args.out.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        game_dir = _copy(args.game_dir.resolve(), folder)
        data = folder / "data"
        data.mkdir()

        game = GameRig(game_dir, data_dir=data)
        try:
            _play(game, args.tap, args.hold, args.seconds)
            shoot(game, args.out, (width, height), args.font)
        finally:
            game.stop()


if __name__ == "__main__":
    main()
