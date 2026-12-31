"""A text on several lines: a \\n starts the next, line_height sizes below."""

import pytest

from vukery.core.errors import ConfigError
from vukery.mc.state import MediaState
from vukery.media.scenes import Scene, Text
from vukery.testing import expect


def _lines(text, values=None):
    state = MediaState()
    state.apply(
        {
            "type": "welcome",
            "displays": {"main": {"width": 800, "height": 400}},
            "scenes": {"s": Scene(text).to_data()},
            "showing": {"main": "s"},
            "values": values or {},
        }
    )
    return state.texts("main")


def describe_lines():
    def it_draws_each_line_below_the_last_with_y_their_middle():
        first, second = _lines(Text("ONE\nTWO", y=0.5, size=0.1))
        expect(first.text).to_equal("ONE")
        expect(second.text).to_equal("TWO")
        expect(first.y).to_be_close_to(0.56, within=1e-9)     # 1.2 sizes apart, by default
        expect(second.y).to_be_close_to(0.44, within=1e-9)

    def it_takes_a_line_height():
        first, second = _lines(Text("ONE\nTWO", size=0.1, line_height=0.6))
        expect(first.y - second.y).to_be_close_to(0.06, within=1e-9)

    def it_splits_a_published_value_too():
        expect(len(_lines(Text("{field.hint}"), {"field": {"hint": "GO\nNOW"}}))).to_equal(2)

    def it_leaves_the_default_out_of_its_data():
        expect("line_height" in Text("3").to_data()).to_equal(False)

    def it_explains_a_mistake():
        with pytest.raises(ConfigError, match="line_height is more than 0"):
            Text("3", line_height=0)
