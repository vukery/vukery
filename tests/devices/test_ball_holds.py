"""Ball holds, as MPF's: hold balls in devices, let them go on events (MPF's test_BallHold.py)."""

import pytest

from tests.devices.test_ball_devices import _devices, _rig
from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.testing import GameRig, expect


def _holds(config):
    config["ball_holds"] = {
        "kicker_hold": {
            "hold_devices": "bd_kicker",
            "release_one_events": {"s_kicker_active": "1s"},
        },
        "lock_hold": {
            "hold_devices": "bd_lock",
            "release_one_events": "release_one",
            "release_all_events": "release_all",
            "release_one_if_full_events": "release_if_full",
        },
    }


@pytest.fixture
def game(tmp_path):
    rig = _rig(tmp_path, _devices, _holds)
    rig.start_game()
    rig.switch("s_target")            # ball 1 is on the playfield
    yield rig
    rig.stop()


def _lock(game, *switches):
    for switch in switches:
        game.switch(switch, state="active")
    game.advance(0.6)                 # counted once still for entrance_count_delay


def describe_a_ball_hold():
    def it_holds_a_ball_that_lands_in_its_device(game):
        _lock(game, "s_lock1")
        hold = game.machine.ball_holds["lock_hold"]
        expect(hold.balls_held).to_equal(1)
        expect(game).to_have_posted("ball_hold_lock_hold_held_ball")
        expect(game.machine.coils["c_lock"].pulses).to_equal(0)   # the device keeps it

    def it_holds_up_to_its_devices_capacity_by_default(game):
        _lock(game, "s_lock1", "s_lock2")
        expect(game.machine.ball_holds["lock_hold"].config.balls_to_hold).to_equal(2)
        expect(game).to_have_posted("ball_hold_lock_hold_full")

    def it_lets_one_go_on_its_release_one_events(game):
        _lock(game, "s_lock1", "s_lock2")
        game.post("release_one")
        game.advance(0.1)
        expect(game.machine.coils["c_lock"].pulses).to_equal(1)
        expect(game.machine.ball_holds["lock_hold"].balls_held).to_equal(1)
        expect(game).to_have_posted("ball_hold_lock_hold_balls_released")

    def it_lets_all_go_on_its_release_all_events(game):
        _lock(game, "s_lock1", "s_lock2")
        game.post("release_all")
        game.advance(5)
        expect(game.machine.coils["c_lock"].pulses).to_equal(2)
        expect(game.machine.ball_holds["lock_hold"].balls_held).to_equal(0)

    def it_lets_one_go_only_when_full_on_its_release_one_if_full_events(game):
        _lock(game, "s_lock1")
        game.post("release_if_full")
        expect(game.machine.coils["c_lock"].pulses).to_equal(0)
        _lock(game, "s_lock2")
        game.post("release_if_full")
        game.advance(0.1)
        expect(game.machine.coils["c_lock"].pulses).to_equal(1)

    def it_waits_the_delay_given_with_an_event(game):   # release_one_events: s_kicker_active: 1s
        game.switch("s_kicker")
        expect(game.machine.ball_holds["kicker_hold"].balls_held).to_equal(1)
        game.advance(0.9)
        expect(game.machine.coils["c_kicker"].pulses).to_equal(0)
        game.advance(0.2)
        expect(game.machine.coils["c_kicker"].pulses).to_equal(1)

    def it_holds_nothing_outside_a_ball_by_default(tmp_path):   # enable_events: ball_started (MPF)
        rig = _rig(tmp_path, _devices, _holds)
        try:
            _lock(rig, "s_lock1")
            expect(rig.machine.ball_holds["lock_hold"].balls_held).to_equal(0)
            expect(rig.machine.coils["c_lock"].pulses).to_equal(1)   # nothing held it: kicked out
        finally:
            rig.stop()

    def it_stops_holding_when_disabled(game):
        game.machine.ball_holds["lock_hold"].disable()
        _lock(game, "s_lock1")
        expect(game.machine.coils["c_lock"].pulses).to_equal(1)

    def it_forgets_a_held_ball_that_goes_missing(game):
        _lock(game, "s_lock1")
        game.post("balldevice_bd_lock_ball_missing", balls=1)
        expect(game.machine.ball_holds["lock_hold"].balls_held).to_equal(0)


def describe_where_a_ball_is_held():
    def it_names_the_device(game):
        hold = game.machine.ball_holds["lock_hold"]
        expect(hold.is_holding("bd_lock")).to_be_false()
        _lock(game, "s_lock1")
        expect(hold.is_holding("bd_lock")).to_be_true()


def describe_resetting():
    def it_releases_everything_when_the_ball_ends(game):
        _lock(game, "s_lock1")
        game.drain()                               # ball 1 drains: the held ball goes back in play
        game.advance(0.1)
        expect(game.machine.coils["c_lock"].pulses).to_equal(1)

    def it_doesnt_count_the_released_balls_as_drains_and_waits_for_them(game):
        _lock(game, "s_lock1")                     # ball 1 is held
        game.machine.ball_holds["lock_hold"].reset()
        game.advance(3)
        game.switch("s_target")
        # the released ball drains: it doesn't end the ball
        game.drain()
        expect(game.game.player.ball).to_equal(1)
        expect(game.game.balls_in_play).to_equal(1)


def describe_ball_hold_config():
    @pytest.mark.parametrize(
        ("holds", "message"),
        [
            ({"h": {}}, "needs hold_devices"),
            ({"h": {"hold_devices": "bd_nope"}}, "no ball device named bd_nope"),
            (
                {"h": {"hold_devices": "bd_lock", "source_playfield": "playfield"}},
                "not supported yet",
            ),
            ({"h": {"hold_devices": "bd_lock", "colour": "red"}}, "unknown setting"),
        ],
    )
    def it_explains_a_mistake(tmp_path, holds, message):
        def edit(config):
            _devices(config)
            config["ball_holds"] = holds

        with pytest.raises(ConfigError, match=message):
            GameRig(basic_machine(tmp_path, edit=edit))
