"""A text's outline: a border around each letter, so it reads over a busy picture."""

import pytest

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


def describe_an_outline():
    def it_is_so_many_of_the_displays_pixels_wide():
        drawn = _drawn(Text("3", outline_width=5))
        expect(drawn.outline).to_be_close_to(5 / 400, within=1e-9)
        expect(drawn.outline_color).to_equal("000000")             # black, unless you say

    def it_takes_a_color():
        expect(_drawn(Text("3", outline_width=2, outline_color="ff0000")).outline_color).to_equal(
            "ff0000"
        )

    def it_isnt_there_unless_asked_for():
        expect(_drawn(Text("3")).outline).to_equal(0)
        expect("outline_width" in Text("3").to_data()).to_equal(False)

    @pytest.mark.parametrize(
        ("settings", "message"),
        [
            ({"outline_width": -1}, "0 or more"),
            ({"outline_width": 2, "outline_color": "blackish"}, "Not a color"),
        ],
    )
    def it_explains_a_mistake(settings, message):
        with pytest.raises(ConfigError, match=message):
            Text("3", **settings)
