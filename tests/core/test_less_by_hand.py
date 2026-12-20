"""What a mode doesn't have to write by hand: handlers that name only what they want, lights and
scenes that go away by themselves, repeats, and asking what's running."""

import textwrap

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.core.events import EventHandlerError
from vukery.testing import GameRig, expect


@pytest.fixture
def play(tmp_path):
    """A game whose base mode is this code, on ball 1."""
    rigs = []

    def start(body, example="basic"):
        mode = f"""
from vukery import Mode, on

class Base(Mode):
    start_on = "ball_started"
{textwrap.indent(textwrap.dedent(body), "    ")}
"""
        files = {"modes/base/mode.py": mode}
        rig = GameRig(basic_machine(tmp_path, example=example, files=files))
        rigs.append(rig)
        rig.start_game()
        return rig

    yield start
    for rig in rigs:
        rig.stop()


def describe_handlers():
    def it_gives_them_only_the_arguments_they_name(play):
        game = play("""
            @on.event("bonus")
            def nothing(self):
                self.post("ran")

            @on.event("bonus")
            def one(self, value):
                self.post("got", value=value)

            @on.event("bonus")
            def all_of_them(self, **args):
                self.post("got_all", **args)
        """)

        game.post("bonus", value=5, hits=2)

        expect(game).to_have_posted("ran", times=1)
        expect(game.last_posted("got")).to_equal({"value": 5})
        expect(game.last_posted("got_all")).to_equal({"value": 5, "hits": 2})

    def it_still_says_when_an_event_hasnt_what_they_name(play):
        game = play("""
            @on.event("bonus")
            def one(self, valeu):
                pass
        """)

        with pytest.raises(EventHandlerError, match="valeu"):
            game.post("bonus", value=5)

    def it_takes_several_events_and_says_which(play):
        game = play("""
            @on.event("fuel_low", "tires_low")
            def low(self, event, level=0):
                self.post("warned", about=event, level=level)
        """)

        game.post("fuel_low", level=1)
        expect(game.last_posted("warned")).to_equal({"about": "fuel_low", "level": 1})
        game.post("tires_low")
        expect(game.last_posted("warned")).to_equal({"about": "tires_low", "level": 0})

    def it_takes_several_switches_and_says_which(play):
        game = play("""
            @on.switch("s_target", "s_left_sling")
            def hit(self, switch, index):
                self.post("was_hit", switch=switch, index=index)
        """)

        game.switch("s_left_sling")
        expect(game.last_posted("was_hit")).to_equal({"switch": "s_left_sling", "index": 1})
        game.switch("s_target")
        expect(game.last_posted("was_hit")).to_equal({"switch": "s_target", "index": 0})

    def it_takes_groups_among_the_switches(play):
        game = play(
            """
            @on.switch("s_lane_a", "lanes")
            def hit(self, switch):
                self.post("was_hit", switch=switch)
            """,
            example="lanes",
        )

        game.switch("s_lane_b")
        expect(game.last_posted("was_hit")).to_equal({"switch": "s_lane_b"})
        expect(game).to_have_posted("was_hit", times=1)

    def it_says_which_switch_was_held(play):
        game = play("""
            @on.switch("s_target", "s_left_sling", hold=1)
            def held(self, switch):
                self.post("was_held", switch=switch)
        """)

        game.switch("s_left_sling", hold=2)
        expect(game.last_posted("was_held")).to_equal({"switch": "s_left_sling"})

    def it_refuses_no_names_at_all():
        from vukery import on

        with pytest.raises(ValueError, match="needs an event's name"):
            on.event()
        with pytest.raises(ValueError, match="needs a switch's name"):
            on.switch()
        with pytest.raises(ValueError, match="state must be 'active' or 'inactive'"):
            on.switch("s_target", state="down")

    def it_starts_and_stops_a_mode_with_only_what_it_names(play):
        game = play("""
            start_on = ("ball_started", "again")
            stop_on = "enough"

            def mode_start(self, ball):
                self.post("base_on", ball=ball)

            def mode_stop(self):
                self.post("base_off")
        """)

        expect(game.last_posted("base_on")).to_equal({"ball": 1})
        game.post("enough", why="enough")
        expect(game).to_have_posted("base_off", times=1)


def describe_renamed_settings():
    def it_names_the_new_one_for_a_setting_renamed_in_0_1(play):
        with pytest.raises(ConfigError, match="game_mode is is_game"):
            play("game_mode = False")


def describe_every():
    def it_repeats_until_its_cancelled(play):
        game = play("""
            def mode_start(self):
                self.every("tick", 2, lambda: self.post("tick"))

            @on.event("hush")
            def hush(self):
                self.cancel_delay("tick")
        """)

        game.advance(0.5)                      # 1.5 s in: start_game takes a second
        expect(game).not_to_have_posted("tick")
        game.advance(5)
        expect(game).to_have_posted("tick", times=3)
        game.post("hush")
        game.advance(10)
        expect(game).to_have_posted("tick", times=3)

    def it_can_be_cancelled_from_its_own_callback(play):
        game = play("""
            def mode_start(self):
                self.left = 3
                self.every("countdown", 1, self.count)

            def count(self):
                self.left -= 1
                self.post("count")
                if self.left == 0:
                    self.cancel_delay("countdown")
        """)

        game.advance(10)
        expect(game).to_have_posted("count", times=3)

    def it_stops_with_the_mode(play):
        game = play("""
            def mode_start(self):
                self.every("tick", 1, lambda: self.post("tick"))
        """)

        game.mode("base").stop()
        game.advance()
        ticks = game.times_posted("tick")
        game.advance(5)
        expect(game).to_have_posted("tick", times=ticks)

    def it_needs_some_time_in_between(play):
        game = play("")

        with pytest.raises(ValueError, match="needs some time"):
            game.mode("base").every("tick", 0, lambda: None)


def describe_is_running():
    def it_says_whether_a_mode_is(play):
        game = play("")
        base = game.mode("base")

        expect(base.is_running()).to_be_true()
        expect(base.is_running("frenzy")).to_be_false()
        game.mode("frenzy").start()
        game.advance()
        expect(base.is_running("frenzy")).to_be_true()

    def it_says_whether_any_of_several_is(play):
        game = play("")

        expect(game.mode("frenzy").is_running("frenzy", "base")).to_be_true()
        expect(game.mode("frenzy").is_running("frenzy", "attract")).to_be_false()

    # it's still active as its mode_<name>_stopped is posted
    def it_isnt_once_the_mode_is_stopping(play):
        game = play("""
            @on.event("mode_frenzy_stopped")
            def over(self):
                self.post("seen", running=self.is_running("frenzy"))
        """)

        game.mode("frenzy").start()
        game.advance()
        game.mode("frenzy").stop()
        game.advance()
        expect(game.last_posted("seen")).to_equal({"running": False})

    def it_refuses_a_mode_there_isnt(play):
        game = play("")

        with pytest.raises(ConfigError, match="no mode named frenzzy"):
            game.mode("base").is_running("frenzzy")


def describe_light():
    def it_refuses_a_first_below_zero(play):
        game = play("", example="lanes")
        with pytest.raises(ValueError, match="first must be 0 or more"):
            game.mode("base").light("l_lane_a", "red", first=-1)

    def it_lights_at_the_modes_priority_until_it_stops(play):
        game = play("", example="lanes")
        base, light = game.mode("base"), game.lights("l_lane_a")
        light.color("blue", priority=base.priority - 1, key="under")
        light.color("white", priority=base.priority + 5, key="over")

        base.light("l_lane_a", "red")
        expect(light).to_have_color("white")
        light.remove("over")
        expect(light).to_have_color("red")

        base.stop()
        game.advance()
        expect(light).to_have_color("blue")

    # two modes that light the same one: what the spinner in COMBAT needed
    def it_leaves_another_modes_light_alone(play):
        game = play("", example="lanes")
        light = game.lights("l_lane_a")
        game.mode("attract").light("l_lane_a", "green")
        game.mode("base").light("l_lane_a", "red")

        game.mode("base").stop()
        game.advance()
        expect(light).to_have_color("green")

    def it_lights_a_group_or_several(play):
        game = play("", example="lanes")
        base = game.mode("base")

        base.light("l_lanes")                      # the lights' own color
        base.light(["l_lane_a", "l_lane_b"], "red")

        expect(game.lights("l_lane_a")).to_have_color("red")
        expect(game.lights("l_lane_b")).to_have_color("red")
        expect(game.lights("l_lane_c")).to_be_on()

    def it_lights_groups_among_several(play):
        game = play("", example="lanes")

        game.mode("base").light(["l_lanes", "l_2x"], "blue")

        for name in ("l_lane_a", "l_lane_b", "l_lane_c", "l_2x"):
            expect(game.lights(name)).to_have_color("blue")

    def it_keeps_one_dark_or_gives_it_back(play):
        game = play("", example="lanes")
        base, light = game.mode("base"), game.lights("l_lane_a")
        light.color("blue", key="under")

        base.light("l_lane_a", "off")
        expect(light).to_be_off()
        base.light("l_lane_a", None)
        expect(light).to_have_color("blue")

    def it_flashes_one_until_its_lit_again(play):
        game = play("", example="lanes")
        base = game.mode("base")

        base.light("l_lane_a", "red", flash=0.25)
        expect(game).to_be_flashing("l_lane_a")
        base.light("l_lane_a", "red")
        expect(game).not_to_be_flashing("l_lane_a")
        expect(game.lights("l_lane_a")).to_have_color("red")

    # Grand Prix relights its pit inserts on every change: their flashing mustn't start over
    def it_keeps_the_beat_when_lit_again_the_same_way(play):
        game = play("", example="lanes")
        base = game.mode("base")

        base.light("l_lane_a", "red", flash=0.25)
        game.advance(0.3)                                 # in its off quarter-second
        expect(game.lights("l_lane_a")).to_be_off()

        base.light("l_lane_a", "red", flash=0.25)
        expect(game.lights("l_lane_a")).to_be_off()       # not on again from the start
        game.advance(0.25)
        expect(game.lights("l_lane_a")).to_have_color("red")

    def it_flashes_at_another_rate_in_place_of_the_first(play):
        game = play("", example="lanes")
        base = game.mode("base")

        base.light("l_lane_a", "red", flash=0.25)
        base.light("l_lane_a", "red", flash=0.1)
        base.light("l_lane_a", None)
        expect(game).not_to_be_flashing("l_lane_a")
        expect(game.lights("l_lane_a")).to_be_off()

    def it_stops_flashing_with_the_mode(play):
        game = play("", example="lanes")

        game.mode("base").light("l_lane_a", flash=0.25)
        game.mode("base").stop()
        game.advance()
        expect(game).not_to_be_flashing("l_lane_a")

    def it_lights_the_first_of_a_group(play):
        game = play("", example="lanes")
        base = game.mode("base")

        base.light("l_lanes", "red", first=2)
        lit = [game.lights(name) for name in ("l_lane_a", "l_lane_b", "l_lane_c")]
        expect(lit[0]).to_have_color("red")
        expect(lit[1]).to_have_color("red")
        expect(lit[2]).to_be_off()

        base.light("l_lanes", "red", first=1, rest="off")
        expect(lit[1]).to_be_off()

    def it_gives_back_what_isnt_among_exactly_these(play):
        game = play("", example="lanes")
        base = game.mode("base")

        base.light(["l_lane_a", "l_lane_b"], "red")
        base.light("l_lane_c", flash=0.25)
        base.light("l_lane_b", "red", is_exact=True)

        expect(game.lights("l_lane_a")).to_be_off()
        expect(game).not_to_be_flashing("l_lane_c")
        expect(game.lights("l_lane_b")).to_have_color("red")

    # COMBAT's cluster bombs: a game's own names don't get in the way of vukery's
    def it_works_beside_a_modes_own_light_helpers(play):
        game = play(
            """
            def _light(self):
                self.light("l_lane_a", "red", flash=0.25)

            @on.event("go")
            def go(self):
                self._light()
            """,
            example="lanes",
        )

        game.post("go")
        expect(game).to_be_flashing("l_lane_a")

    def it_needs_some_time_to_flash(play):
        game = play("", example="lanes")

        with pytest.raises(ValueError, match="more than 0 seconds"):
            game.mode("base").light("l_lane_a", flash=0)

    def it_gives_back_what_was_lit_as_the_mode_stopped(play):
        game = play(
            """
            def mode_stop(self):
                self.light("l_lane_a", "red")
            """,
            example="lanes",
        )

        game.mode("base").stop()
        game.advance()
        expect(game.lights("l_lane_a")).to_be_off()

    def it_refuses_a_light_there_isnt(play):
        game = play("")

        with pytest.raises(ConfigError, match="Base.light: no light or light group named l_nope"):
            game.mode("base").light("l_nope")


SCENES = """
    from vukery import Mode
    from vukery.media.scenes import Scene, Text, scene

    @scene
    def usual():
        return Scene(Text("USUAL"))

    @scene
    def jackpot():
        return Scene(Text("JACKPOT"))

    class Base(Mode):
        start_on = "ball_started"
        scenes = (usual, jackpot)

        def mode_start(self):
            self.show_scene(usual)
"""


def describe_a_scene_for_some_seconds():
    @pytest.fixture
    def game(tmp_path):
        files = {"modes/base/mode.py": SCENES}
        rig = GameRig(basic_machine(tmp_path, example="display", files=files))
        rig.start_game()
        yield rig
        rig.stop()

    def it_goes_away_after_them(game):
        game.mode("base").show_scene("jackpot", priority=5, seconds=2)
        game.advance(1.9)
        expect(game.screen()).to_equal(["JACKPOT"])
        game.advance(0.2)
        expect(game.screen()).to_equal(["USUAL"])

    def it_starts_them_over_when_its_shown_again(game):
        game.mode("base").show_scene("jackpot", priority=5, seconds=2)
        game.advance(1)
        game.mode("base").show_scene("jackpot", priority=5, seconds=2)
        game.advance(1.5)
        expect(game.screen()).to_equal(["JACKPOT"])

    def it_stays_when_its_shown_again_without_them(game):
        game.mode("base").show_scene("jackpot", priority=5, seconds=2)
        game.mode("base").show_scene("jackpot", priority=5)
        game.advance(5)
        expect(game.screen()).to_equal(["JACKPOT"])

    def it_forgets_them_once_its_removed(game):
        base = game.mode("base")
        base.show_scene("jackpot", priority=5, seconds=2)
        base.remove_scene("jackpot")
        base.show_scene("jackpot", priority=5)
        game.advance(5)
        expect(game.screen()).to_equal(["JACKPOT"])


def describe_modes_outside_games():
    def it_keeps_them_through_the_end_of_a_ball(play):
        game = play("""
            start_on = "reset_complete"
            is_game = False
        """)

        game.drain()
        expect(game.mode("base")).to_be_running()

    def it_still_ends_one_that_asks_to_with_the_ball(play):
        game = play("""
            is_game = False
            will_stop_on_ball_end = True
            start_on = "once"
        """)

        game.post("once")
        expect(game.mode("base")).to_be_running()
        game.drain()
        expect(game.mode("base")).to_be_stopped()


def describe_shared_code():
    def it_isnt_a_mode(tmp_path):
        files = {
            "modes/shared/theme.py": 'GOLD = "e9b23c"\n',
            "modes/base/mode.py": """
                from vukery import Mode

                from ..shared.theme import GOLD

                class Base(Mode):
                    start_on = "ball_started"

                    def mode_start(self):
                        self.post("look", color=GOLD)
            """,
        }
        game = GameRig(basic_machine(tmp_path, files=files))

        game.start_game()
        expect(game.last_posted("look")).to_equal({"color": "e9b23c"})
        expect("shared" in game.machine.modes.modes).to_be_false()
        game.stop()


def describe_player_variables():
    def it_starts_them_as_the_mode_says(play):
        game = play('player_vars = {"ramps": 0}')

        game.player.ramps += 1

        expect(game.player.ramps).to_equal(1)
        expect(game.last_posted("player_ramps")["value"]).to_equal(1)

    def it_refuses_to_set_one_nobody_declared(play):
        game = play('player_vars = {"ramps": 0}')

        with pytest.raises(AttributeError, match="did you mean 'ramps'"):
            game.player.rmaps = 1

        expect("rmaps" in game.player.vars).to_be_false()

    def it_refuses_to_read_one_nobody_declared(play):
        game = play("pass")

        with pytest.raises(AttributeError, match="did you mean 'score'"):
            _ = game.player.scroe

    def it_says_how_to_declare_a_new_one(play):
        game = play("pass")

        with pytest.raises(AttributeError, match="player_vars = {'zebras': 0}"):
            game.player.zebras = 1

    def it_takes_a_base_classs_too(tmp_path):
        mode = """
from vukery import Mode

class Ramps:
    player_vars = {"ramps": 3, "loops": 1}

class Base(Ramps, Mode):
    start_on = "ball_started"
    player_vars = {"loops": 2}
"""
        rig = GameRig(basic_machine(tmp_path, files={"modes/base/mode.py": mode}))
        rig.start_game()

        expect((rig.player.ramps, rig.player.loops)).to_equal((3, 2))
        rig.stop()

    def it_starts_an_awards_variable_by_itself(play):
        game = play("""
            from vukery import Award
            scoring = {"s_target": Award(hits=2)}
        """)

        game.switch("s_target", times=2)

        expect(game.player.hits).to_equal(4)


def describe_lighting_several():
    def it_takes_a_set_of_names(play):
        game = play("""
            def mode_start(self):
                self.light({"l_frenzy"}, "red")
        """)

        expect(game.lights("l_frenzy")).to_have_color("red")


def describe_pulse():
    def it_pulses_a_coil_by_name(play):
        game = play("""
            @on.event("knock")
            def knock(self):
                self.pulse("c_left_sling")
        """)

        game.post("knock")
        game.advance()
        expect(game.coils("c_left_sling")).to_have_pulsed(times=1)


def describe_stopping_later():
    def it_stops_after_its_stop_after(play):
        game = play("""
            stop_after = 15
        """)

        game.advance(13)                       # 14 s in: start_game takes a second
        expect(game.mode("base")).to_be_running()
        game.advance(1.5)
        expect(game.mode("base")).to_be_stopped()

    def it_starts_the_clock_over_on_another_stop_after(play):
        game = play("""
            @on.event("hit")
            def hit(self):
                self.stop(after=5)
        """)

        game.post("hit")
        game.advance(4)
        game.post("hit")
        game.advance(4)
        expect(game.mode("base")).to_be_running()
        game.advance(1.5)
        expect(game.mode("base")).to_be_stopped()

    def it_forgets_it_when_the_mode_stops_sooner(play):
        game = play("""
            stop_after = 5
        """)
        base = game.mode("base")

        base.stop()
        game.advance()
        base.start()
        game.advance(4)
        expect(base).to_be_running()
