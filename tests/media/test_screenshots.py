"""Screenshots of the windows, for whoever can't see them: ``machine.media.screenshots()``, from
``vuk with``."""

import asyncio

import pytest

from tests.helpers import basic_machine, needs_a_screen
from vukery.mc.state import MediaState
from vukery.media import server
from vukery.testing import GameRig, expect


@pytest.fixture
def game(tmp_path):
    rig = GameRig(basic_machine(tmp_path, example="display"))
    yield rig
    rig.stop()


def _window(media, folder):
    """A client that takes its screenshot as soon as it's asked, as a window does as it's drawn."""
    def receive(message):
        if message.get("type") == "screenshot":
            path = f"{message['folder']}/{folder}.png"
            media.handle({"type": "screenshots", "paths": [path]}, from_dashboard=False)

    return receive


def describe_screenshots():
    def it_has_each_window_save_its_own_and_says_where(game, tmp_path):
        media = game.machine.media
        media.attach(_window(media, "main"))
        media.attach(_window(media, "dashboard"), dashboard=True)

        taken = asyncio.run(media.screenshots(tmp_path / "seen"))

        expect([path.name for path in taken]).to_equal(["dashboard.png", "main.png"])
        expect(taken[0].parent).to_equal(tmp_path / "seen")

    def it_saves_them_in_the_games_data_folder_by_default(game):
        media = game.machine.media
        media.attach(_window(media, "main"))

        taken = asyncio.run(media.screenshots())

        screenshots = game.machine.config.game_dir.resolve() / "data" / "screenshots"
        expect(taken).to_equal([screenshots / "main.png"])

    def it_takes_none_with_nothing_drawing(game):
        expect(asyncio.run(game.machine.media.screenshots())).to_equal([])

    def it_stops_waiting_for_a_window_that_never_says(game, monkeypatch):
        monkeypatch.setattr(server, "SCREENSHOT_SECONDS", 0.05)
        media = game.machine.media
        media.attach(_window(media, "main"))
        media.attach(lambda message: None)

        taken = asyncio.run(media.screenshots())

        expect([path.name for path in taken]).to_equal(["main.png"])

    def it_has_a_window_keep_where_to_save_until_its_drawn():
        state = MediaState()

        state.apply({"type": "screenshot", "folder": "/tmp/seen"})

        expect(state.screenshot_folder).to_equal("/tmp/seen")

    def it_saves_a_drawn_window_as_a_png(tmp_path):
        needs_a_screen()
        import pyglet

        from vukery.mc.app import screenshot

        window = pyglet.window.Window(320, 200, visible=False)
        window.clear()
        path = screenshot(window, str(tmp_path / "seen"), "main")
        window.close()

        expect((tmp_path / "seen" / "main.png").read_bytes()[:4]).to_equal(b"\x89PNG")
        expect(path).to_equal(str(tmp_path / "seen" / "main.png"))
