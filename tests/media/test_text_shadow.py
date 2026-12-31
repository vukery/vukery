"""A text's shadow: a copy of it down and to the right, so it stands out over many colors."""

import pytest

from tests.helpers import needs_a_screen
from tests.media.test_shaders import _brushes, _cleared, _read
from vukery.core.errors import ConfigError
from vukery.mc.state import MediaState
from vukery.media.scenes import Scene, Text
from vukery.testing import expect


def _drawn(text):
    state = MediaState()
    state.apply(
        {
            "type": "welcome",
            "displays": {"main": {"width": 800, "height": 400}},
            "scenes": {"s": Scene(text).to_data()},
            "showing": {"main": "s"},
        }
    )
    return state.texts("main")[0]


def describe_a_shadow():
    def it_is_so_many_of_the_displays_pixels_down_and_right():
        drawn = _drawn(Text("3", shadow_offset=2))
        expect(drawn.shadow).to_be_close_to(2 / 400, within=1e-9)
        expect(drawn.shadow_color).to_equal("000000")              # black, unless you say

    def it_takes_a_color():
        expect(_drawn(Text("3", shadow_offset=2, shadow_color="purple")).shadow_color).to_equal(
            "800080"
        )

    def it_goes_with_an_outline():
        drawn = _drawn(Text("3", outline_width=1, shadow_offset=3))
        expect(drawn.outline).to_be_close_to(1 / 400, within=1e-9)
        expect(drawn.shadow).to_be_close_to(3 / 400, within=1e-9)

    def it_isnt_there_unless_asked_for():
        expect(_drawn(Text("3")).shadow).to_equal(0)
        expect("shadow_offset" in Text("3").to_data()).to_equal(False)

    @pytest.mark.parametrize(
        ("settings", "message"),
        [
            ({"shadow_offset": -1}, "shadow_offset is pixels, 0 or more"),
            ({"shadow_offset": 2, "shadow_color": "blackish"}, "Not a color"),
        ],
    )
    def it_explains_a_mistake(settings, message):
        with pytest.raises(ConfigError, match=message):
            Text("3", **settings)


@pytest.fixture
def window():
    needs_a_screen()
    import pyglet

    window = pyglet.window.Window(200, 100, visible=False)
    yield window
    window.close()


def _reds(window, text):
    """How many of the window's pixels are red, with the text drawn white over black."""
    from vukery.mc.app import draw_scene
    from vukery.mc.paint import Box

    state = MediaState()
    state.apply(
        {
            "type": "welcome",
            "displays": {"main": {"width": 200, "height": 100}},
            "scenes": {"s": Scene(text).to_data()},
            "showing": {"main": "s"},
        }
    )
    _cleared(window)
    draw_scene(state, "main", Box(0, 0, window.width, window.height), _brushes(window))
    _, _, data = _read()
    pixels = (data[at : at + 3] for at in range(0, len(data), 4))
    return sum(1 for red, green, blue in pixels if red > 128 and green < 64 and blue < 64)


def describe_drawing_a_shadow():
    def it_shows_down_and_right_of_the_text(window):
        shadowed = Text("WWW", size=0.6, shadow_offset=6, shadow_color="ff0000")
        expect(_reds(window, shadowed)).to_be_greater_than(0)

    def it_isnt_drawn_without_one(window):
        expect(_reds(window, Text("WWW", size=0.6, shadow_color="ff0000"))).to_equal(0)
