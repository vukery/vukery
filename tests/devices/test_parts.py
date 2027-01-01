"""Multiballs, ball saves and ball holds declared on a mode, and its player variables."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.testing import GameRig, expect

MODE = """
    from vukery import AddABall, BallHold, BallSave, Mode, Multiball, MultiballLock, on
    from vukery.shows import flash


    class Frenzy(Mode):
        start_on = "{start_on}"
        stop_on = "frenzy_over"
        player_vars = {{"frenzies": 3}}

        {parts}
"""


def _rig(tmp_path, parts, start_on="frenzy"):
    def devices(config):
        config["switches"]["s_lock"] = {"number": 60}
        config["coils"]["c_lock"] = {"number": 20}
        config["ball_devices"]["bd_lock"] = {
            "ball_switches": "s_lock",
            "eject_coil": "c_lock",
            "eject_timeouts": "1s",
        }

    files = {"modes/frenzy/mode.py": MODE.format(parts=parts, start_on=start_on)}
    return GameRig(basic_machine(tmp_path, edit=devices, files=files))


def _start(game):
    game.start_game()
    game.settle()
    game.post("frenzy")


def describe_a_multiball():
    def it_starts_with_its_mode(tmp_path):
        game = _rig(tmp_path, "multiball = Multiball(balls=2, shoot_again=10)")
        _start(game)
        expect(game).to_have_posted("multiball_frenzy_started")
        expect(game.game.balls_in_play).to_equal(2)
        expect(game.mode("frenzy").multiball.is_shooting_again).to_be_true()
        game.stop()

    def it_can_be_started_from_mode_start(tmp_path):
        parts = """multiball = Multiball(balls=2, shoot_again=0, will_start_with_mode=False)

        def mode_start(self):
            self.multiball.start()          # enabled already: a mode's parts come first"""
        game = _rig(tmp_path, parts)
        _start(game)
        expect(game).to_have_posted("multiball_frenzy_started")
        game.stop()

    def context_started_as_the_ball_starts():
        @pytest.mark.parametrize(("will_add", "balls"), [(True, 3), (False, 2)])
        def it_counts_the_ball_served_in(tmp_path, will_add, balls):
            parts = f"multiball = Multiball(balls=2, will_add={will_add}, shoot_again=10)"
            game = _rig(tmp_path, parts, start_on="ball_starting")
            game.start_game()
            game.settle()
            expect(game.game.balls_in_play).to_equal(balls)
            game.stop()

    def it_stops_giving_balls_back_with_its_mode(tmp_path):
        game = _rig(tmp_path, "multiball = Multiball(balls=2, shoot_again=10)")
        _start(game)
        game.post("frenzy_over")
        expect(game.machine.multiballs["frenzy"].is_shooting_again).to_be_false()
        game.stop()

    def it_stops_its_mode_as_it_ends(tmp_path):
        game = _rig(tmp_path, "multiball = Multiball(balls=2)")
        _start(game)
        game.advance(10)
        game.drain()
        expect(game).to_have_posted("multiball_frenzy_ended")
        expect(game.mode("frenzy").is_running()).to_be_false()
        game.stop()

    def it_can_leave_its_mode_running(tmp_path):
        game = _rig(tmp_path, "multiball = Multiball(balls=2, will_stop_mode=False)")
        _start(game)
        game.advance(10)
        game.drain()
        expect(game).to_have_posted("multiball_frenzy_ended")
        expect(game.mode("frenzy").is_running()).to_be_true()
        game.stop()

    def it_adds_a_ball_on_its_events(tmp_path):
        parts = 'multiball = Multiball(balls=2, add_a_ball=AddABall(on="frenzy_more", balls=2))'
        game = _rig(tmp_path, parts)
        _start(game)
        game.post("frenzy_more")
        expect(game.game.balls_in_play).to_equal(4)
        game.mode("frenzy").multiball.add_a_ball(1)
        expect(game.game.balls_in_play).to_equal(5)
        game.stop()

    def it_can_wait_for_the_mode_to_start_it(tmp_path):
        game = _rig(tmp_path, "multiball = Multiball(balls=2, will_start_with_mode=False)")
        _start(game)
        expect(game.game.balls_in_play).to_equal(1)
        game.mode("frenzy").multiball.start()
        expect(game.game.balls_in_play).to_equal(2)
        game.stop()


def describe_a_mode_holding_an_eject():
    def it_keeps_the_ball_in_the_trough_until_it_lets_go(tmp_path):
        parts = """held = None

        @on.event("balldevice_bd_trough_ball_eject_attempt")
        def hold_the_ball(self, queue):
            queue.wait()
            self.held = queue

        def mode_stop(self):
            if self.held:
                self.held.clear()"""
        game = _rig(tmp_path, parts, start_on="ball_starting")
        game.start_game()
        game.advance(2)
        expect(game.machine.trough().balls).to_equal(3)      # held
        game.post("frenzy_over")
        game.advance(1)
        expect(game.machine.trough().balls).to_equal(2)      # let go: it's served
        game.stop()


def describe_a_ball_save():
    def it_is_on_while_its_mode_runs(tmp_path):
        game = _rig(tmp_path, "save = BallSave(balls=-1)")
        _start(game)
        expect(game.machine.ball_saves["frenzy"].is_enabled).to_be_true()
        game.drain()
        expect(game.game.balls_in_play).to_equal(1)
        game.post("frenzy_over")
        expect(game.machine.ball_saves["frenzy"].is_enabled).to_be_false()
        game.stop()

    def it_plays_its_show_while_its_clock_runs(tmp_path):
        parts = """save = BallSave(
            active_time=5,
            hurry_up_time=2,
            grace_period=1,
            show=flash("l_frenzy", every=0.4),
        )

        def mode_start(self):
            self.light("l_frenzy", "red")      # an extra ball's, say: steady"""
        game = _rig(tmp_path, parts)
        _start(game)

        expect(game).to_be_flashing("l_frenzy", within=1)
        game.advance(3.5)                                  # the hurry-up: twice as fast
        expect(game).to_be_flashing("l_frenzy", within=0.3)
        game.advance(1.5)                                  # the grace period: the mode's again
        expect(game).not_to_be_flashing("l_frenzy", within=0.5)
        expect(game.lights("l_frenzy")).to_have_color("red")
        game.stop()

    def it_takes_its_time_from_the_player(tmp_path):
        game = _rig(tmp_path, "save = BallSave(active_time=lambda mode: 4 * mode.player.frenzies)")
        _start(game)
        game.advance(11)
        expect(game.mode("frenzy").save.is_enabled).to_be_true()        # 12 seconds: 4 × 3
        game.advance(2)
        expect(game.mode("frenzy").save.is_enabled).to_be_false()
        game.stop()

    def it_serves_a_ball_it_kept_back_when_its_mode_stops(tmp_path):
        game = _rig(tmp_path, 'save = BallSave(balls=-1, delayed_eject_events="callout_done")')
        _start(game)
        game.drain()
        game.advance(2)
        expect(game.machine.trough().balls).to_equal(3)      # kept back for the callout
        game.post("frenzy_over")
        game.advance(1)
        expect(game.machine.trough().balls).to_equal(2)      # the mode's over: it's served
        game.stop()

    def it_can_wait_for_the_mode(tmp_path):
        game = _rig(tmp_path, "save = BallSave(active_time=5, will_start_with_mode=False)")
        _start(game)
        expect(game.mode("frenzy").save.is_enabled).to_be_false()
        game.stop()


def _lock_a_ball(game):
    game.switch("s_lock", state="active")
    game.advance(1)


def describe_a_multiball_lock():
    def it_counts_the_players_balls_locked(tmp_path):
        game = _rig(tmp_path, 'lock = MultiballLock("bd_lock", balls=2)')
        _start(game)
        _lock_a_ball(game)
        expect(game.player.frenzy_locked).to_equal(1)
        expect(game.last_posted("multiball_lock_frenzy_locked_ball")).to_equal({"balls_locked": 1})
        expect(game.mode("frenzy").lock.balls_held).to_equal(1)
        game.stop()

    def it_gives_another_ball_to_play_on(tmp_path):
        game = _rig(tmp_path, 'lock = MultiballLock("bd_lock")')
        _start(game)
        before = game.machine.ball_devices["bd_trough"].balls
        _lock_a_ball(game)
        game.advance(3)
        expect(game.machine.ball_devices["bd_trough"].balls).to_equal(before - 1)
        game.stop()

    def it_is_full_at_its_balls(tmp_path):
        game = _rig(tmp_path, 'lock = MultiballLock("bd_lock")')
        _start(game)
        _lock_a_ball(game)
        expect(game).to_have_posted("multiball_lock_frenzy_full")
        expect(game.mode("frenzy").lock.is_lock_full()).to_be_true()
        game.stop()

    def it_keeps_the_count_when_it_lets_the_balls_go(tmp_path):
        game = _rig(tmp_path, 'lock = MultiballLock("bd_lock")')
        _start(game)
        _lock_a_ball(game)
        game.post("frenzy_over")
        game.advance(3)
        expect(game.player.frenzy_locked).to_equal(1)

        game.post("frenzy")                  # full: it holds no more
        expect(game.mode("frenzy").lock.is_enabled).to_be_false()
        game.stop()

    def it_starts_the_count_over_on_its_reset_events(tmp_path):
        game = _rig(tmp_path, 'lock = MultiballLock("bd_lock", reset_on="jailbreak")')
        _start(game)
        _lock_a_ball(game)
        game.post("jailbreak")
        expect(game.player.frenzy_locked).to_equal(0)
        game.stop()

    def it_gives_its_balls_to_a_multiball(tmp_path):
        parts = """lock = MultiballLock("bd_lock", name="lock")
        multiball = Multiball(balls=2, ball_locks="bd_lock", will_start_with_mode=False)"""
        game = _rig(tmp_path, parts)
        _start(game)
        _lock_a_ball(game)
        game.mode("frenzy").multiball.start()
        game.advance(3)
        expect(game.machine.ball_holds["lock"].balls_held).to_equal(0)
        expect(game.machine.coils["c_lock"].pulses).to_equal(1)
        game.stop()


def _every_ball_locks(tmp_path, parts):
    """Two balls, and a lock of two: the second ball locked leaves none to replace it."""
    def devices(config):
        config["ball_devices"]["bd_trough"]["ball_switches"] = "s_trough1, s_trough2"
        config["switches"] |= {"s_lock1": {"number": 61}, "s_lock2": {"number": 62}}
        config["coils"]["c_lock"] = {"number": 20}
        config["ball_devices"]["bd_lock"] = {
            "ball_switches": "s_lock1, s_lock2",
            "eject_coil": "c_lock",
            "eject_timeouts": "1s",
        }

    files = {"modes/frenzy/mode.py": MODE.format(parts=parts, start_on="frenzy")}
    return GameRig(basic_machine(tmp_path, edit=devices, files=files))


def describe_a_multiball_lock_holding_every_ball():
    PARTS = """lock = MultiballLock("bd_lock", balls=2, name="lock")
        multiball = Multiball(
            balls=2,
            ball_locks="bd_lock",
            shoot_again=5,
            will_start_with_mode=False,
        )"""

    @pytest.fixture
    def locked(tmp_path):
        game = _every_ball_locks(tmp_path, PARTS)
        _start(game)
        for switch in ("s_lock1", "s_lock2"):
            game.switch(switch, state="active")
            game.advance(3)
        yield game
        game.stop()

    def it_asks_for_no_ball_the_trough_hasnt_got(locked):
        expect(locked.machine.game.balls_in_play).to_equal(1)     # the last one locked
        expect(locked.machine.ball_holds["lock"].unreplaced).to_equal(1)

    def it_lets_every_ball_go_as_the_multiball_starts(locked):
        locked.mode("frenzy").multiball.start()
        locked.advance(5)
        expect(locked.machine.ball_holds["lock"].balls_held).to_equal(0)
        expect(locked.machine.coils["c_lock"].pulses).to_equal(2)
        expect(locked.machine.game.balls_in_play).to_equal(2)

    def it_sends_no_drained_ball_back_once_shoot_again_is_over(locked):
        locked.mode("frenzy").multiball.start()
        locked.advance(10)
        trough_ejects = locked.machine.coils["c_trough_eject"].pulses

        locked.drain()
        locked.advance(5)

        expect(locked.machine.game.balls_in_play).to_equal(1)
        expect(locked.machine.coils["c_trough_eject"].pulses).to_equal(trough_ejects)


def _end_the_ball(game):
    game.drain()
    game.advance(3)


def describe_a_multiball_locks_balls_between_balls():
    def it_keeps_them_for_one_player(tmp_path):
        game = _rig(tmp_path, 'lock = MultiballLock("bd_lock")')
        _start(game)
        _lock_a_ball(game)
        _end_the_ball(game)
        expect(game.player.ball).to_equal(2)
        expect(game.machine.ball_devices["bd_lock"].balls).to_equal(1)
        expect(game.machine.coils["c_lock"].pulses).to_equal(0)
        game.stop()

    def it_gives_them_to_the_multiball_on_a_later_ball(tmp_path):
        parts = """lock = MultiballLock("bd_lock", name="lock")
        multiball = Multiball(balls=2, ball_locks="bd_lock", will_start_with_mode=False)"""
        game = _rig(tmp_path, parts)
        _start(game)
        _lock_a_ball(game)
        _end_the_ball(game)
        game.post("frenzy")
        game.mode("frenzy").multiball.start()
        game.advance(3)
        expect(game.machine.coils["c_lock"].pulses).to_equal(1)
        expect(game.game.balls_in_play).to_equal(2)
        game.stop()

    def it_lets_them_go_as_the_last_ball_ends(tmp_path):
        game = _rig(tmp_path, 'lock = MultiballLock("bd_lock")')
        _start(game)
        _end_the_ball(game)
        _end_the_ball(game)
        game.post("frenzy")
        _lock_a_ball(game)
        _end_the_ball(game)
        expect(game.machine.coils["c_lock"].pulses).to_equal(1)
        game.stop()

    def it_lets_them_go_each_ball_with_more_players(tmp_path):
        game = _rig(tmp_path, 'lock = MultiballLock("bd_lock")')
        game.start_game(players=2)
        game.settle()
        game.post("frenzy")
        _lock_a_ball(game)
        _end_the_ball(game)
        expect(game.machine.coils["c_lock"].pulses).to_equal(1)

        _end_the_ball(game)              # the ball it let go
        expect(game.game.player.number).to_equal(2)
        game.stop()

    def it_lets_them_go_each_ball_when_told_to(tmp_path):
        game = _rig(tmp_path, 'lock = MultiballLock("bd_lock", will_keep_balls=False)')
        _start(game)
        _lock_a_ball(game)
        _end_the_ball(game)
        expect(game.machine.coils["c_lock"].pulses).to_equal(1)
        game.stop()


SHARED = 'lock = MultiballLock("bd_lock", balls=2, locked_ball_counting_strategy="physical_only")'


def describe_a_lock_every_player_shares():               # MPF's physical_only
    def it_keeps_its_balls_for_the_next_player(tmp_path):
        game = _rig(tmp_path, SHARED)
        game.start_game(players=2)
        game.settle()
        game.post("frenzy")
        _lock_a_ball(game)
        _end_the_ball(game)
        game.post("frenzy")                                   # player 2's
        expect(game.game.player.number).to_equal(2)
        expect(game.machine.coils["c_lock"].pulses).to_equal(0)
        expect(game.mode("frenzy").lock.locked).to_equal(1)    # player 1's ball, there for them
        game.stop()

    def it_counts_what_it_holds_whoever_locked_it(tmp_path):
        game = _rig(tmp_path, SHARED)
        game.start_game(players=2)
        game.settle()
        game.post("frenzy")
        _lock_a_ball(game)
        expect(game.last_posted("multiball_lock_frenzy_locked_ball")).to_equal({"balls_locked": 1})
        expect(game.player.get("frenzy_locked")).to_be_none()     # no player's count
        game.stop()

    def it_lets_them_go_as_the_game_ends(tmp_path):
        game = _rig(tmp_path, SHARED.replace("balls=2", "balls=1"))
        _start(game)
        _lock_a_ball(game)
        game.play_out()
        expect(game.machine.coils["c_lock"].pulses).to_equal(1)
        game.stop()

    def it_explains_a_strategy_it_hasnt(tmp_path):
        from vukery import MultiballLock

        with pytest.raises(ValueError, match="virtual_only or physical_only"):
            MultiballLock("bd_lock", locked_ball_counting_strategy="min_virtual_physical")


def describe_a_ball_hold():
    def it_lets_its_balls_go_with_its_mode(tmp_path):
        game = _rig(tmp_path, 'hold = BallHold("bd_lock")')
        _start(game)
        game.switch("s_lock", state="active")
        game.advance(1)
        expect(game.mode("frenzy").hold.balls_held).to_equal(1)
        game.post("frenzy_over")
        expect(game.machine.ball_holds["frenzy"].balls_held).to_equal(0)
        expect(game.machine.coils["c_lock"].pulses).to_equal(1)
        game.stop()

    # a saucer that keeps the ball a moment: COMBAT's gun and missile, Grand Prix's Backfire Hole
    def it_lets_each_ball_go_a_while_after_holding_it(tmp_path):
        game = _rig(tmp_path, 'hold = BallHold("bd_lock", release_after=2)')
        _start(game)
        game.switch("s_lock", state="active")
        game.advance(1)
        expect(game.mode("frenzy").hold.balls_held).to_equal(1)
        expect(game.machine.coils["c_lock"].pulses).to_equal(0)

        game.advance(2)
        expect(game.machine.coils["c_lock"].pulses).to_equal(1)
        expect(game.mode("frenzy").hold.balls_held).to_equal(0)
        game.stop()

    def it_needs_some_time_to_let_go_after():
        from vukery import BallHold

        with pytest.raises(ValueError, match="release_after is seconds above 0"):
            BallHold("bd_lock", release_after=0)

    def it_can_wait_for_the_mode(tmp_path):
        game = _rig(tmp_path, 'hold = BallHold("bd_lock", will_start_with_mode=False)')
        _start(game)
        expect(game.mode("frenzy").hold.is_enabled).to_be_false()
        game.stop()


def describe_naming_them():
    def it_takes_a_name_for_a_second_one(tmp_path):
        game = _rig(
            tmp_path,
            'first = BallSave()\n        second = BallSave(name="late")',
        )
        expect(sorted(game.machine.ball_saves)).to_equal(["frenzy", "late"])
        game.stop()

    def it_refuses_two_by_the_same_name(tmp_path):
        with pytest.raises(ConfigError, match="two ball saves named 'frenzy'"):
            _rig(tmp_path, "first = BallSave()\n        second = BallSave()")


def describe_a_modes_player_variables():
    def it_starts_each_player_with_them(tmp_path):
        game = _rig(tmp_path, "pass")
        game.start_game(players=2)
        expect([player.frenzies for player in game.game.players]).to_equal([3, 3])
        game.stop()
