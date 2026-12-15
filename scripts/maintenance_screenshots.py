"""Screenshots of a machine's maintenance mode, for the docs.

Runs the machine in the test environment, walks through the maintenance
menus with its own buttons, and draws each screen with the media
controller's drawing code into a PNG.

    uv run --with pillow python scripts/maintenance_screenshots.py GAME_DIR OUT_DIR \\
        [--size 1280x720] [--audits data/audits.yaml] [--font Quicksand-Regular.ttf]

``--size`` draws the first display at that size instead of its own;
``--audits`` starts from a machine's audits file (a copy: it isn't changed);
``--font`` adds a font file the machine has installed and this computer
doesn't (for this run only: nothing is installed).
"""

import argparse
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from vukery.mc.app import FontBook, ImageBook, draw
from vukery.mc.state import MediaState
from vukery.testing import GameRig

SETTLE_SECONDS = 10.0   # long enough for every entrance to be over


def _copy(game_dir: Path, folder: Path, size: tuple[int, int] | None) -> Path:
    """A copy of the machine to run, with its first display at ``size``."""
    copy = folder / "machine"
    shutil.copytree(
        game_dir,
        copy,
        ignore=shutil.ignore_patterns(".venv", ".git", "data", "logs", "__pycache__"),
    )
    if size is None:
        return copy

    media = copy / "config" / "media.yaml"
    config: dict[str, Any] = yaml.safe_load(media.read_text())
    first = next(iter(config["displays"]))
    config["displays"][first] |= {"width": size[0], "height": size[1]}
    media.write_text(yaml.safe_dump(config, sort_keys=False))
    return copy


class Camera:
    """Draws the first display's scene, as the media controller does, into PNGs."""

    def __init__(self, game: GameRig, out: Path, fonts: list[Path]) -> None:
        import pyglet

        for font in fonts:
            pyglet.font.add_file(str(font))
        self.out = out
        self.time = 0.0
        self.state = MediaState(now=lambda: self.time)
        game.machine.media.attach(self.state.apply)
        self.display = next(iter(self.state.displays))
        width = int(self.state.displays[self.display]["width"])
        height = int(self.state.displays[self.display]["height"])
        self.size = (width, height)
        self.window = pyglet.window.Window(width, height, visible=False)
        self.fonts, self.images = FontBook(), ImageBook()

    def _frame(self) -> Any:
        import pyglet

        self.window.dispatch_events()
        draw(self.window, self.state, self.display, self.fonts, self.images)
        return pyglet.image.get_buffer_manager().get_color_buffer()

    def shoot(self, name: str) -> None:
        self.time += SETTLE_SECONDS
        path = self.out / f"{name}.png"
        self._frame().save(str(path))

        # a HiDPI screen (a Mac's) draws twice the pixels: back to the display's size
        from PIL import Image

        with Image.open(path) as picture:
            if picture.size != self.size:
                picture.resize(self.size, Image.Resampling.LANCZOS).save(path)
        print(path.name)


def _buttons(game: GameRig) -> tuple[Callable[[], None], Callable[[], None], Callable[[], None]]:
    """The machine's left flipper, right flipper and start, each a press."""
    switches = game.machine.switches

    def tagged(tag: str) -> str:
        return switches.tagged(tag)[0].name

    left, right, start = tagged("left_flipper"), tagged("right_flipper"), tagged("start")
    return (
        lambda: game.switch(left),
        lambda: game.switch(right),
        lambda: game.switch(start),
    )


def _enter(game: GameRig) -> None:
    switches = game.machine.switches
    flippers = [switches.tagged(f"{side}_flipper")[0].name for side in ("left", "right")]
    start = switches.tagged("start")[0].name

    game.switch(*flippers, state="active")
    game.switch(start, state="active")
    game.advance(3)
    game.switch(start, *flippers, state="inactive")


def _back(game: GameRig) -> None:
    switches = game.machine.switches
    flippers = [switches.tagged(f"{side}_flipper")[0].name for side in ("left", "right")]
    game.switch(*flippers, state="active")
    game.switch(*flippers, state="inactive")


def _to(game: GameRig, right: Callable[[], None], line: str) -> None:
    for _ in range(200):
        if game.screen()[1] == line:
            return
        right()
    raise SystemExit(f"no line {line!r} on {game.screen()[0]}")


def shoot(game: GameRig, camera: Camera) -> None:
    left, right, start = _buttons(game)

    _enter(game)
    camera.shoot("menu")

    start()                                    # TESTS
    camera.shoot("tests")
    start()                                    # SWITCHES
    camera.shoot("switches")
    _back(game)

    right()
    start()                                    # COILS
    right()
    right()
    camera.shoot("coils")
    _back(game)

    right()
    start()                                    # LIGHTS
    for _ in range(5):
        right()
    camera.shoot("lights")
    _back(game)
    _back(game)                                # the menu, on TESTS

    right()
    start()                                    # ADJUSTMENTS
    camera.shoot("adjustments")
    start()                                    # change the volume
    for _ in range(3):
        left()
    camera.shoot("adjustments_volume")
    _back(game)
    _back(game)

    right()
    start()                                    # COIL STRENGTH
    start()
    right()
    camera.shoot("coil_strength")
    _back(game)
    _back(game)

    right()
    start()                                    # AUDITS
    camera.shoot("audits")
    missing = game.machine.auditor.missing_switches()
    if missing:
        _to(game, right, f"{missing[0][0].upper()} MISSING")
        camera.shoot("audits_missing")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("game_dir", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--size", help="the first display's size, as 1280x720")
    parser.add_argument("--audits", type=Path, help="a machine's data/audits.yaml to start from")
    parser.add_argument("--font", type=Path, action="append", default=[], help="a font file")
    args = parser.parse_args()

    size = tuple(int(n) for n in args.size.split("x")) if args.size else None
    args.out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        game_dir = _copy(args.game_dir.resolve(), folder, size)  # type: ignore[arg-type]
        data = folder / "data"
        data.mkdir()
        if args.audits:
            shutil.copy(args.audits, data / "audits.yaml")

        game = GameRig(game_dir, data_dir=data)
        try:
            shoot(game, Camera(game, args.out, args.font))
        finally:
            game.stop()


if __name__ == "__main__":
    main()
