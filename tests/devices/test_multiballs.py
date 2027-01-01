"""Multiballs, as MPF's: more balls in play, shoot again, and the end (MPF's test_MultiBall.py)."""

import pytest

from tests.devices.test_ball_devices import _devices, _rig
from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.testing import GameRig, expect


def _multiballs(**settings):
    def edit(config):
        config["ball_holds"] = {"lock_hold": {"hold_devices": "bd_lock"}}
        config["multiballs"] = {"mb": {"balls": 2, "start_events": "start_mb"} | settings}
    return edit


@pytest.fixture
def game(tmp_path):
    rig = _rig(tmp_path, _devices, _multiballs(shoot_again="10s"))
    rig.start_game()
    rig.switch("s_target")            # ball 1 is on the playfield
    yield rig
    rig.stop()


def _start(game):
    game.post("start_mb")
    game.advance(0.3)
    game.switch("s_target")           # the new ball gets to the playfield


def describe_starting():
    def it_puts_its_balls_in_play(game):
        _start(game)
        expect(game.game.balls_in_play).to_equal(2)
        expect(game.machine.trough().balls).to_equal(1)
        expect(game).to_have_posted("multiball_mb_started")

    def it_adds_its_balls_with_will_add(tmp_path):
        rig = _rig(tmp_path, _devices, _multiballs(balls=2, will_add=True))
        try:
            rig.start_game()
            rig.post("start_mb")
            expect(rig.game.balls_in_play).to_equal(3)
        finally:
            rig.stop()

    def it_takes_balls_from_its_ball_locks_first(tmp_path):
        rig = _rig(tmp_path, _devices, _multiballs(ball_locks="bd_lock"))
        try:
            rig.start_game()
            rig.switch("s_target")
            rig.switch("s_lock1", state="active")       # ball 1 is held in the lock
            rig.advance(0.6)
            rig.post("start_mb")
            rig.advance(0.1)
            # the locked ball, not a new one
            expect(rig.machine.coils["c_lock"].pulses).to_equal(1)
            expect(rig.machine.trough().balls).to_equal(2)
        finally:
            rig.stop()

    def it_doesnt_start_while_disabled(tmp_path):   # enabled on ball_started (MPF's default)
        rig = _rig(tmp_path, _devices, _multiballs())
        try:
            rig.start_game()
            rig.machine.multiballs["mb"].disable()
            rig.post("start_mb")
            expect(rig.game.balls_in_play).to_equal(1)
        finally:
            rig.stop()

    def it_doesnt_start_again_while_running(game):
        _start(game)
        game.post("start_mb")
        expect(game.game.balls_in_play).to_equal(2)


def describe_shoot_again():
    def it_says_a_ball_will_come_back_until_it_ends(game):
        _start(game)
        expect(game.machine.playfield.will_ball_return()).to_be_true()
        game.advance(10)
        expect(game.machine.playfield.will_ball_return()).to_be_false()

    def it_gives_a_drained_ball_back(game):
        _start(game)
        game.drain()
        expect(game).to_have_posted("multiball_mb_shoot_again")
        expect(game.game.balls_in_play).to_equal(2)
        expect(game.machine.trough().balls).to_equal(1)   # served again

    def it_ends_after_shoot_again(game):
        _start(game)
        game.advance(10)
        expect(game).to_have_posted("multiball_mb_shoot_again_ended")
        game.drain()
        expect(game).to_have_posted("multiball_mb_ball_lost")
        expect(game).to_have_posted("multiball_mb_ended")
        expect(game.game.balls_in_play).to_equal(1)
        expect(game.game.player.ball).to_equal(1)          # the ball goes on

    def it_posts_hurry_up_and_grace_period(tmp_path):
        rig = _rig(
            tmp_path,
            _devices,
            _multiballs(shoot_again="10s", hurry_up_time="2s", grace_period="1s"),
        )
        try:
            rig.start_game()
            rig.post("start_mb")
            rig.advance(8.1)
            expect(rig).to_have_posted("multiball_mb_hurry_up")
            rig.advance(2)
            expect(rig).to_have_posted("multiball_mb_grace_period")
            expect(rig).not_to_have_posted("multiball_mb_shoot_again_ended")
            rig.advance(1)
            expect(rig).to_have_posted("multiball_mb_shoot_again_ended")
        finally:
            rig.stop()

    def it_ends_shoot_again_early_on_its_stop_events(tmp_path):
        rig = _rig(
            tmp_path,
            _devices,
            _multiballs(stop_events="stop_mb", hurry_up_time="2s", grace_period="1s"),
        )
        try:
            rig.start_game()
            rig.post("start_mb")
            rig.post("stop_mb")
            expect(rig).to_have_posted("multiball_mb_shoot_again_ended")
            # what was still to come is posted now
            expect(rig).to_have_posted("multiball_mb_hurry_up")
            expect(rig).to_have_posted("multiball_mb_grace_period")
        finally:
            rig.stop()

    def it_has_none_with_shoot_again_0(tmp_path):
        rig = _rig(tmp_path, _devices, _multiballs(shoot_again=0))
        try:
            rig.start_game()
            rig.post("start_mb")
            expect(rig).to_have_posted("multiball_mb_shoot_again_ended")
        finally:
            rig.stop()

    def it_gives_balls_back_until_its_stopped_with_shoot_again_below_0(tmp_path):  # MPF: -1
        rig = _rig(tmp_path, _devices, _multiballs(shoot_again=-1, stop_events="stop_mb"))
        try:
            rig.start_game()
            rig.post("start_mb")
            rig.advance(600)
            expect(rig.machine.multiballs["mb"].is_shooting_again).to_be_true()
            rig.post("stop_mb")
            expect(rig).to_have_posted("multiball_mb_shoot_again_ended")
        finally:
            rig.stop()


def _adding(tmp_path, **settings):
    rig = _rig(tmp_path, _devices, _multiballs(add_a_ball_events="add_mb", **settings))
    rig.start_game()
    rig.switch("s_target")
    return rig


def describe_add_a_ball():
    def it_adds_one_while_running(tmp_path):
        rig = _adding(tmp_path, balls=2)
        try:
            _start(rig)
            rig.post("add_mb")
            expect(rig.game.balls_in_play).to_equal(3)
            expect(rig.last_posted("multiball_mb_ball_added")).to_equal({"balls": 3})
        finally:
            rig.stop()

    def it_adds_nothing_before_it_starts(tmp_path):
        rig = _adding(tmp_path)
        try:
            rig.post("add_mb")
            expect(rig.game.balls_in_play).to_equal(1)
            expect(rig).not_to_have_posted("multiball_mb_ball_added")
        finally:
            rig.stop()

    def it_adds_as_many_as_it_says(tmp_path):
        rig = _adding(tmp_path, balls=2, balls_added=2, will_add=True)
        try:
            _start(rig)
            rig.post("add_mb")
            expect(rig.game.balls_in_play).to_equal(5)
        finally:
            rig.stop()

    def it_gives_balls_back_again_once_shoot_again_is_over(tmp_path):
        rig = _adding(tmp_path, shoot_again="10s", add_a_ball_shoot_again="5s")
        try:
            _start(rig)
            rig.advance(10)
            rig.post("add_mb")
            expect(rig).to_have_posted("ball_save_mb_add_a_ball_timer_start")
            rig.drain()
            expect(rig.game.balls_in_play).to_equal(3)        # given back
            rig.advance(5)
            rig.drain()
            expect(rig.game.balls_in_play).to_equal(2)        # lost
        finally:
            rig.stop()

    def it_can_start_or_add(tmp_path):
        rig = _rig(tmp_path, _devices, _multiballs(start_or_add_a_ball_events="more"))
        try:
            rig.start_game()
            rig.switch("s_target")
            rig.post("more")
            expect(rig.game.balls_in_play).to_equal(2)
            rig.post("more")
            expect(rig.game.balls_in_play).to_equal(3)
        finally:
            rig.stop()


def describe_multiball_config():
    @pytest.mark.parametrize(
        ("settings", "message"),
        [
            ({}, "needs balls"),
            ({"balls": 1}, "at least 2"),
            ({"balls": 0, "will_add": True}, "at least 1"),
            ({"balls": 2, "will_add": "more"}, "will_add"),
            ({"balls": 2, "ball_locks": "bd_nope"}, "no ball device named bd_nope"),
            ({"balls": 2, "restart_grace_period": "1s"}, "not supported yet"),
            ({"balls": 2, "colour": "red"}, "unknown setting"),
            ({"balls": 2, "ball_count_type": "add"}, "ball_count_type is will_add"),
        ],
    )
    def it_explains_a_mistake(tmp_path, settings, message):
        def edit(config):
            _devices(config)
            config["multiballs"] = {"mb": settings}

        with pytest.raises(ConfigError, match=message):
            GameRig(basic_machine(tmp_path, edit=edit))
