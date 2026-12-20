"""Switch groups, banks and ladders: what examples/lanes doesn't show."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.testing import GameRig, expect


def _rig(tmp_path, mode="", edit=None):
    files = {"modes/base/mode.py": mode} if mode else None
    return GameRig(basic_machine(tmp_path, example="lanes", edit=edit, files=files))


def _game(tmp_path, mode="", edit=None):
    rig = _rig(tmp_path, mode, edit)
    rig.start_game()
    return rig


IN_ORDER = """
    from vukery import Bank, Mode

    class Base(Mode):
        start_on = "ball_started"
        lanes = Bank("lanes", "l_lanes", is_in_order=True)
"""

ONE_BALL = """
    from vukery import Bank, Ladder, Mode

    class Base(Mode):
        start_on = "ball_started"
        lanes = Bank(
            ["s_lane_a", "s_lane_b"],
            ["l_lane_a", "l_lane_b"],
            is_persistent=False,
            color="red",
        )
        bonus_x = Ladder("l_bonus_x", is_persistent=False)
"""


def describe_switch_groups():
    def it_refuses_an_unknown_switch(tmp_path):
        def edit(config):
            config["switch_groups"]["lanes"].append("s_nope")
        with pytest.raises(ConfigError, match="no switch named s_nope"):
            _rig(tmp_path, edit=edit)

    def it_refuses_a_switch_listed_twice(tmp_path):
        def edit(config):
            config["switch_groups"]["lanes"].append("s_lane_a")
        with pytest.raises(ConfigError, match="listed twice"):
            _rig(tmp_path, edit=edit)

    def it_runs_a_handler_that_takes_nothing(tmp_path):
        game = _game(tmp_path, """
            from vukery import Mode, on

            class Base(Mode):
                start_on = "ball_started"
                player_vars = {"lanes_rolled": 0}

                @on.switch("lanes")
                def any_lane(self):
                    self.player.lanes_rolled += 1
        """)
        try:
            game.switch("s_lane_a")
            game.switch("s_lane_c")
            expect(game.player.lanes_rolled).to_equal(2)
        finally:
            game.stop()

    def it_waits_for_a_hold_on_any_of_its_switches(tmp_path):
        game = _game(tmp_path, """
            from vukery import Mode, on

            class Base(Mode):
                start_on = "ball_started"
                player_vars = {"stuck": None}

                @on.switch("lanes", hold=1)
                def stuck(self, switch):
                    self.player.stuck = switch
        """)
        try:
            game.switch("s_lane_b", state="active")
            game.advance(0.5)
            expect(game.player.stuck).to_be_none()
            game.advance(0.5)
            expect(game.player.stuck).to_equal("s_lane_b")
        finally:
            game.stop()


def describe_banks():
    def it_lights_only_the_next_one_in_order(tmp_path):
        game = _game(tmp_path, IN_ORDER)
        try:
            game.switch("s_lane_b")
            expect(game.player.get("lanes")).to_be_none()
            expect(game.last_posted("lanes_hit")["lit"]).to_be_false()
            game.switch("s_lane_a")
            game.switch("s_lane_b")
            expect(game.player.lanes).to_equal("xx.")
        finally:
            game.stop()

    def it_takes_lists_of_names_and_a_color(tmp_path):
        game = _game(tmp_path, ONE_BALL)
        try:
            game.switch("s_lane_a")
            expect(game.lights("l_lane_a")).to_have_color("red")
            expect(game.lights("l_lane_c")).to_be_off()
        finally:
            game.stop()

    def it_starts_over_each_ball_without_persist(tmp_path):
        game = _game(tmp_path, ONE_BALL)
        try:
            game.switch("s_lane_a")
            game.drain()
            expect(game.player.ball).to_equal(2)
            expect(game.lights("l_lane_a")).to_be_off()
            expect(game.player.get("lanes")).to_be_none()
        finally:
            game.stop()

    def it_gives_its_lights_back_when_the_mode_stops(tmp_path):
        game = _game(tmp_path)
        try:
            game.switch("s_lane_a")
            game.mode("base").stop()
            game.advance()
            expect(game.lights("l_lane_a")).to_be_off()
        finally:
            game.stop()

    def it_lights_one_from_code(tmp_path):
        game = _game(tmp_path)
        try:
            game.mode("base").lanes.light(2)
            game.advance()
            expect(game.player.lanes).to_equal("..x")
            expect(game).not_to_have_posted("lanes_hit")
            expect(game.last_posted("lanes_lit")).to_equal({"index": 2})
        finally:
            game.stop()

    def it_does_not_rotate_when_none_are_lit(tmp_path):
        game = _game(tmp_path)
        try:
            game.switch("s_right_flipper")
            expect(game.player.get("lanes")).to_be_none()
        finally:
            game.stop()

    def it_resets(tmp_path):
        game = _game(tmp_path)
        try:
            game.switch("s_lane_a")
            game.mode("base").lanes.reset()
            expect(game.player.lanes).to_equal("...")
            expect(game.lights("l_lane_a")).to_be_off()
        finally:
            game.stop()

    def it_refuses_switches_and_lights_that_dont_pair_up(tmp_path):
        with pytest.raises(ConfigError, match="one light for each switch"):
            _rig(tmp_path, """
                from vukery import Bank, Mode

                class Base(Mode):
                    lanes = Bank("lanes", "l_bonus_x")
            """)

    def it_refuses_an_unknown_light(tmp_path):
        with pytest.raises(ConfigError, match="no light or light group named l_nope"):
            _rig(tmp_path, """
                from vukery import Bank, Mode

                class Base(Mode):
                    lanes = Bank("lanes", "l_nope")
            """)


def describe_ladders():
    def it_advances_several_steps(tmp_path):
        game = _game(tmp_path, ONE_BALL)
        try:
            game.mode("base").bonus_x.advance(2)
            game.advance()
            expect(game).to_have_posted("bonus_x_advanced", times=2)
            expect(game.lights("l_3x")).to_be_on()
            expect(game.lights("l_4x")).to_be_off()
        finally:
            game.stop()

    def it_starts_over_after_a_reset(tmp_path):
        game = _game(tmp_path, ONE_BALL)
        try:
            ladder = game.mode("base").bonus_x
            ladder.advance(4)
            ladder.reset()
            game.advance()
            expect(ladder.step).to_equal(0)
            expect(ladder.is_complete).to_be_false()
            expect(game.lights("l_2x")).to_be_off()
        finally:
            game.stop()
