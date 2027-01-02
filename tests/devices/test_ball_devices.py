"""Ball devices, as MPF's: counting, ejecting, confirming, retrying, kickers and plunger lanes.

The scenarios follow MPF's ball device tests (test_BallDevice*.py at the pinned commit).
"""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.testing import GameRig, expect


def _plunger_lane(config):
    config["switches"]["s_shooter_lane"] = {"number": "20"}
    config["ball_devices"]["bd_trough"]["eject_targets"] = "bd_shooter_lane"
    config["ball_devices"]["bd_shooter_lane"] = {
        "ball_switches": "s_shooter_lane",
        "is_mechanical_eject": True,
    }


def _auto_kicker(config):
    """The plunger lane also has a coil, to launch a ball by itself."""
    config["coils"]["c_auto_kicker"] = {"number": "20"}
    config["ball_devices"]["bd_shooter_lane"]["eject_coil"] = "c_auto_kicker"


def _devices(config):
    """A playfield switch, a kicker (entrance switch) and a two-ball lock."""
    switches, coils = config["switches"], config["coils"]
    switches["s_target"]["tags"] = "playfield_active"
    switches |= {
        "s_kicker": {"number": "30"},
        "s_lock1": {"number": "31"},
        "s_lock2": {"number": "32"},
        "s_jam": {"number": "33"},
    }
    coils |= {"c_kicker": {"number": "30"}, "c_lock": {"number": "31"}}
    config["ball_devices"] |= {
        "bd_kicker": {
            "entrance_switch": "s_kicker",
            "ball_capacity": 1,
            "eject_coil": "c_kicker",
            "eject_timeouts": "1s",
        },
        "bd_lock": {
            "ball_switches": "s_lock1, s_lock2",
            "eject_coil": "c_lock",
            "eject_timeouts": "2s",
        },
    }


def _rig(tmp_path, *edits, will_simulate_balls=True):
    def edit(config):
        for change in edits:
            change(config)

    return GameRig(basic_machine(tmp_path, edit=edit), will_simulate_balls=will_simulate_balls)


@pytest.fixture
def game(tmp_path):
    rig = _rig(tmp_path, _plunger_lane)
    yield rig
    rig.stop()


@pytest.fixture
def devices(tmp_path):
    rig = _rig(tmp_path, _devices)
    yield rig
    rig.stop()


def _shooter_lane(game):
    return game.machine.switches["s_shooter_lane"].state


def _pulses(rig, coil):
    return [pulse.duration for pulse in rig.machine.coils[coil].hw_driver.pulses]


def describe_a_plunger_lane():
    def it_starts_empty(game):  # only the trough starts with balls
        expect(_shooter_lane(game)).to_be_false()
        expect(game.machine.trough().balls).to_equal(3)

    def it_gets_the_ball_the_trough_ejects(game):
        game.start_game()
        game.advance(0.3)
        expect(game.machine.trough().balls).to_equal(2)
        expect(_shooter_lane(game)).to_be_true()
        # the lane counted it
        expect(game).to_have_posted("balldevice_bd_trough_ball_eject_success")

    def it_isnt_a_drain(game):  # it has no drain tag
        game.start_game()
        game.advance(0.3)
        expect(game.game.player.ball).to_equal(1)
        expect(game).not_to_have_posted("ball_drain")

    def it_shoots_a_waiting_ball_before_a_spec_drains_it(game):
        game.start_game()
        game.drain()
        expect(game.game.player.ball).to_equal(2)
        game.advance(0.3)
        expect(_shooter_lane(game)).to_be_true()   # ball 2 is waiting in the lane
        expect(game.machine.trough().balls).to_equal(2)

    def it_lets_the_player_shoot_the_ball(game):
        game.start_game()
        game.advance(0.3)
        game.switch("s_shooter_lane", state="inactive")   # plunged
        expect(game.machine.ball_devices["bd_shooter_lane"].balls).to_equal(0)

    def it_says_the_ball_was_plunged_once_its_gone(game):
        game.start_game()
        game.advance(0.3)
        expect(game).not_to_have_posted("ball_plunged")
        game.switch("s_shooter_lane", state="inactive")
        game.advance(0.4)
        expect(game).not_to_have_posted("ball_plunged")    # gone: open for exit_count_delay
        game.advance(0.2)
        expect(game).to_have_posted("ball_plunged", times=1)

    def it_doesnt_take_a_bouncing_switch_for_a_plunge(game):
        game.start_game()
        game.advance(1)
        game.switch("s_shooter_lane", state="inactive")
        game.advance(0.034)
        game.switch("s_shooter_lane", state="active")
        game.advance(2)
        expect(game).not_to_have_posted("ball_plunged")
        expect(game).not_to_have_posted("ball_rolled_back")

    def it_says_a_ball_rolled_back_before_it_hit_anything(game):
        game.start_game()
        game.advance(0.3)
        game.switch("s_shooter_lane", state="inactive")
        game.advance(1)                                       # a soft plunge…
        game.switch("s_shooter_lane", state="active")         # …back down the lane
        game.advance(1)
        expect(game).to_have_posted("ball_rolled_back", times=1)

    def it_doesnt_once_the_ball_has_hit_something(game):
        game.start_game()
        game.advance(0.3)
        game.switch("s_shooter_lane", state="inactive")
        game.switch("s_target")                               # on the playfield: a confirmed eject
        game.drain()
        expect(game).not_to_have_posted("ball_rolled_back")

    def it_waits_for_the_player_however_long_it_takes(game):   # no eject timeout for the player
        game.start_game()
        game.advance(120)
        expect(_shooter_lane(game)).to_be_true()
        expect(game).not_to_have_posted("balldevice_bd_shooter_lane_ball_eject_failed")


def describe_ejecting_to_the_playfield():
    def it_is_confirmed_by_a_playfield_switch(devices):
        devices.start_game()
        expect(devices.machine.playfield.balls).to_equal(0)   # on its way
        devices.switch("s_target")
        expect(devices.machine.playfield.balls).to_equal(1)
        expect(devices).to_have_posted("balldevice_bd_trough_ball_eject_success")

    def it_is_confirmed_by_the_timeout_when_the_ball_doesnt_come_back(devices):
        devices.start_game()
        devices.advance(9)
        expect(devices.machine.playfield.balls).to_equal(0)
        devices.advance(1)                                    # eject_timeouts: 10s by default
        expect(devices.machine.playfield.balls).to_equal(1)

    def it_tries_again_when_the_ball_comes_back(devices):
        devices.start_game()
        devices.switch("s_trough1", state="active")         # it rolled back in
        devices.advance(1)
        expect(devices).to_have_posted("balldevice_bd_trough_ball_eject_failed")
        expect(devices.machine.coils["c_trough_eject"].pulses).to_equal(2)
        expect(devices.machine.trough().balls).to_equal(2)   # and out again

    def it_tries_again_when_the_ball_doesnt_leave(tmp_path):
        rig = _rig(tmp_path, _devices, will_simulate_balls=False)   # the coil fires, nothing moves
        try:
            rig.start_game()
            expect(rig.machine.coils["c_trough_eject"].pulses).to_equal(1)
            rig.advance(10.1)
            expect(rig).to_have_posted("balldevice_bd_trough_ball_eject_failed")
            expect(rig.machine.coils["c_trough_eject"].pulses).to_equal(2)
        finally:
            rig.stop()

    def it_gives_up_after_max_eject_attempts(tmp_path):
        def two_tries(config):
            config["ball_devices"]["bd_trough"] |= {"max_eject_attempts": 2, "eject_timeouts": "2s"}

        rig = _rig(tmp_path, _devices, two_tries, will_simulate_balls=False)
        try:
            rig.start_game()
            rig.advance(5)
            expect(rig).to_have_posted("balldevice_bd_trough_broken")
            expect(rig.machine.trough().state).to_equal("eject_broken")
            expect(rig.machine.coils["c_trough_eject"].pulses).to_equal(2)
        finally:
            rig.stop()

    def it_keeps_no_ball_for_the_playfield_once_it_gives_up(tmp_path):   # MPF #2023
        def two_tries(config):
            config["ball_devices"]["bd_trough"] |= {"max_eject_attempts": 2, "eject_timeouts": "2s"}

        rig = _rig(tmp_path, _devices, two_tries, will_simulate_balls=False)
        try:
            rig.start_game()
            rig.advance(10)
            expect(rig.machine.trough().state).to_equal("eject_broken")
            expect(rig.machine.playfield.available).to_equal(0)
        finally:
            rig.stop()

    def it_fires_the_jam_pulse_while_the_jam_switch_is_closed(tmp_path):
        def jam(config):
            config["ball_devices"]["bd_trough"] |= {
                "jam_switch": "s_jam",
                "eject_coil_jam_pulse": "15ms",
            }

        rig = _rig(tmp_path, _devices, jam, will_simulate_balls=False)
        try:
            rig.switch("s_jam", state="active")
            rig.advance(1)
            rig.start_game()
            expect(_pulses(rig, "c_trough_eject")).to_equal([15])
        finally:
            rig.stop()

    def it_counts_a_jam_switch_in_ball_switches_once(tmp_path):
        def jam(config):
            config["ball_devices"]["bd_trough"] |= {
                "ball_switches": "s_trough1, s_trough2, s_trough3, s_jam",   # as MPF lists it
                "jam_switch": "s_jam",
            }

        rig = _rig(tmp_path, _devices, jam, will_simulate_balls=False)
        try:
            for switch in ("s_trough1", "s_trough2", "s_trough3", "s_jam"):
                rig.switch(switch, state="active")
            rig.advance(1)
            trough = rig.machine.trough()
            expect(trough.counter.capacity).to_equal(3)
            expect(trough.balls).to_equal(4)                 # three, and the one jammed
        finally:
            rig.stop()

    def it_fires_the_retry_pulse_after_retries_before_increasing_pulse(tmp_path):
        def retry(config):
            config["ball_devices"]["bd_trough"] |= {
                "eject_coil_retry_pulse": "40ms",
                "eject_timeouts": "2s",
                "retries_before_increasing_pulse": 2,
            }

        rig = _rig(tmp_path, _devices, retry, will_simulate_balls=False)
        try:
            rig.start_game()
            rig.advance(4.5)                              # a try every 2s
            # the coil's 20ms, then 40ms
            expect(_pulses(rig, "c_trough_eject")).to_equal([20, 20, 40])
        finally:
            rig.stop()


def describe_a_drain():
    def it_posts_ball_drain_for_a_ball_captured_from_the_playfield(devices):
        devices.start_game()
        devices.switch("s_target")
        devices.drain()
        expect(devices).to_have_posted("balldevice_captured_from_playfield")
        expect(devices).to_have_posted("ball_drain")
        expect(devices.machine.playfield.balls).to_equal(0)

    # an expected ball: a confirmed eject
    def it_doesnt_post_ball_drain_for_a_ball_it_was_sent(game):
        game.start_game()
        game.advance(1)
        expect(game).to_have_posted("balldevice_bd_shooter_lane_ball_enter")
        expect(game).not_to_have_posted("ball_drain")


def describe_a_kicker():   # MPF: test_BallDeviceSingle, entrance switch counting
    def it_counts_a_ball_on_its_entrance_switch_and_kicks_it_out(devices):
        devices.start_game()
        devices.switch("s_target")                       # ball 1 is on the playfield
        devices.switch("s_kicker")                       # and goes in the kicker
        expect(devices).to_have_posted("balldevice_captured_from_playfield")
        expect(devices).to_have_posted("balldevice_bd_kicker_ball_enter")
        expect(devices.machine.coils["c_kicker"].pulses).to_equal(1)   # nothing held it
        devices.advance(1.1)                              # its eject_timeouts: 1s
        expect(devices).to_have_posted("balldevice_bd_kicker_ball_eject_success")
        expect(devices.machine.playfield.balls).to_equal(1)

    # a full count is certain
    def it_kicks_at_once_when_full_even_with_the_ball_on_its_switch(devices):
        devices.start_game()
        devices.switch("s_kicker", state="active")
        expect(devices.machine.coils["c_kicker"].pulses).to_equal(1)

    def it_waits_for_a_ball_resting_on_its_switch_to_settle_while_it_has_room(tmp_path):
        def two_balls(config):
            config["ball_devices"]["bd_kicker"]["ball_capacity"] = 2

        rig = _rig(tmp_path, _devices, two_balls)
        try:
            rig.start_game()
            rig.switch("s_kicker", state="active")       # stays active: another ball may follow
            rig.advance(1.9)
            expect(rig.machine.coils["c_kicker"].pulses).to_equal(0)
            rig.advance(0.2)                              # MPF's settle time: 2s
            expect(rig.machine.coils["c_kicker"].pulses).to_equal(1)
        finally:
            rig.stop()

    def it_takes_part_in_ball_search(devices):
        expect([s.name for s in devices.machine.ball_search.searchers]).to_contain("bd_kicker")


def describe_a_lock():
    def it_ejects_a_ball_nothing_holds(devices):
        devices.start_game()
        devices.switch("s_target")
        devices.switch("s_lock1", state="active")
        # counted once still for entrance_count_delay
        devices.advance(0.6)
        expect(devices.machine.coils["c_lock"].pulses).to_equal(1)

    def it_says_when_a_ball_it_sent_never_arrives(tmp_path):   # MPF: ball_missing_timeouts
        def to_lock(config):
            config["ball_devices"]["bd_trough"] |= {
                "eject_targets": "bd_lock",
                "eject_timeouts": "2s",
                "ball_missing_timeouts": "5s",
            }

        rig = _rig(tmp_path, _devices, to_lock, will_simulate_balls=False)
        try:
            rig.machine.trough().eject(1, rig.machine.ball_devices["bd_lock"])
            rig.advance()
            rig.switch("s_trough1", state="inactive")       # it left, and never got there
            rig.advance(7.1)
            expect(rig).to_have_posted("balldevice_bd_trough_ball_missing")
            expect(rig).to_have_posted("balldevice_ball_missing")
            expect(rig.machine.playfield.balls).to_equal(1)   # it's on the playfield, somewhere
        finally:
            rig.stop()


def describe_eject_events():
    def it_ejects_one_ball_each_time(tmp_path):                 # from a trough, say: it keeps them
        def eject_one(config):
            config["ball_devices"]["bd_trough"]["eject_events"] = "let_one_go"

        rig = _rig(tmp_path, eject_one)
        try:
            rig.advance(5)
            expect(rig.machine.coils["c_trough_eject"].pulses).to_equal(0)
            rig.post("let_one_go")
            rig.advance(15)                                     # confirmed by its eject timeout
            expect(rig.machine.coils["c_trough_eject"].pulses).to_equal(1)
            rig.post("let_one_go")
            rig.advance(15)
            expect(rig.machine.coils["c_trough_eject"].pulses).to_equal(2)
        finally:
            rig.stop()


def describe_eject_all_events():
    def it_ejects_every_ball(tmp_path):
        def eject_all(config):
            config["ball_devices"]["bd_lock"]["eject_all_events"] = "empty_the_lock"

        rig = _rig(tmp_path, _devices, eject_all)
        try:
            rig.machine.ball_devices["bd_lock"].baseline()
            rig.switch("s_lock1", state="active")
            rig.switch("s_lock2", state="active")
            rig.machine.ball_devices["bd_lock"].baseline()   # two balls there from the start
            rig.post("empty_the_lock")
            rig.advance(5)
            expect(rig.machine.coils["c_lock"].pulses).to_equal(2)
        finally:
            rig.stop()

    def it_counts_every_ball_that_leaves_on_one_pulse(tmp_path):   # MPF #2099: a post drops
        def eject_all(config):
            config["ball_devices"]["bd_lock"]["eject_all_events"] = "empty_the_lock"

        rig = _rig(tmp_path, _devices, eject_all, will_simulate_balls=False)
        try:
            lock, playfield = rig.machine.ball_devices["bd_lock"], rig.machine.playfield
            rig.switch("s_lock1", state="active")
            rig.switch("s_lock2", state="active")
            lock.baseline()
            rig.post("empty_the_lock")
            while not rig.machine.coils["c_lock"].pulses:
                rig.advance(0.01)
            rig.switch("s_lock1", state="inactive")
            rig.switch("s_lock2", state="inactive")
            rig.advance(20)
            expect(rig.machine.coils["c_lock"].pulses).to_equal(1)
            expect((lock.state, lock.available, len(lock._queue))).to_equal(("idle", 0, 0))
            expect((playfield.balls, playfield.available)).to_equal((2, 2))
            expect(rig).not_to_have_posted("balldevice_bd_lock_ball_missing")
        finally:
            rig.stop()


def describe_ball_device_config():
    @pytest.mark.parametrize(
        ("edit", "message"),
        [
            (
                lambda c: c["ball_devices"]["bd_trough"].update(eject_targets="bd_nope"),
                "no ball device named 'bd_nope'",
            ),
            (
                lambda c: c["ball_devices"].update(bd_lock={"ball_switches": "s_target"}),
                "needs an eject_coil",
            ),
            (
                lambda c: c["ball_devices"].update(bd_lock={"eject_coil": "c_left_sling"}),
                "needs ball_switches",
            ),
            (
                lambda c: c["ball_devices"].update(
                    bd_lock={"entrance_switch": "s_target", "eject_coil": "c_left_sling"}
                ),
                "needs a ball_capacity",
            ),
            (
                lambda c: c["ball_devices"].update(
                    bd_lock={
                        "ball_switches": "s_target",
                        "entrance_switch": "s_target",
                        "eject_coil": "c_left_sling",
                    }
                ),
                "not both",
            ),
            (
                lambda c: c["ball_devices"].update(
                    bd_lock={
                        "ball_switches": "s_target",
                        "ball_capacity": 2,
                        "eject_coil": "c_left_sling",
                    }
                ),
                "count the capacity",
            ),
            (
                lambda c: c["ball_devices"]["bd_trough"].update(eject_timeouts="300ms"),
                "longer than entrance_count_delay",
            ),
            (
                lambda c: c["ball_devices"]["bd_trough"].update(ball_missing_timeouts="5s"),
                "longer than every eject",
            ),
            (
                lambda c: c["ball_devices"]["bd_trough"].update(is_mechanical_eject=True),
                "one ball switch",
            ),
            (
                lambda c: c["ball_devices"]["bd_trough"].update(colour="red"),
                "not supported: colour",
            ),
        ],
    )
    def it_explains_a_mistake(tmp_path, edit, message):
        with pytest.raises(ConfigError, match=message):
            GameRig(basic_machine(tmp_path, edit=edit))


def describe_balls_somewhere_at_power_on():
    # MPF: a mechanical eject while idle
    def it_lets_the_player_shoot_a_ball_nothing_asked_for(tmp_path):
        rig = _rig(tmp_path, _devices, _plunger_lane)
        try:
            rig.at_power_on("s_shooter_lane")
            rig.switch("s_shooter_lane", state="inactive")
            rig.advance(0.6)
            rig.switch("s_target")
            expect(rig).to_have_posted("balldevice_bd_shooter_lane_ball_eject_success")
            expect(rig.machine.playfield.balls).to_equal(1)
        finally:
            rig.stop()

    def it_says_when_a_ball_disappears_from_an_idle_device(tmp_path):
        rig = _rig(tmp_path, _devices)
        try:
            rig.at_power_on("s_lock1")
            rig.switch("s_lock1", state="inactive")
            rig.advance(0.6)
            expect(rig).to_have_posted("balldevice_bd_lock_ball_missing")
            expect(rig.machine.playfield.balls).to_equal(1)
        finally:
            rig.stop()

    def it_sends_a_ball_left_in_a_hole_home(tmp_path):
        rig = _rig(tmp_path, _devices)
        try:
            rig.at_power_on("s_lock1", empty=["s_trough3"])
            expect(rig.machine.coils["c_lock"].pulses).to_equal(0)   # the count settles first
            rig.advance(1.1)
            expect(rig.machine.coils["c_lock"].pulses).to_equal(1)
            rig.advance(2.1)
            expect(rig).to_have_posted("balldevice_bd_lock_ball_eject_success")
            expect(rig.machine.playfield.balls).to_equal(1)
        finally:
            rig.stop()

    def it_waits_for_switches_the_boards_only_just_read(tmp_path):
        rig = _rig(tmp_path, _devices)
        try:
            # as a board reports them at startup: states, with no events
            machine = rig.machine
            lock = machine.switches["s_lock1"].hw.number
            machine.sync_switch_states(machine.platform, {lock: 1})
            machine.ball_devices["bd_lock"].baseline()
            rig.advance(1.1)
            expect(machine.coils["c_lock"].pulses).to_equal(1)
        finally:
            rig.stop()

    def it_sends_every_ball_in_a_lock_home(tmp_path):
        rig = _rig(tmp_path, _devices)
        try:
            rig.at_power_on("s_lock1", "s_lock2", empty=["s_trough2", "s_trough3"])
            rig.advance(6)
            expect(rig.machine.coils["c_lock"].pulses).to_equal(2)
            expect(rig.machine.playfield.balls).to_equal(2)
        finally:
            rig.stop()

    def it_leaves_the_balls_at_home_where_they_are(tmp_path):
        rig = _rig(tmp_path, _devices)
        try:
            rig.advance(3)
            expect(rig.machine.coils["c_trough_eject"].pulses).to_equal(0)
        finally:
            rig.stop()

    def it_launches_a_ball_left_in_a_plunger_lane_with_a_coil(tmp_path):   # the field's cleared
        def kicker(config):
            config["coils"]["c_auto_kicker"] = {"number": "50"}
            config["ball_devices"]["bd_shooter_lane"]["eject_coil"] = "c_auto_kicker"

        rig = _rig(tmp_path, _devices, _plunger_lane, kicker)
        try:
            rig.at_power_on("s_shooter_lane", empty=["s_trough3"])
            rig.advance(3)
            expect(rig.machine.coils["c_auto_kicker"]).to_have_pulsed(times=1)
        finally:
            rig.stop()

    def it_leaves_a_ball_in_a_plunger_lane_without_one_to_the_player(tmp_path):
        rig = _rig(tmp_path, _devices, _plunger_lane)
        try:
            rig.at_power_on("s_shooter_lane", empty=["s_trough3"])
            rig.advance(3)
            expect(rig).not_to_have_posted("balldevice_bd_shooter_lane_ejecting_ball")
        finally:
            rig.stop()

    def it_collects_balls_away_from_home_before_a_game(tmp_path):   # MPF: collect_balls
        rig = _rig(tmp_path, _devices)
        try:
            # one of the three balls is in the lock
            rig.at_power_on("s_lock1", empty=["s_trough3"])
            rig.start_game()
            expect(rig.game).to_be_none()                # not every ball is home
            expect(rig.machine.coils["c_lock"].pulses).to_equal(1)
        finally:
            rig.stop()


def describe_a_drain_that_isnt_the_trough():
    def it_posts_ball_drain_and_sends_the_ball_to_the_trough(tmp_path):
        def drain(config):
            config["switches"]["s_drain"] = {"number": "40"}
            config["coils"]["c_drain"] = {"number": "40"}
            config["ball_devices"]["bd_trough"]["tags"] = "trough, home"
            config["ball_devices"]["bd_drain"] = {
                "ball_switches": "s_drain",
                "eject_coil": "c_drain",
                "eject_targets": "bd_trough",
                "tags": "drain",
            }

        rig = _rig(tmp_path, _devices, drain)
        try:
            rig.start_game()
            rig.switch("s_target")
            rig.switch("s_drain", state="active")
            rig.advance(1)
            expect(rig).to_have_posted("ball_drain")
            expect(rig.machine.coils["c_drain"].pulses).to_equal(1)
            rig.advance(1)
            expect(rig).to_have_posted("balldevice_bd_drain_ball_eject_success")   # into the trough
        finally:
            rig.stop()


def describe_asking_for_a_ball_when_there_is_none():
    def it_waits_until_one_comes(tmp_path):
        rig = _rig(tmp_path, _devices)
        try:
            rig.at_power_on(empty=["s_trough1", "s_trough2", "s_trough3"])
            rig.machine.playfield.add_ball()
            rig.advance(1)
            expect(rig.machine.coils["c_trough_eject"].pulses).to_equal(0)
            rig.switch("s_trough1", state="active")
            rig.advance(1)
            expect(rig.machine.coils["c_trough_eject"].pulses).to_equal(1)
        finally:
            rig.stop()


def describe_a_full_kicker():
    def it_ignores_another_ball_over_its_entrance(devices):
        devices.machine.ball_devices["bd_kicker"].counter._balls = 1   # full already
        devices.switch("s_kicker")
        expect(devices.machine.ball_devices["bd_kicker"].balls).to_equal(0)


def describe_ball_counts():   # MPF's machine: balls_installed and min_balls
    def _counts(**machine):
        def edit(config):
            config["machine"] = machine
            # off by default, as in MPF
            config["playfields"] = {"playfield": {"is_ball_search_enabled": True}}

        return edit

    def it_starts_a_game_with_the_balls_the_machine_has(tmp_path):   # 2 balls in a 3-ball trough
        rig = _rig(tmp_path, _counts(balls_installed=2))
        try:
            rig.at_power_on(empty=["s_trough3"])
            rig.start_game()
            expect(rig.game).not_to_be_none()
        finally:
            rig.stop()

    def it_wont_start_with_fewer_than_min_balls_and_looks_for_them(tmp_path):
        rig = _rig(tmp_path, _counts(min_balls=3))
        try:
            # a search gave up on one: the rest would do otherwise
            rig.machine.ball_search.lost_balls = 1
            rig.at_power_on(empty=["s_trough3"])
            rig.start_game()
            expect(rig.game).to_be_none()
            expect(rig).to_have_posted("ball_search_started")
        finally:
            rig.stop()

    def it_looks_for_missing_balls_when_attract_starts(tmp_path):
        rig = _rig(tmp_path, _counts(balls_installed=3))
        try:
            rig.at_power_on(empty=["s_trough3"])
            rig.mode("attract").stop()
            rig.advance()
            rig.mode("attract").start()   # as after a game
            rig.advance()
            expect(rig).to_have_posted("ball_search_started")
        finally:
            rig.stop()

    def it_looks_for_them_once_the_machine_has_started(tmp_path):   # after an update, say
        rig = _rig(tmp_path, _counts(balls_installed=3))
        try:
            rig.at_power_on(empty=["s_trough3"])
            rig.machine.events.post("reset_complete")
            rig.advance(2)
            expect(rig).to_have_posted("ball_search_started")
        finally:
            rig.stop()

    def it_doesnt_look_at_startup_with_every_ball_found(tmp_path):   # one in a hole, say
        rig = _rig(tmp_path, _devices, _counts(balls_installed=3))
        try:
            rig.at_power_on("s_lock1", empty=["s_trough3"])
            rig.machine.events.post("reset_complete")
            rig.advance(2)
            expect(rig).not_to_have_posted("ball_search_started")
            expect(rig.machine.coils["c_lock"]).to_have_pulsed(times=1)       # it's sent home
        finally:
            rig.stop()

    def it_doesnt_look_without_balls_installed(tmp_path):   # the trough's capacity is only a guess
        rig = _rig(tmp_path, _counts())
        try:
            rig.at_power_on(empty=["s_trough3"])
            rig.mode("attract").stop()
            rig.advance()
            rig.mode("attract").start()
            rig.advance()
            expect(rig).not_to_have_posted("ball_search_started")
        finally:
            rig.stop()

    def it_refuses_a_setting_it_doesnt_know(tmp_path):
        with pytest.raises(ConfigError, match="machine: unknown setting"):
            _rig(tmp_path, _counts(balls=3))



def describe_a_plunger_lane_with_an_auto_kicker():
    @pytest.fixture
    def kicker(tmp_path):
        rig = _rig(tmp_path, _devices, _plunger_lane, _auto_kicker)
        rig.start_game()
        rig.plunge()
        rig.switch("s_target")
        yield rig
        rig.stop()

    def it_says_a_ball_it_launches_was_plunged_too(kicker):
        kicker.advance(1)
        plunges = kicker.times_posted("ball_plunged")      # the player's, at the start

        kicker.machine.playfield.add_ball()
        kicker.advance(3)

        expect(kicker.machine.coils["c_auto_kicker"]).to_have_pulsed(times=1)
        expect(kicker).to_have_posted("ball_plunged", times=plunges + 1)

    def it_waits_for_the_player_with_the_balls_it_doesnt_launch(kicker):
        kicker.machine.playfield.add_ball(player_controlled=True)
        kicker.advance(5)
        expect(kicker.machine.switches["s_shooter_lane"]).to_be_active()
        expect(kicker.machine.coils["c_auto_kicker"]).to_have_pulsed(times=0)

    def it_takes_a_ball_plunged_by_hand_for_the_launch_it_was_waiting_for(kicker):
        kicker.machine.playfield.add_ball(2)
        kicker.advance(3)                                    # one launched, one waiting behind it
        kicker.switch("s_shooter_lane", state="inactive")     # the player plunged that one
        kicker.advance(1)
        kicker.switch("s_target")
        kicker.switch("s_target")
        kicker.drain()                                       # 3 in play: one comes home

        kicker.machine.playfield.add_ball(player_controlled=True)
        kicker.advance(5)

        expect(kicker.machine.coils["c_auto_kicker"]).to_have_pulsed(times=1)
        expect(kicker.machine.switches["s_shooter_lane"]).to_be_active()   # the player's ball


    def context_when_a_ball_never_gets_to_the_lane():   # Grand Prix: it bounced past its switch
        @pytest.fixture
        def lane(tmp_path):
            def gives_up(config):
                config["ball_devices"]["bd_trough"] |= {
                    "eject_timeouts": "2s",
                    "ball_missing_timeouts": "5s",
                }

            rig = _rig(
                tmp_path,
                _devices,
                _plunger_lane,
                _auto_kicker,
                gives_up,
                will_simulate_balls=False,
            )
            rig.settle()
            rig.machine.playfield.add_ball()                  # a ball save's, to launch
            rig.advance()
            rig.switch("s_trough1", state="inactive")         # it left, and the lane never saw it
            rig.advance(8)
            yield rig
            rig.stop()

        def it_drops_the_launch_it_was_waiting_for(lane):
            lane.machine.playfield.add_ball(player_controlled=True)   # the next ball's
            lane.advance()
            lane.switch("s_trough2", state="inactive")
            lane.switch("s_shooter_lane", state="active")
            lane.advance(5)

            expect(lane).to_have_posted("balldevice_bd_trough_ball_missing")
            expect(lane.machine.coils["c_auto_kicker"]).to_have_pulsed(times=0)
            expect(lane.machine.switches["s_shooter_lane"]).to_be_active()   # the player's to shoot

        def it_launches_the_next_ball_it_should(lane):
            lane.machine.playfield.add_ball()
            lane.advance()
            lane.switch("s_trough2", state="inactive")
            lane.switch("s_shooter_lane", state="active")
            lane.advance(3)

            expect(lane.machine.coils["c_auto_kicker"]).to_have_pulsed(times=1)


    # Grand Prix: a ball rolled back up the lane and out again as it was counted, and the launch
    # it got waited for the next ball, launching the player's and leaving a ball save's
    def context_when_a_ball_back_in_the_lane_leaves_as_its_counted():
        @pytest.fixture
        def lane(kicker):
            def gone():
                kicker.machine.set_switch("s_shooter_lane", 0)

            # between counting the ball and acting on it, as a busy machine can be
            kicker.machine.events.add_handler("balldevice_captured_from_playfield", gone)
            kicker.switch("s_shooter_lane", state="active")
            kicker.advance(5)
            kicker.switch("s_target")                            # it got to the playfield
            return kicker

        def it_takes_it_for_a_shot(lane):
            expect(lane.machine.coils["c_auto_kicker"]).to_have_pulsed(times=0)
            expect(lane.machine.ball_devices["bd_shooter_lane"].state).to_equal("idle")

        def it_waits_for_the_player_with_the_next_ball(lane):
            lane.machine.playfield.add_ball(player_controlled=True)
            lane.advance(5)

            expect(lane.machine.coils["c_auto_kicker"]).to_have_pulsed(times=0)
            expect(lane.machine.switches["s_shooter_lane"]).to_be_active()

        def it_launches_the_ball_a_save_sends_after_it(lane):
            lane.machine.playfield.add_ball(player_controlled=True)
            lane.advance(5)
            lane.switch("s_shooter_lane", state="inactive")      # the player plunged
            # two in play: no playfield switch says which, so its eject times out into a success
            lane.advance(11)

            lane.machine.playfield.add_ball()
            lane.advance(3)

            expect(lane.machine.coils["c_auto_kicker"]).to_have_pulsed(times=1)
            expect(lane.machine.switches["s_shooter_lane"]).to_be_inactive()


    # Grand Prix: the flippers dead, a drained ball took the place of the one just ejected
    def context_when_a_drained_ball_takes_the_place_of_the_one_it_ejects():
        @pytest.fixture
        def lane(tmp_path):
            rig = _rig(
                tmp_path,
                _devices,
                _plunger_lane,
                _auto_kicker,
                will_simulate_balls=False,
            )
            rig.settle()
            rig.machine.playfield.add_ball()                  # to launch
            rig.advance(0.5)
            rig.switch("s_shooter_lane", state="active")     # the trough's switches never changed
            rig.advance(1)
            rig.switch("s_shooter_lane", state="inactive")   # launched
            rig.advance(5)
            yield rig
            rig.stop()

        def it_takes_the_ball_getting_there_for_the_eject(lane):
            expect(lane.machine.coils["c_trough_eject"]).to_have_pulsed(times=1)
            expect(lane).to_have_posted("balldevice_bd_trough_ball_eject_success", times=1)
            expect(lane.machine.coils["c_auto_kicker"]).to_have_pulsed(times=1)

        def it_counts_the_ball_that_drained(lane):
            expect(lane).to_have_posted("balldevice_bd_trough_ball_enter", times=1)
            expect(lane.machine.trough().balls).to_equal(3)


def describe_a_ball_caught_before_its_eject_is_confirmed():
    def it_doesnt_count_it_on_the_playfield(tmp_path):
        rig = _rig(tmp_path, _devices, _plunger_lane)
        rig.start_game()
        rig.plunge()

        # straight into the kicker, with no playfield switch on the way
        rig.switch("s_kicker", state="active")
        rig.advance(0.1)

        expect(rig.machine.playfield.balls).to_equal(0)
        rig.stop()

    def it_counts_the_kicker_ball_once_it_kicks_it_out(tmp_path):
        rig = _rig(tmp_path, _devices, _plunger_lane)
        rig.start_game()
        rig.plunge()
        rig.switch("s_kicker", state="active")
        rig.advance(2)                                       # it kicks the ball out
        rig.switch("s_target")

        expect(rig.machine.playfield.balls).to_equal(1)
        rig.stop()


def describe_a_scoop_with_mechanical_eject():
    """As MPF's ``mechanical_eject``: its coil kicks out a ball that lands in it; only a ball
    served for the player to shoot waits for them."""

    def _scoop(config):
        config["switches"]["s_scoop"] = {"number": "34"}
        config["coils"]["c_scoop"] = {"number": "34"}
        config["ball_devices"]["bd_scoop"] = {
            "ball_switches": "s_scoop",
            "eject_coil": "c_scoop",
            "is_mechanical_eject": True,
        }

    def it_kicks_out_a_ball_that_lands_in_it(tmp_path):
        rig = _rig(tmp_path, _devices, _plunger_lane, _scoop)
        try:
            rig.start_game()
            rig.plunge()
            rig.switch("s_target")
            rig.switch("s_scoop", state="active")
            rig.advance(1)
            expect(rig.machine.coils["c_scoop"]).to_have_pulsed(times=1)
        finally:
            rig.stop()
