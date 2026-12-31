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


def _ladder(options):
    """A mode with a bonus X ladder of four steps (l_2x to l_5x), set up with ``options``."""
    return f"""
    from vukery import Ladder, Mode

    class Base(Mode):
        start_on = "ball_started"
        bonus_x = Ladder("l_bonus_x", is_persistent=False, {options})
"""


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
            expect(game.player.lanes).to_equal("...")           # out of order: nothing lit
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
            expect(game.player.lanes).to_equal("...")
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

    def it_lights_each_light_its_own_color(tmp_path):
        game = _game(tmp_path, """
            from vukery import Bank, Mode

            class Base(Mode):
                start_on = "ball_started"
                lanes = Bank("lanes", "l_lanes", color=["red", "blue", "green"])
        """)
        try:
            game.switch("s_lane_a")
            game.switch("s_lane_c")
            game.advance()
            expect(game.lights("l_lane_a")).to_have_color("red")
            expect(game.lights("l_lane_c")).to_have_color("green")
        finally:
            game.stop()

    def it_refuses_colors_that_dont_pair_up(tmp_path):
        with pytest.raises(ConfigError, match="2 colors for 3 lights"):
            _rig(tmp_path, """
                from vukery import Bank, Mode

                class Base(Mode):
                    lanes = Bank("lanes", "l_lanes", color=["red", "blue"])
            """)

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

    def it_says_how_many_steps_are_left(tmp_path):
        game = _game(tmp_path, ONE_BALL)
        try:
            game.mode("base").bonus_x.advance(3)
            game.advance()
            expect(game.last_posted("bonus_x_advanced")).to_equal({"step": 3, "left": 1})
        finally:
            game.stop()

    def describe_going_down():
        def it_takes_the_top_step_first(tmp_path):
            game = _game(tmp_path, _ladder("is_going_down=True"))
            try:
                game.mode("base").bonus_x.advance()
                game.advance()
                expect(game.lights("l_5x")).to_be_on()
                expect(game.lights("l_2x")).to_be_off()
            finally:
                game.stop()

    def describe_unlighting():
        def it_starts_with_every_step_lit(tmp_path):
            game = _game(tmp_path, _ladder("will_unlight=True"))
            try:
                game.advance()
                expect(game.lights("l_2x")).to_be_on()
                expect(game.lights("l_5x")).to_be_on()
            finally:
                game.stop()

        def it_puts_out_a_light_each_step(tmp_path):
            game = _game(tmp_path, _ladder("will_unlight=True"))
            try:
                game.mode("base").bonus_x.advance(2)
                game.advance()
                expect(game.lights("l_3x")).to_be_off()
                expect(game.lights("l_4x")).to_be_on()
            finally:
                game.stop()

        def it_puts_out_the_top_one_first_going_down(tmp_path):
            game = _game(tmp_path, _ladder("is_going_down=True, will_unlight=True"))
            try:
                game.mode("base").bonus_x.advance()
                game.advance()
                expect(game.lights("l_5x")).to_be_off()
                expect(game.lights("l_4x")).to_be_on()
            finally:
                game.stop()

        def it_is_dark_when_complete(tmp_path):
            game = _game(tmp_path, _ladder("will_unlight=True"))
            try:
                game.mode("base").bonus_x.advance(4)
                game.advance()
                expect(game).to_have_posted("bonus_x_complete")
                expect(game.lights("l_2x")).to_be_off()
                expect(game.lights("l_5x")).to_be_off()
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


COUNTED = """
    from vukery import Counter, Ladder, Mode

    class Bombs(Counter):
        def shown(self, counter):
            counter.mode.seen.append((counter.step, counter.left))

    class Tiers(Ladder):
        def color_of(self, step, name, ladder):
            return "blue" if step == ladder.step else {"low": "green", "high": "red"}[name]

    class Base(Mode):
        start_on = "ball_started"
        seen = []
        bombs = Bombs(["B", "O", "M", "B", "S"], is_persistent=False)
        tiers = Tiers("l_bonus_x", steps=["low", "low", "high", "high"], is_persistent=False)
"""


def describe_counters():
    def it_counts_with_no_lights(tmp_path):
        game = _game(tmp_path, COUNTED)
        try:
            game.mode("base").bombs.advance(5)
            game.advance()
            expect(game).to_have_posted("bombs_advanced", times=5)
            expect(game).to_have_posted("bombs_complete")
        finally:
            game.stop()

    def it_says_each_steps_name(tmp_path):
        game = _game(tmp_path, COUNTED)
        try:
            game.mode("base").bombs.advance(2)
            game.advance()
            told = {"step": 2, "left": 3, "step_name": "O"}
            expect(game.last_posted("bombs_advanced")).to_equal(told)
        finally:
            game.stop()

    def it_lets_a_games_own_show_each_change(tmp_path):
        game = _game(tmp_path, COUNTED)
        try:
            mode = game.mode("base")
            mode.seen.clear()
            mode.bombs.advance()
            expect(mode.seen).to_equal([(1, 4)])
        finally:
            game.stop()

    def it_keeps_each_players_count(tmp_path):
        kept = COUNTED.replace(', is_persistent=False)\n        tiers', ')\n        tiers')
        game = _game(tmp_path, kept)
        try:
            game.mode("base").bombs.advance(2)
            expect(game.player.bombs).to_equal(2)
        finally:
            game.stop()


def describe_its_player_variable():
    def it_is_the_count_whatever_sets_it(tmp_path):
        kept = COUNTED.replace('"high", "high"], is_persistent=False)', '"high", "high"])')
        game = _game(tmp_path, kept)
        try:
            game.player.put("tiers", 3)
            game.advance()
            expect(game.mode("base").tiers.step).to_equal(3)
            expect(game.lights("l_4x")).to_have_color("blue")
        finally:
            game.stop()


def describe_a_games_own_ladder():
    def it_lights_each_step_in_the_color_it_gives(tmp_path):
        game = _game(tmp_path, COUNTED)
        try:
            game.mode("base").tiers.advance(3)
            game.advance()
            expect(game.lights("l_2x")).to_have_color("green")
            expect(game.lights("l_4x")).to_have_color("blue")       # the newest
            expect(game.lights("l_5x")).to_be_off()
        finally:
            game.stop()

    def it_wants_a_name_for_each_light(tmp_path):
        with pytest.raises(ConfigError, match="3 steps for 4 lights"):
            _rig(tmp_path, COUNTED.replace('"low", "low", "high"', '"low", "high"'))



def describe_a_persistent_parts_player_variable():
    def it_is_there_before_its_first_step(tmp_path):
        mode = """
    from vukery import Bank, Counter, Ladder, Mode

    class Base(Mode):
        start_on = "ball_started"
        lanes = Bank("lanes", "l_lanes")
        rad_meter = Counter(10)
        bonus_x = Ladder("l_bonus_x")
"""
        game = _game(tmp_path, mode)
        try:
            expect(game.player.lanes).to_equal("...")
            expect(game.player.rad_meter).to_equal(0)
            expect(game.player.bonus_x).to_equal(0)
        finally:
            game.stop()
