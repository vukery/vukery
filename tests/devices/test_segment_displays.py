"""Segment displays (segment_displays:): the text stack, a mode's texts, and the change event."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.devices.segment_display import CHANGED, SegmentDisplayConfig
from vukery.testing import GameRig, expect

FRENZY = """
    from vukery import Mode


    class Frenzy(Mode):
        priority = 200
        start_on = "frenzy_starts"
        stop_on = "frenzy_stops"
        is_game = False

        def mode_start(self):
            self.segment_display("display1", "666")
"""


def _displays(config):
    config["segment_displays"] = {
        "display1": {"number": 1},
        "display2": {"number": 2, "size": 4},
    }


@pytest.fixture
def rig(tmp_path):
    game = GameRig(
        basic_machine(
            tmp_path,
            edit=_displays,
            files={"modes/frenzy/mode.py": FRENZY},
        )
    )
    yield game
    game.stop()


def _changes(rig):
    """What segment_display_changed posts, as it's posted."""
    seen = []

    def changed(**kwargs):
        seen.append(kwargs)

    rig.machine.events.add_handler(CHANGED, changed)
    return seen


def describe_the_config():
    def it_has_seven_digits_unless_its_size_says(rig):
        expect(rig.segment_displays("display1").config.size).to_equal(7)
        expect(rig.segment_displays("display2").config.size).to_equal(4)

    def it_keeps_the_number_its_board_calls_it(rig):
        expect(rig.segment_displays("display1").config.number).to_equal("1")

    def it_glows_orange_red_unless_its_default_color_says(rig):
        expect(rig.segment_displays("display1").config.default_color).to_equal((255, 96, 40))

    @pytest.mark.parametrize("color", ["blue", "0000ff", [0, 0, 255]])
    def it_takes_a_default_color_as_lights_do(color):
        config = SegmentDisplayConfig.from_yaml("display1", {"default_color": color})
        expect(config.default_color).to_equal((0, 0, 255))

    def it_names_a_color_it_cant_read():
        with pytest.raises(ConfigError, match="display1: default_color"):
            SegmentDisplayConfig.from_yaml("display1", {"default_color": "bluish"})

    def it_refuses_settings_it_doesnt_take():
        with pytest.raises(ConfigError, match="not supported: color"):
            SegmentDisplayConfig.from_yaml("display1", {"color": "red"})

    @pytest.mark.parametrize("size", [0, "seven", True])
    def it_needs_a_number_of_digits(size):
        with pytest.raises(ConfigError, match="size"):
            SegmentDisplayConfig.from_yaml("display1", {"size": size})


def describe_the_text_stack():
    def it_is_blank_with_nothing_on_it(rig):
        expect(rig.segment_displays("display1")).to_show("", is_flashing=False)

    def it_shows_the_highest_priority(rig):
        display = rig.segment_displays("display1")
        display.add_text("100")
        display.add_text("666", priority=10, key="evil")
        display.add_text("200", priority=5, key="score")
        expect(display).to_show("666")

    def it_shows_whats_underneath_when_a_key_is_removed(rig):
        display = rig.segment_displays("display1")
        display.add_text("100", key="score")
        display.add_text("666", priority=10, key="evil", is_flashing=True)
        display.remove_text("evil")
        expect(display).to_show("100", is_flashing=False)

    def it_replaces_a_text_with_the_same_key(rig):
        display = rig.segment_displays("display1")
        display.add_text("100", key="score")
        display.add_text("110", key="score")
        expect((display.text, len(display.stack))).to_equal(("110", 1))

    def it_shows_the_latest_on_a_tie(rig):
        display = rig.segment_displays("display1")
        display.add_text("100", key="a")
        display.add_text("200", key="b")
        expect(display).to_show("200")

    def it_puts_its_digits_against_the_right(rig):
        display = rig.segment_displays("display2")
        display.add_text("12")
        expect(display.digits).to_equal("  12")
        display.add_text("123456")
        expect(display.digits).to_equal("3456")


def describe_a_change():
    def it_is_posted_with_what_shows(rig):
        seen = _changes(rig)
        rig.segment_displays("display1").add_text("1986", is_flashing=True)
        rig.advance(0.01)
        expect(seen).to_equal(
            [{"display": "display1", "number": "1", "text": "1986", "flashing": True}],
        )

    def it_isnt_posted_when_nothing_shows_differently(rig):
        display = rig.segment_displays("display1")
        display.add_text("666", priority=10, key="evil")
        rig.advance(0.01)
        seen = _changes(rig)
        display.add_text("100", key="score")           # under the 666
        display.add_text("666", priority=20, key="more evil")
        rig.advance(0.01)
        expect(seen).to_equal([])


def describe_a_modes_text():
    def it_shows_at_the_modes_priority(rig):
        display = rig.segment_displays("display1")
        display.add_text("100", priority=199, key="score")
        rig.post("frenzy_starts")
        rig.advance(0.01)
        expect(display).to_show("666")

    def it_is_given_back_when_the_mode_stops(rig):
        display = rig.segment_displays("display1")
        display.add_text("100", key="score")
        rig.post("frenzy_starts")
        rig.advance(0.01)
        rig.post("frenzy_stops")
        rig.advance(0.01)
        expect(display).to_show("100")

    def it_can_be_given_back_sooner_or_blanked(rig):
        frenzy = rig.mode("frenzy")
        display = rig.segment_displays("display1")
        display.add_text("100", key="score")
        rig.post("frenzy_starts")
        rig.advance(0.01)
        frenzy.segment_display("display1", "")
        expect(display).to_show("")
        frenzy.segment_display("display1", None)
        expect(display).to_show("100")

    def it_shows_on_several_at_once_and_flashes(rig):
        frenzy = rig.mode("frenzy")
        frenzy.segment_display(["display1", "display2"], 50, is_flashing=True)
        expect(rig.segment_displays("display1")).to_show("50", is_flashing=True)
        expect(rig.segment_displays("display2")).to_show("50", is_flashing=True)

    def it_refuses_a_display_that_isnt_there(rig):
        with pytest.raises(ConfigError, match="no segment display named display9"):
            rig.mode("frenzy").segment_display("display9", "1")
