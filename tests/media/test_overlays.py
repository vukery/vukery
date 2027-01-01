"""Overlays: scenes drawn over whatever a display shows; and scenes with rounded corners."""

from pathlib import Path

import pytest

from vukery.core.errors import ConfigError
from vukery.mc.state import DrawRect, MediaState
from vukery.media.scenes import Scene, Text
from vukery.testing import GameRig, expect

EXAMPLE = Path(__file__).parents[2] / "examples" / "display"


class Clock:  # a media controller's clock, moved by hand
    def __init__(self):
        self.time = 0.0

    def __call__(self):
        return self.time


def _hint():
    box = Scene(
        Text("HOLD FOR TIPS", size=0.5),
        background="00000099",
        corner_radius=0.3,
        corners=("bottom_left",),
    )
    return Scene(box.placed(x=0.8, y=0.95, width=0.4, height=0.1))


def _state(clock, overlays=None):
    state = MediaState(now=clock)
    state.apply(
        {
            "type": "welcome",
            "displays": {"main": {"width": 800, "height": 480}},
            "scenes": {
                "score": Scene(Text("SCORE")).to_data(),
                "next": Scene(Text("NEXT"), background="ff0000").to_data(),
                "hint": _hint().to_data(),
                "hello": Scene(Text("HELLO").enters("top", seconds=1)).to_data(),
            },
            "showing": {"main": "score"},
            "overlays": overlays or {},
        }
    )
    return state


def _texts(state):
    return [(t.text, round(t.x, 3), round(t.y, 3)) for t in state.texts("main")]


def _overlay(state, *names):
    state.apply({"type": "overlays", "display": "main", "scenes": list(names)})


def describe_an_overlay():
    @pytest.fixture
    def clock():
        return Clock()

    def it_is_drawn_over_the_scene(clock):
        state = _state(clock)
        _overlay(state, "hint")
        expect([text for text, _, _ in _texts(state)]).to_equal(["SCORE", "HOLD FOR TIPS"])

    def it_has_no_background_but_its_own(clock):
        state = _state(clock)
        _overlay(state, "hint")
        pages = state.pages("main")
        expect([page.background for page in pages]).to_equal(["000000", None])
        kinds = [type(draw).__name__ for draw in pages[1].draws]
        expect(kinds).to_equal(["DrawRect", "DrawText"])

    def it_stays_put_while_scenes_push_one_another_out_under_it(clock):
        state = _state(clock)
        _overlay(state, "hint")
        enter = {"side": "right", "seconds": 1}
        state.apply({"type": "show", "display": "main", "scene": "next", "enter": enter})
        clock.time = 0.5
        expect(_texts(state)).to_equal(
            [("SCORE", -0.25, 0.5), ("NEXT", 0.75, 0.5), ("HOLD FOR TIPS", 0.8, 0.95)]
        )

    def it_isnt_pushed_out_with_the_scene(clock):
        state = _state(clock)
        _overlay(state, "hint")
        enter = {"side": "right", "seconds": 1}
        state.apply({"type": "show", "display": "main", "scene": "next", "enter": enter})
        expect([page.background for page in state.pushes["main"].pages]).to_equal(["000000"])

    def it_goes_when_its_taken_off(clock):
        state = _state(clock)
        _overlay(state, "hint")
        _overlay(state)
        expect(_texts(state)).to_equal([("SCORE", 0.5, 0.5)])

    def it_plays_its_actors_entrances(clock):
        state = _state(clock)
        _overlay(state, "hello")
        expect(_texts(state)[1][2]).to_be_greater_than(1)
        clock.time = 1
        expect(_texts(state)[1]).to_equal(("HELLO", 0.5, 0.5))

    def it_doesnt_replay_them_for_one_already_up_when_it_connects(clock):
        state = _state(clock, overlays={"main": ["hello"]})
        expect(_texts(state)[1]).to_equal(("HELLO", 0.5, 0.5))


def describe_rounded_corners():
    def it_rounds_the_corners_it_names_by_a_fraction_of_its_height():
        state = _state(Clock())
        _overlay(state, "hint")
        rect = next(d for d in state.draws("main") if isinstance(d, DrawRect))
        expect(rect.corners).to_equal(("bottom_left",))
        expect(rect.radius).to_be_close_to(0.03, within=0.0001)       # 0.3 of 0.1

    def it_rounds_all_four_by_default():
        data = Scene(background="000000", corner_radius=0.2).to_data()
        expect(data["corners"]).to_equal(["bottom_left", "top_left", "top_right", "bottom_right"])

    def it_leaves_them_square_without_a_radius():
        expect("corners" in Scene(background="000000").to_data()).to_equal(False)

    @pytest.mark.parametrize(
        ("settings", "message"),
        [
            ({"corner_radius": 0.6}, "0 to 0.5"),
            ({"corner_radius": 0.2, "corners": ("top",)}, "Not a corner: 'top'"),
        ],
    )
    def it_explains_a_mistake(settings, message):
        with pytest.raises(ConfigError, match=message):
            Scene(background="000000", **settings)


def describe_showing_an_overlay():
    @pytest.fixture
    def rig():
        rig = GameRig(EXAMPLE)
        rig.messages = []
        rig.machine.media.attach(rig.messages.append)
        rig.messages.clear()
        yield rig
        rig.stop()

    def _overlays(rig):
        return [message for message in rig.messages if message["type"] == "overlays"]

    def it_says_which_overlays_are_up_lowest_first(rig):
        mode = rig.mode("start_screen")
        mode.show_scene("score", is_overlay=True, priority=1)
        mode.show_scene("start_screen", is_overlay=True)
        expect(_overlays(rig)[-1]["scenes"]).to_equal(["start_screen", "score"])
        expect(rig.overlays()).to_equal(["start_screen", "score"])

    def it_leaves_the_scene_on_the_display_alone(rig):
        mode = rig.mode("start_screen")
        mode.show_scene("score", is_overlay=True, priority=100)
        expect(rig.scene()).to_equal("start_screen")
        expect([m for m in rig.messages if m["type"] == "show"]).to_equal([])

    def it_goes_with_remove_scene(rig):
        mode = rig.mode("start_screen")
        mode.show_scene("score", is_overlay=True)
        mode.remove_scene("score")
        expect(rig.overlays()).to_equal([])

    def it_goes_when_its_mode_stops(rig):
        mode = rig.mode("start_screen")
        mode.show_scene("score", is_overlay=True)
        mode.stop()
        rig.advance(0.1)
        expect(rig.overlays()).to_equal([])

    def it_is_in_the_welcome(rig):
        rig.mode("start_screen").show_scene("score", is_overlay=True)
        expect(rig.machine.media.welcome()["overlays"]).to_equal({"main": ["score"]})

    def it_cant_push_the_scene_out(rig):
        with pytest.raises(ValueError, match="is an overlay"):
            rig.mode("start_screen").show_scene("score", is_overlay=True, enters="right")

    def it_leaves_fading_in_to_the_actors(rig):
        with pytest.raises(ValueError, match="its actors fade in"):
            rig.mode("start_screen").show_scene("score", enters="fade")
