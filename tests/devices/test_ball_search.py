"""Ball search (MPF's): the scenarios follow MPF's test_BallSearch.py, with COMBAT's settings."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.devices.ball_search import PlayfieldConfig
from vukery.testing import GameRig, expect

PLAYFIELD = {
    "is_ball_search_enabled": True,
    "ball_search_timeout": "15s",
    "ball_search_interval": "250ms",
    "ball_search_wait_after_iteration": "10s",
}


def _machine(tmp_path, playfield=None, edit=None, will_simulate_balls=True):
    def change(config):
        config["switches"]["s_target"]["tags"] = "playfield_active"
        config["playfields"] = {"playfield": PLAYFIELD | (playfield or {})}
        if edit:
            edit(config)

    return GameRig(basic_machine(tmp_path, edit=change), will_simulate_balls=will_simulate_balls)


@pytest.fixture
def game(tmp_path):
    rig = _machine(tmp_path)
    rig.start_game()
    rig.switch("s_target")      # the ball's in play: the quiet timer counts from here
    yield rig
    rig.stop()


def _pulses(game, *coils):
    return [game.machine.coils[c].pulses for c in coils]


def _search(game):
    return game.machine.ball_search


def describe_ball_search():
    def it_waits_for_the_playfield_to_go_quiet(game):  # MPF: test_game_with_switches
        game.advance(14)
        game.switch("s_target")                                  # the ball's moving: start over
        game.advance(14)
        expect(_search(game).is_searching).to_be_false()
        game.advance(1.1)
        expect(_search(game).is_searching).to_be_true()
        expect(game).to_have_posted("ball_search_started", times=1)

    def it_fires_each_device_in_order_with_a_pause_between(game):
        game.advance(15.1)
        expect(_pulses(game, "c_left_sling", "c_right_sling")).to_equal([1, 0])
        game.advance(0.25)
        expect(_pulses(game, "c_left_sling", "c_right_sling")).to_equal([1, 1])
        # only the ball's serve: phase 1 skips a full trough
        expect(_pulses(game, "c_trough_eject")).to_equal([1])

    def it_stops_when_the_ball_moves(game):
        game.advance(15.1)
        game.switch("s_target")
        expect(_search(game).is_searching).to_be_false()
        expect(game).to_have_posted("ball_search_stopped", times=1)

    def it_ignores_the_hit_from_its_own_slingshot_pulse(game):
        game.advance(15.1)                                        # left sling pulsed just now
        game.switch("s_left_sling")
        expect(_search(game).is_searching).to_be_true()
        # (round two pulsed it again at 15.5 s)
        game.advance(1)
        game.switch("s_left_sling")                               # later: the ball
        expect(_search(game).is_searching).to_be_false()

    # MPF: test_ball_search_iterations...
    def it_goes_through_three_phases_then_gives_up_with_a_new_ball(game):
        game.advance(125)                                         # ten rounds, ten seconds apart
        for phase in (1, 2, 3):
            expect(game).to_have_posted(f"ball_search_phase_{phase}")
        expect(game).to_have_posted("ball_search_failed", times=1)
        expect(_search(game).lost_balls).to_equal(1)
        expect(game.machine.trough().balls).to_equal(1)          # a replacement was served
        expect(game.player.ball).to_equal(1)                      # the same ball goes on

    def it_counts_a_lost_ball_that_turns_up_as_found_not_drained(game):
        game.advance(125)                                         # given up: a replacement's out
        expect(_search(game).lost_balls).to_equal(1)
        # the lost ball drops into the trough
        game.drain()
        expect(_search(game).lost_balls).to_equal(0)
        expect(game.player.ball).to_equal(1)

    def it_holds_a_game_start_while_searching(tmp_path):
        def four_balls(config):
            config["machine"] = {"balls_installed": 4}

        rig = _machine(tmp_path, edit=four_balls)
        try:
            # the trough's three are all it knows of
            rig.machine.ball_search.lost_balls = 1
            rig.machine.ball_search.is_searching = True             # as if searching between games
            rig.switch("s_start")
            expect(rig.game).to_be_none()
            expect(rig).to_have_posted("ball_search_prevents_game_start", times=1)
        finally:
            rig.stop()

    def it_gives_up_now_on_cancel_ball_search(game):  # MPF: test_ball_search_cancel_running
        game.advance(15.1)
        game.post("cancel_ball_search")
        expect(game).to_have_posted("ball_search_failed", times=1)

    # MPF: test_prevent_ball_search_with_flipper_cradle
    def it_is_blocked_while_a_flipper_cradles_the_ball(game):
        game.post("flipper_cradle")
        game.advance(30)
        expect(_search(game).is_searching).to_be_false()
        game.post("flipper_cradle_release")
        game.advance(15.1)
        expect(_search(game).is_searching).to_be_true()

    def it_takes_a_games_own_device(game):  # COMBAT's kickers: plain coils, not ball devices
        fired = []
        game.machine.ball_search.register(
            1,
            lambda phase, iteration: fired.append(phase) or True,
            "kicker",
        )
        game.advance(15.1)
        expect(fired).to_equal([1])

    def it_stays_off_unless_enabled(tmp_path):  # MPF: test_ball_search_does_not_start_when_disabled
        rig = _machine(tmp_path, {"is_ball_search_enabled": False})
        try:
            rig.start_game()
            rig.advance(60)
            expect(rig).not_to_have_posted("ball_search_started")
        finally:
            rig.stop()


def describe_giving_up():
    @pytest.mark.parametrize(("action", "ends_game"), [("end_game", True), ("end_ball", False)])
    # MPF: test_give_up_with_end_ball / game_end
    def it_does_the_failed_action(tmp_path, action, ends_game):
        rig = _machine(tmp_path, {"ball_search_failed_action": action})
        try:
            rig.start_game()
            rig.advance(125)
            if ends_game:
                expect(rig.game).to_be_none()
            else:
                expect(rig.player.ball).to_equal(2)
        finally:
            rig.stop()

    # MPF: test_give_up_with_no_more_balls
    def it_ends_the_game_when_no_ball_is_left_to_serve(tmp_path):
        rig = _machine(tmp_path)
        try:
            rig.start_game()
            for name in ("s_trough1", "s_trough2", "s_trough3"):
                rig.machine.set_switch(name, 0)                    # every other ball is lost too
            rig.advance(125)
            expect(rig.game).to_be_none()
        finally:
            rig.stop()


def describe_a_plunger_lane():  # MPF: test_mechanical_eject
    def it_doesnt_search_while_the_ball_waits_to_be_plunged(tmp_path):
        def lane(config):
            config["switches"]["s_shooter_lane"] = {"number": "20"}
            config["ball_devices"]["bd_trough"]["eject_targets"] = "bd_shooter_lane"
            config["ball_devices"]["bd_shooter_lane"] = {
                "ball_switches": "s_shooter_lane",
                "is_mechanical_eject": True,
            }

        rig = _machine(tmp_path, edit=lane)
        try:
            rig.start_game()
            rig.advance(60)
            expect(rig).not_to_have_posted("ball_search_started")
            rig.switch("s_shooter_lane", state="inactive")        # plunged
            # on the playfield: no switch, so the eject
            rig.advance(10)
            # is confirmed by its timeout (MPF)
            expect(rig.machine.playfield.balls).to_equal(1)
            rig.advance(15.1)
            expect(rig).to_have_posted("ball_search_started", times=1)
        finally:
            rig.stop()


    # seen on COMBAT: shot in under the lane's 500ms count, then through a kicker
    def it_counts_a_ball_shot_before_the_lane_counted_it_once(tmp_path):
        def lane_and_kicker(config):
            config["switches"] |= {"s_shooter_lane": {"number": "20"}, "s_kicker": {"number": "30"}}
            config["coils"]["c_kicker"] = {"number": "30"}
            config["ball_devices"]["bd_trough"]["eject_targets"] = "bd_shooter_lane"
            config["ball_devices"] |= {
                "bd_shooter_lane": {"ball_switches": "s_shooter_lane", "is_mechanical_eject": True},
                "bd_kicker": {
                    "entrance_switch": "s_kicker",
                    "ball_capacity": 1,
                    "eject_coil": "c_kicker",
                    "eject_timeouts": "1s",
                },
            }

        rig = _machine(tmp_path, edit=lane_and_kicker, will_simulate_balls=False)
        playfield = rig.machine.playfield
        try:
            rig.start_game()
            rig.switch("s_trough1", state="inactive")             # the trough serves it
            rig.advance(0.6)
            rig.switch("s_shooter_lane", state="active")
            rig.advance(0.4)
            rig.switch("s_shooter_lane", state="inactive")        # and it's shot at once
            rig.switch("s_target")                                # it's in play, uncounted
            rig.switch("s_kicker", state="active")                # the kicker has it
            rig.switch("s_kicker", state="inactive")
            rig.advance(1.1)                                      # and kicks it out
            rig.advance(30)                                       # the trough's eject: "missing"
            expect(rig).to_have_posted("balldevice_bd_trough_ball_missing")
            expect(playfield.balls).to_equal(1)

            rig.switch("s_trough1", state="active")               # it drains
            rig.advance(1)
            expect(playfield.balls).to_equal(0)
            expect(_search(rig).is_enabled).to_be_false()
        finally:
            rig.stop()


# seen on COMBAT: a coil fired by hand
def describe_a_ball_counted_on_the_playfield_that_isnt_there():
    def _phantom(tmp_path):
        def save(config):
            config["ball_saves"] = {
                "default": {"active_time": "10s", "enable_events": "ball_started"}
            }

        rig = _machine(tmp_path, edit=save)
        # the books say a ball's out; every ball is in the trough
        rig.machine.playfield.add_missing(1)
        return rig

    def it_lets_a_game_start_and_stops_looking_for_it(tmp_path):
        rig = _phantom(tmp_path)
        try:
            rig.advance(16)
            expect(_search(rig).is_searching).to_be_true()
            rig.switch("s_start")
            expect(rig.game).not_to_be_none()
            expect(_search(rig).is_searching).to_be_false()
        finally:
            rig.stop()

    def it_doesnt_take_the_games_drain_for_it_turning_up(tmp_path):
        rig = _phantom(tmp_path)
        try:
            # the search gives up on it: "lost"
            rig.advance(120)
            expect(_search(rig).lost_balls).to_equal(1)
            rig.start_game()
            rig.switch("s_target")
            rig.drain()                                           # inside the ball save
            expect(rig).to_have_posted("ball_save_default_saving_ball")
            expect(rig.player.ball).to_equal(1)
        finally:
            rig.stop()


    def it_stops_looking_for_it_when_the_game_ends_with_every_ball_home(tmp_path):
        rig = _machine(tmp_path)
        try:
            rig.start_game()
            rig.switch("s_target")
            # the books say one more ball's out than is
            rig.machine.playfield.add_missing(1)
            for _ in range(3):
                rig.drain()
                rig.advance(1)
                rig.switch("s_target")
            expect(rig.game).to_be_none()
            expect(rig.machine.playfield.balls).to_equal(0)
            expect(_search(rig).is_enabled).to_be_false()
        finally:
            rig.stop()


def describe_playfield_config():
    @pytest.mark.parametrize(
        ("section", "message"),
        [
            ({"upper": {}}, "only one playfield"),
            ({"playfield": {"ball_search_failed_action": "panic"}}, "new_ball, end_ball, end_game"),
            ({"playfield": {"ball_search_timeout": "soon"}}, "isn't a time"),
            ({"playfield": {"ball_search_bogus": 1}}, "not supported"),
        ],
    )
    def it_explains_a_mistake(section, message):
        with pytest.raises(ConfigError, match=message):
            PlayfieldConfig.from_yaml(section)

    def it_reads_mpfs_defaults_and_units():
        config = PlayfieldConfig.from_yaml(
            {"playfield": {"ball_search_interval": 250, "tags": "default"}}
        )
        expect(
            (
                config.is_ball_search_enabled,
                config.ball_search_interval,
                config.ball_search_timeout,
                config.phase_searches,
            )
        ).to_equal((False, 0.25, 15.0, (3, 3, 4)))
