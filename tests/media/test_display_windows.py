"""Where a display's window opens: full screen, or placed on its screen with at:."""

from types import SimpleNamespace

import pytest

from vukery.core.errors import ConfigError
from vukery.mc import app
from vukery.mc.app import Brushes, FontBook, Placed, placing
from vukery.mc.paint import Box
from vukery.mc.state import MediaState
from vukery.media.server import DisplayConfig
from vukery.testing import expect

SCREEN = SimpleNamespace(x=1920, y=0)          # the second monitor, right of the first


def describe_a_displays_window():
    def it_fills_its_screen_by_default():
        expect(placing({"width": 800, "height": 480}, SCREEN)).to_equal(
            Placed({"fullscreen": True}),
        )

    def it_goes_where_at_says_on_its_screen_at_its_size():   # two displays on one 1280x480 monitor
        placed = placing({"width": 480, "height": 480, "at": [800, 0]}, SCREEN)
        expect(placed.window).to_equal({"width": 480, "height": 480, "style": "borderless"})
        expect(placed.location).to_equal((2720, 0))

    def it_reads_at_from_the_config():
        config = DisplayConfig.from_yaml("side", {"width": 480, "height": 480, "at": [800, 0]})
        expect(config.at).to_equal((800, 0))
        expect(DisplayConfig.from_yaml("main", {}).at).to_be_none()

    @pytest.mark.parametrize("at", [[800], "800, 0", [-1, 0]])
    def it_explains_a_mistake(at):
        with pytest.raises(ConfigError, match="at is where its window goes"):
            DisplayConfig.from_yaml("side", {"at": at})


def describe_drawing_in_a_window():
    class Window(SimpleNamespace):
        def switch_to(self): ...

        def clear(self): ...

        def get_framebuffer_size(self):
            return self.width, self.height

    def _drawn_in(monkeypatch, window, displays):
        boxes = []
        monkeypatch.setattr(app, "draw_scene", lambda state, name, box, brushes: boxes.append(box))
        state = MediaState()
        state.displays = displays
        app.draw(window, state, "main", Brushes(FontBook(print, bool), None))  # type: ignore[arg-type]
        return boxes[0]

    def it_fills_the_monitor_stretched_by_default(monkeypatch):
        displays = {"main": {"width": 1280, "height": 480}}
        box = _drawn_in(monkeypatch, Window(width=1920, height=1080), displays)
        expect(box).to_equal(Box(0, 0, 1920, 1080))

    def it_keeps_its_shape_letterboxed(monkeypatch):   # black bars above and below
        displays = {"main": {"width": 1280, "height": 480, "is_letterboxed": True}}
        box = _drawn_in(monkeypatch, Window(width=1920, height=1080), displays)
        expect(box).to_equal(Box(0, 180, 1920, 720))

    def it_reads_is_letterboxed_from_the_config():
        letterboxed = DisplayConfig.from_yaml("main", {"is_letterboxed": True})
        expect(letterboxed.is_letterboxed).to_be_true()
        expect(DisplayConfig.from_yaml("main", {}).is_letterboxed).to_be_false()
