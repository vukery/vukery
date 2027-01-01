"""A carousel: scenes in turn, each up for a while, that a player can turn by hand."""

import pytest

from tests.helpers import basic_machine
from vukery.testing import GameRig, expect

MODE = """
from vukery import Carousel, Mode, on
from vukery.shows import sound

from .scenes import splash, tip


class Tips(Mode):
    start_on = "show_tips"
    stop_on = "tips_over"
    is_game = False

    carousel = Carousel(
        Carousel.Item(splash, seconds=15),
        Carousel.Item(tip, value="Shoot the scoop"),
        Carousel.Item(tip, value="Hit the target"),
        seconds=10,
        next_on="s_right_flipper",
        back_on="s_left_flipper",
        show=sound("target_hit"){options},
    )

    @on.event("carousel_tips_showing")
    def showing(self, value):
        self.publish(words=value or "")
"""

SCENES = """
from vukery.media.scenes import Scene, Text, scene


@scene
def splash():
    return Scene(Text("SPLASH"))


@scene
def tip():
    return Scene(Text("{tips.words}"))
"""


MENU = (
    MODE.replace("Carousel.Item(splash, seconds=15)", "splash")
    .replace("seconds=10", "seconds=None")                  # up until it's turned
)


def _rig(tmp_path, options="", mode=MODE):
    files = {
        "modes/tips/mode.py": mode.format(options=options),
        "modes/tips/scenes.py": SCENES,
    }
    return GameRig(basic_machine(tmp_path, files=files, example="display"))


def _entering(rig):
    """The side each scene the mode shows comes in from."""
    sides = []
    mode = rig.mode("tips")
    show_scene = mode.show_scene

    def showing(scene, *args, enters=None, **kwargs):
        sides.append(enters)
        show_scene(scene, *args, enters=enters, **kwargs)

    mode.show_scene = showing
    return sides


@pytest.fixture
def game(tmp_path):
    rig = _rig(tmp_path)
    rig.post("show_tips")
    rig.advance(0.1)
    yield rig
    rig.stop()


def _showing(game):
    return game.last_posted("carousel_tips_showing")


def describe_a_carousel():
    def it_shows_its_first_as_its_mode_starts(game):
        expect(game.scene()).to_equal("splash")
        expect(_showing(game)).to_equal({"index": 0, "value": None})

    def it_turns_on_after_each_ones_seconds(game):
        game.advance(15)
        expect(game.scene()).to_equal("tip")
        expect(_showing(game)["value"]).to_equal("Shoot the scoop")
        game.advance(10)
        expect(_showing(game)["value"]).to_equal("Hit the target")

    def it_goes_round_again(game):
        game.advance(15 + 10 + 10)
        expect(game.scene()).to_equal("splash")
        expect(_showing(game)["index"]).to_equal(0)

    def it_turns_on_and_back_by_hand(game):
        game.switch("s_right_flipper")
        expect(_showing(game)["index"]).to_equal(1)
        game.switch("s_left_flipper", times=2)
        expect(_showing(game)["index"]).to_equal(2)        # back past the first, to the last

    def it_starts_each_ones_seconds_over_as_its_turned(game):
        game.advance(14)
        game.switch("s_right_flipper")
        game.advance(9)
        expect(_showing(game)["index"]).to_equal(1)
        game.advance(1)
        expect(_showing(game)["index"]).to_equal(2)

    def it_slides_each_in_from_the_side_its_turned_from(game):
        sides = _entering(game)
        game.switch("s_right_flipper")
        game.switch("s_left_flipper")
        game.advance(15)
        expect(sides).to_equal(["right", "left", "right"])

    def it_plays_its_sound_as_it_turns(game):
        expect(game).not_to_have_played("target_hit")
        game.switch("s_right_flipper")
        expect(game).to_have_played("target_hit", times=1)

    def it_ends_with_its_mode(game):
        game.post("tips_over")
        game.advance(20)
        expect(game.scene()).not_to_equal("splash")
        expect(game).to_have_posted("carousel_tips_showing", times=1)

    def it_waits_to_be_shown(tmp_path):
        rig = _rig(tmp_path, ",\n        will_start_with_mode=False")
        try:
            rig.post("show_tips")
            rig.advance(20)
            expect(rig).not_to_have_posted("carousel_tips_showing")
            rig.mode("tips").carousel.show()
            expect(rig.scene()).to_equal("splash")
            rig.switch("s_right_flipper")
            expect(_showing(rig)["index"]).to_equal(1)
        finally:
            rig.stop()

    def describe_an_item_that_shows_only_sometimes():        # MPF: a conditional item
        def _sometimes(tmp_path):
            sometimes = MODE.replace(
                'Carousel.Item(tip, value="Hit the target")',
                'Carousel.Item(tip, value="Hit the target", '
                "will_show=lambda mode: not mode.player)",
            )
            return _rig(tmp_path, mode=sometimes)

        def it_shows_while_it_says_yes(tmp_path):
            rig = _sometimes(tmp_path)
            try:
                rig.post("show_tips")
                rig.advance(15 + 10)
                expect(_showing(rig)["value"]).to_equal("Hit the target")
            finally:
                rig.stop()

        def it_is_left_out_while_it_says_no(tmp_path):
            rig = _sometimes(tmp_path)
            try:
                rig.start_game()
                rig.post("show_tips")
                rig.advance(15 + 10)
                expect(_showing(rig)["index"]).to_equal(0)        # round to the splash again
                rig.switch("s_left_flipper")
                expect(_showing(rig)["index"]).to_equal(1)        # back past it, too
            finally:
                rig.stop()

    def describe_a_menu():                                   # MPF's carousel mode
        def _menu(tmp_path):
            rig = _rig(tmp_path, ",\n        select_on=\"s_start\"", mode=MENU)
            rig.post("show_tips")
            rig.advance(0.1)
            return rig

        def it_stays_until_its_turned(tmp_path):
            rig = _menu(tmp_path)
            try:
                rig.advance(60)
                expect(_showing(rig)["index"]).to_equal(0)
                rig.switch("s_right_flipper")
                rig.advance(60)
                expect(_showing(rig)["index"]).to_equal(1)
            finally:
                rig.stop()

        def it_chooses_the_one_showing(tmp_path):
            rig = _menu(tmp_path)
            try:
                rig.switch("s_left_flipper")
                rig.switch("s_start")
                chosen = rig.last_posted("carousel_tips_selected")
                expect(chosen).to_equal({"index": 2, "value": "Hit the target"})
            finally:
                rig.stop()

        def it_chooses_nothing_before_one_shows(tmp_path):
            rig = _rig(tmp_path, ",\n        will_start_with_mode=False", mode=MENU)
            try:
                rig.post("show_tips")
                rig.advance(0.1)
                rig.mode("tips").carousel.select()
                expect(rig).not_to_have_posted("carousel_tips_selected")
            finally:
                rig.stop()

    def it_needs_a_scene():
        from vukery import Carousel

        with pytest.raises(ValueError, match="a scene or more"):
            Carousel()
