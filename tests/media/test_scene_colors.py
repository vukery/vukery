"""Scene colors from published values: a text's color and a scene's background, read as they're
drawn."""

import pytest

from vukery.core.errors import ConfigError
from vukery.mc.state import DrawRect, DrawText, MediaState
from vukery.media.scenes import Scene, Text
from vukery.testing import expect


def _state(values):
    scene = Scene(
        Scene(Text("LIT", color="{lanes.text}"), background="{lanes.lit}").placed(width=0.5)
    ).to_data()
    state = MediaState()
    state.apply(
        {
            "type": "welcome",
            "displays": {"main": {"width": 800, "height": 400}},
            "scenes": {"s": scene},
            "showing": {"main": "s"},
            "values": {"lanes": values},
        }
    )
    return state


def describe_colors_from_values():
    def it_draws_the_value_a_mode_published():
        draws = _state({"lit": "00c000", "text": "000000"}).draws("main")
        expect([d.color for d in draws if isinstance(d, DrawRect)]).to_equal(["00c000"])
        expect([d.color for d in draws if isinstance(d, DrawText)]).to_equal(["000000"])

    def it_falls_back_until_the_value_is_a_color():
        draws = _state({"lit": "green"}).draws("main")
        expect([d for d in draws if isinstance(d, DrawRect)]).to_equal([])       # no background
        expect([d.color for d in draws if isinstance(d, DrawText)]).to_equal(["ffffff"])

    def it_still_refuses_a_color_that_is_neither():
        with pytest.raises(ConfigError, match="Not a color"):
            Text("X", color="{lanes lit}")


def describe_colors_to_see_through():
    def it_takes_how_solid_it_is_from_the_last_two_digits():
        draws = _state({"lit": "00000080", "text": "ffffff00"}).draws("main")
        behind, text = draws
        expect(behind.color).to_equal("000000")
        expect(behind.opacity).to_be_close_to(0.5, within=0.01)
        expect(text.opacity).to_equal(0)

    def it_shows_the_black_under_a_displays_own_background():
        state = MediaState()
        state.scenes = {"s": Scene(background="ff800080").to_data()}
        state.showing = {"main": "s"}
        expect(state.background("main")).to_equal("804000")

    def it_refuses_seven_digits():
        with pytest.raises(ConfigError, match="Not a color"):
            Scene(background="0000000")
