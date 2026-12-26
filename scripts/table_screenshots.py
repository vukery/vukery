"""The table's pictures for the docs, from Comet Chasers (``examples/comets``): balls in play,
its map painted, and F2, F5 and F3 over the playfield, each as ``vuk me`` draws it.

    uv run python scripts/table_screenshots.py [OUT_DIR]

OUT_DIR defaults to ``docs/images/table``.
"""

import shutil
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PIL import Image

from vukery.dashboard.app import DashboardView
from vukery.dashboard.balls import Balls
from vukery.dashboard.table_editing import TableEditing
from vukery.testing import GameRig

COMETS = Path(__file__).parents[1] / "examples" / "comets"
OUT = Path(__file__).parents[1] / "docs" / "images" / "table"
SIZE = (1200, 800)            # the window, in points
FRAME = 1 / 60                # seconds a frame
WIDTH = 360                   # pixels: each picture's width in the docs, at twice that


class Shooting:
    """Comet Chasers, played in a window nobody sees, its playfield drawn into pictures."""

    def __init__(self, game: GameRig):
        import pyglet

        self.game, self.now = game, 0.0
        self.window = pyglet.window.Window(*SIZE, visible=False)
        self.balls = Balls(game.dashboard, self._press, lambda: self.now)
        self.view = DashboardView(self.window, game.dashboard, self.balls.tell,
                                  now=game.clock.now)
        self.editing = TableEditing(self.balls, self.view)

    def run(self, seconds: float, after: Callable[[], None] = lambda: None) -> None:
        """The game and its table played on, drawn every frame."""
        for _ in range(round(seconds / FRAME)):
            self.now += FRAME
            self.game.advance(FRAME)
            self.window.switch_to()
            self.window.dispatch_events()
            self.view.draw(between=lambda: self.balls.frame(self.view.area("playfield")))
            after()

    def shoot(self, out: Path) -> None:
        """The playfield as it's drawn now, into ``out`` (a .webp)."""
        import pyglet

        buffer: Any = pyglet.image.get_buffer_manager().get_color_buffer()
        png = out.with_suffix(".png")
        buffer.save(str(png))
        with Image.open(png) as window:
            playfield = window.crop(_box(self.view.area("playfield"), window))
        height = round(playfield.height * 2 * WIDTH / playfield.width)
        playfield.resize((2 * WIDTH, height), Image.Resampling.LANCZOS).save(out, quality=85)
        png.unlink()
        print(out)

    def _press(self, message: dict[str, Any]) -> None:
        self.game.machine.set_switch(str(message["name"]), int(message["state"]))


def _box(area: Any, window: Image.Image) -> tuple[int, int, int, int]:
    """A pane (pixels, from the bottom left) in the window's picture (from the top left)."""
    top = window.height - (area.y + area.h)
    return round(area.x), round(top), round(area.x + area.w), round(window.height - area.y)


def _pictures(shooting: Shooting, out: Path) -> None:
    """In play, then F2, F5 and F3 over the same table."""
    balls = shooting.balls
    shooting.game.start_game()
    shooting.run(1.0)
    table = balls.play.table if balls.play else None
    assert table is not None
    table.add(0.30, 1.35).vx = 0.4                    # rolling between the pops
    table.add(0.45, 1.79, level="observatory").vx = 0.6   # on the ramp, over the playfield
    shooting.run(0.25)
    shooting.shoot(out / "playing.webp")
    for picture, setup in (("f2", lambda: _show(balls, False)), ("f5", lambda: _show(balls, True)),
                           ("f3", lambda: _edit(shooting))):
        setup()
        shooting.run(FRAME, after=shooting.editing.draw)
        shooting.shoot(out / f"{picture}.webp")


def _show(balls: Balls, is_painted: bool) -> None:
    balls.showing, balls.is_painted_map = "playfield", is_painted


def _edit(shooting: Shooting) -> None:
    shooting.balls.showing = None
    shooting.editing.key_press("f3")


def _painted(out: Path) -> None:
    """Comet Chasers' art beside its map, as painted."""
    with Image.open(COMETS / "assets" / "images" / "playfield.png") as art, \
            Image.open(COMETS / "assets" / "table" / "playfield.png") as map_:
        size = (WIDTH, 2 * WIDTH)
        both = Image.new("RGB", (2 * WIDTH + 16, 2 * WIDTH), (30, 30, 36))
        both.paste(art.convert("RGB").resize(size, Image.Resampling.LANCZOS), (0, 0))
        both.paste(map_.convert("RGB").resize(size, Image.Resampling.NEAREST), (WIDTH + 16, 0))
    both.save(out / "painted.webp", quality=90)
    print(out / "painted.webp")


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    out.mkdir(parents=True, exist_ok=True)
    _painted(out)
    with tempfile.TemporaryDirectory() as temp:
        game_dir = Path(temp) / "comets"
        shutil.copytree(COMETS, game_dir, ignore=shutil.ignore_patterns("data", "log", ".venv"))
        game = GameRig(game_dir, has_dashboard=True)
        try:
            _pictures(Shooting(game), out)
        finally:
            game.stop()


if __name__ == "__main__":
    main()
