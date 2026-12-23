"""Drop targets and drop target banks, as MPF's (MPF's test_DropTargets.py)."""

import pytest

from tests.devices.test_ball_devices import _rig
from vukery.core.errors import ConfigError
from vukery.testing import GameRig, expect


def _targets(config):
    """Three targets in a bank with its own reset coil; one with both coils; one kept up."""
    config["switches"] |= {f"s_dt{n}": {"number": str(40 + n)} for n in range(1, 7)}
    config["coils"] |= {
        "c_bank_reset": {"number": "40"},
        "c_dt4_reset": {"number": "41"},
        "c_dt4_knockdown": {"number": "42"},
        "c_dt5_reset": {"number": "43", "default_hold_power": 0.25},
        "c_dt6_reset": {"number": "44"},
        "c_dt6_knockdown": {"number": "45"},
    }
    config["drop_targets"] = {
        "dt1": {"switch": "s_dt1"},
        "dt2": {"switch": "s_dt2"},
        "dt3": {"switch": "s_dt3"},
        "dt4": {
            "switch": "s_dt4",
            "reset_coil": "c_dt4_reset",
            "knockdown_coil": "c_dt4_knockdown",
            "reset_events": "ball_starting, reset_dt4",
            "knockdown_events": "knock_knock",
            "ignore_switch_ms": 100,
        },
        "dt5": {
            "switch": "s_dt5",
            "reset_coil": "c_dt5_reset",
            "max_reset_attempts": 3,
            "ignore_switch_ms": 100,
            "enable_keep_up_events": "keep_up",
            "disable_keep_up_events": "no_more_keep_up",
        },
    }
    config["drop_targets"]["dt6"] = {             # self-dropping: down until the game raises it
        "switch": "s_dt6",
        "reset_coil": "c_dt6_reset",
        "knockdown_coil": "c_dt6_knockdown",
        "reset_events": "raise_dt6",
        "knockdown_events": "ball_will_end, machine_reset_phase_3",
        "max_knockdown_attempts": 3,
        "ignore_switch_ms": 100,
    }
    config["drop_target_banks"] = {
        "bank": {
            "drop_targets": "dt1, dt2, dt3",
            "reset_coil": "c_bank_reset",
            "ignore_switch_ms": "1s",
            "reset_events": {"drop_target_bank_bank_down": "1s", "reset_bank": 0},
        },
    }


@pytest.fixture
def game(tmp_path):
    rig = _rig(tmp_path, _targets)
    yield rig
    rig.stop()


def _target(game, name):
    return game.machine.drop_targets[name]


def _bank(game):
    return game.machine.drop_target_banks["bank"]


def _pulses(game, coil):
    return game.machine.coils[coil].pulses


def _drop(game, *switches):
    for switch in switches:
        game.switch(switch, state="active")


def _resting(game):
    """dt6 down, where it rests, once the tries to knock it down at power on are over; then how
    many times each of its coils fires from here."""
    game.advance(1)
    _drop(game, "s_dt6")
    before = {coil: _pulses(game, coil) for coil in ("c_dt6_reset", "c_dt6_knockdown")}
    return lambda coil: _pulses(game, coil) - before[coil]


def describe_a_drop_target():
    def it_is_down_while_its_switch_is_active(game):
        _drop(game, "s_dt1")
        expect(_target(game, "dt1").is_complete).to_be_true()
        expect(game).to_have_posted("drop_target_dt1_down", times=1)
        game.switch("s_dt1", state="inactive")
        expect(_target(game, "dt1").is_complete).to_be_false()
        expect(game).to_have_posted("drop_target_dt1_up", times=1)

    def it_counts_as_playfield_activity(game, monkeypatch):  # MPF: test_reset_and_playfield_active
        hits = []
        monkeypatch.setattr(game.machine.playfield, "switch_hit", lambda: hits.append(1))
        _drop(game, "s_dt1")
        expect(len(hits)).to_equal(1)

    def it_refuses_a_switch_tagged_playfield_active(tmp_path):
        def tagged(config):
            _targets(config)
            config["switches"]["s_dt1"]["tags"] = "playfield_active"

        with pytest.raises(ConfigError, match="playfield_active"):
            _rig(tmp_path, tagged)

    def describe_resetting():
        def it_pulses_its_reset_coil_when_its_down(game):  # MPF: test_drop_target_reset
            game.post("reset_dt4")
            expect(_pulses(game, "c_dt4_reset")).to_equal(0)   # up: nothing to do
            _drop(game, "s_dt4")
            game.post("reset_dt4")
            expect(_pulses(game, "c_dt4_reset")).to_equal(1)
            expect(_pulses(game, "c_dt4_knockdown")).to_equal(0)

        def it_resets_as_each_ball_starts_by_default(game):
            _drop(game, "s_dt4")
            game.start_game()
            expect(_pulses(game, "c_dt4_reset")).to_equal(1)

        # MPF: test_drop_target_reset_retry_max_attempts
        def it_tries_again_while_its_still_down(game):
            _drop(game, "s_dt5")
            game.machine.drop_targets["dt5"].reset()
            expect(_pulses(game, "c_dt5_reset")).to_equal(1)
            game.advance(0.09)
            expect(_pulses(game, "c_dt5_reset")).to_equal(1)
            game.advance(0.02)
            expect(_pulses(game, "c_dt5_reset")).to_equal(2)
            game.advance(0.1)
            expect(_pulses(game, "c_dt5_reset")).to_equal(3)
            game.advance(0.5)
            expect(_pulses(game, "c_dt5_reset")).to_equal(3)   # max_reset_attempts: 3

        def it_stops_trying_once_its_up(game):  # MPF: test_drop_target_reset_retry_success
            _drop(game, "s_dt5")
            game.machine.drop_targets["dt5"].reset()
            game.switch("s_dt5", state="inactive")
            game.advance(0.5)
            expect(_pulses(game, "c_dt5_reset")).to_equal(1)
            expect(_target(game, "dt5").is_complete).to_be_false()

    def describe_knocking_down():
        def it_pulses_its_knockdown_coil_when_its_up(game):  # MPF: test_knockdown_and_reset
            game.post("knock_knock")
            expect(_pulses(game, "c_dt4_knockdown")).to_equal(1)
            expect(_pulses(game, "c_dt4_reset")).to_equal(0)
            _drop(game, "s_dt4")
            game.post("knock_knock")
            expect(_pulses(game, "c_dt4_knockdown")).to_equal(1)   # down already

        def it_tries_again_while_its_still_up(game):          # max_knockdown_attempts
            fired = _resting(game)
            game.switch("s_dt6", state="inactive")
            game.machine.drop_targets["dt6"].knockdown()
            expect(fired("c_dt6_knockdown")).to_equal(1)

            game.advance(0.11)
            expect(fired("c_dt6_knockdown")).to_equal(2)
            game.advance(0.5)

            expect(fired("c_dt6_knockdown")).to_equal(3)

        def it_stops_trying_once_its_down(game):
            fired = _resting(game)
            game.switch("s_dt6", state="inactive")
            game.machine.drop_targets["dt6"].knockdown()
            _drop(game, "s_dt6")

            game.advance(0.5)

            expect(fired("c_dt6_knockdown")).to_equal(1)
            expect(_target(game, "dt6").is_complete).to_be_true()

        def it_ignores_the_switch_while_the_coil_fires(game):  # MPF: test_drop_target_ignore_ms
            game.post("knock_knock")
            _drop(game, "s_dt4")
            expect(game).not_to_have_posted("drop_target_dt4_down")
            game.advance(0.1)
            # read again after ignore_switch_ms
            expect(game).to_have_posted("drop_target_dt4_down", times=1)

        def it_misses_a_bounce_inside_the_window(game):
            _drop(game, "s_dt4")
            game.post("reset_dt4")
            game.switch("s_dt4", state="inactive")
            game.switch("s_dt4", state="active")
            game.advance(0.2)
            expect(game).not_to_have_posted("drop_target_dt4_up")

    def it_holds_its_reset_coil_on_to_keep_it_up(game):
        game.post("keep_up")
        expect(game.machine.coils["c_dt5_reset"].is_enabled).to_be_true()
        game.post("no_more_keep_up")
        expect(game.machine.coils["c_dt5_reset"].is_enabled).to_be_false()


def describe_a_self_dropping_target():   # dt6: down until the game raises it
    def it_goes_down_at_power_on(game):
        expect(_pulses(game, "c_dt6_knockdown")).to_equal(1)

    def it_comes_up_when_the_game_says_after_being_down_at_power_on(game):
        game.at_power_on("s_dt6")                    # down as the boards first read it

        game.post("raise_dt6")
        game.advance(0.05)

        expect(_target(game, "dt6").is_complete).to_be_true()
        expect(_pulses(game, "c_dt6_reset")).to_equal(1)

    def it_stays_down_as_a_ball_starts(game):
        fired = _resting(game)

        game.start_game()

        expect(fired("c_dt6_reset")).to_equal(0)

    def it_comes_up_when_the_game_says(game):
        fired = _resting(game)

        game.post("raise_dt6")

        expect(fired("c_dt6_reset")).to_equal(1)

    def it_goes_down_as_the_ball_ends(game):
        fired = _resting(game)
        game.start_game()
        game.post("raise_dt6")
        game.advance(0.05)
        game.switch("s_dt6", state="inactive")       # up
        game.advance(0.1)

        game.drain()

        # draining takes a few seconds, and nothing moves a simulated target: all three tries
        expect(fired("c_dt6_knockdown")).to_equal(3)


def describe_a_drop_target_bank():
    def it_is_down_once_all_its_targets_are(game):  # MPF: test_drop_target_bank
        _drop(game, "s_dt1", "s_dt2")
        expect(_bank(game).is_complete).to_be_false()
        expect(_bank(game).down).to_equal(2)
        expect(game).to_have_posted("drop_target_bank_bank_mixed", times=2)
        expect(game.last_posted("drop_target_bank_bank_mixed")["down"]).to_equal(2)
        _drop(game, "s_dt3")
        expect(_bank(game).is_complete).to_be_true()
        expect(game).to_have_posted("drop_target_bank_bank_down", times=1)

    def it_is_down_when_its_targets_are_at_power_on(game):
        game.at_power_on("s_dt1", "s_dt2", "s_dt3")

        expect(_bank(game).is_complete).to_be_true()
        expect(_bank(game).down).to_equal(3)

    def it_resets_on_its_events_with_a_delay(game):
        _drop(game, "s_dt1", "s_dt2", "s_dt3")
        game.advance(0.5)
        expect(_pulses(game, "c_bank_reset")).to_equal(0)
        game.advance(0.5)
        expect(_pulses(game, "c_bank_reset")).to_equal(1)

    def it_doesnt_reset_when_theyre_all_up(game):
        game.post("reset_bank")
        expect(_pulses(game, "c_bank_reset")).to_equal(0)

    # MPF: test_drop_target_bank_ignore_ms
    def it_ignores_its_switches_until_the_reset_settles(game):
        _drop(game, "s_dt1", "s_dt2")
        game.post("reset_bank")
        game.switch("s_dt1", "s_dt2", state="inactive")
        game.advance(0.5)
        expect(game).not_to_have_posted("drop_target_bank_bank_up")
        game.advance(0.5)
        expect(game).to_have_posted("drop_target_bank_bank_up", times=1)
        # the two drops, not the reset
        expect(game).to_have_posted("drop_target_bank_bank_mixed", times=2)

    def it_pulses_each_coil_once(tmp_path):
        def shared(config):
            _targets(config)
            config["drop_target_banks"]["bank"] = {
                "drop_targets": "dt4, dt5",
                "reset_coils": "c_bank_reset",
                "reset_events": "reset_bank",
            }

        rig = _rig(tmp_path, shared)
        try:
            _drop(rig, "s_dt4")
            rig.post("reset_bank")
            expect(_pulses(rig, "c_dt4_reset")).to_equal(1)    # dt4's, it's down
            expect(_pulses(rig, "c_dt5_reset")).to_equal(0)    # dt5's isn't
            expect(_pulses(rig, "c_bank_reset")).to_equal(1)
        finally:
            rig.stop()

    def it_tries_again_while_one_is_still_down(tmp_path):
        def retrying(config):
            _targets(config)
            config["drop_target_banks"]["bank"] |= {"max_reset_attempts": 2}

        rig = _rig(tmp_path, retrying)
        try:
            _drop(rig, "s_dt1")
            rig.post("reset_bank")
            rig.advance(3)
            expect(_pulses(rig, "c_bank_reset")).to_equal(2)   # then it gives up
        finally:
            rig.stop()

    def it_resets_on_complete(tmp_path):
        def on_complete(config):
            _targets(config)
            config["drop_target_banks"]["bank"] |= {
                "reset_events": "reset_bank",
                "reset_on_complete": "2s",
            }

        rig = _rig(tmp_path, on_complete)
        try:
            _drop(rig, "s_dt1", "s_dt2", "s_dt3")
            rig.advance(1.9)
            expect(_pulses(rig, "c_bank_reset")).to_equal(0)
            rig.advance(0.2)
            expect(_pulses(rig, "c_bank_reset")).to_equal(1)
        finally:
            rig.stop()


def describe_ball_search():
    def it_fires_a_targets_coils(game):  # MPF: test_drop_target_ignore_ms_ball_search
        target = _target(game, "dt4")
        expect(target.ball_search(1, 1)).to_be_true()   # up: reset it (it stays up)
        expect(_pulses(game, "c_dt4_reset")).to_equal(1)
        expect(target.ball_search(2, 1)).to_be_true()   # both ways, 100ms apart
        expect(_pulses(game, "c_dt4_knockdown")).to_equal(1)
        game.advance(0.1)
        expect(_pulses(game, "c_dt4_reset")).to_equal(2)

    def it_leaves_out_targets_without_coils(game):
        searchers = {searcher.name for searcher in game.machine.ball_search.searchers}
        expect(searchers >= {"dt4", "dt5", "bank"}).to_be_true()
        expect("dt1" in searchers).to_be_false()

    def it_fires_a_down_target_the_other_way_round(game):
        target = _target(game, "dt4")
        _drop(game, "s_dt4")
        expect(target.ball_search(1, 1)).to_be_true()   # down: knock it down (it stays down)
        expect(_pulses(game, "c_dt4_knockdown")).to_equal(1)
        expect(target.ball_search(2, 1)).to_be_true()   # up, then down again
        expect(_pulses(game, "c_dt4_reset")).to_equal(1)
        game.advance(0.1)
        expect(_pulses(game, "c_dt4_knockdown")).to_equal(2)

    def it_tries_the_other_way_in_phase_three(game):
        target = _target(game, "dt4")
        expect(target.ball_search(3, 1)).to_be_true()   # up: down, then up again
        expect(_pulses(game, "c_dt4_knockdown")).to_equal(1)
        game.advance(0.1)
        expect(_pulses(game, "c_dt4_reset")).to_equal(1)

        game.advance(0.2)                               # past its ignore_switch_ms
        _drop(game, "s_dt4")
        expect(target.ball_search(3, 2)).to_be_true()   # down: up, then down again
        expect(_pulses(game, "c_dt4_reset")).to_equal(2)

    def it_uses_the_one_coil_a_target_has(game):
        target = _target(game, "dt5")                   # a reset coil only
        expect(target.ball_search(3, 1)).to_be_true()   # up: reset it (it stays up)
        game.advance(0.2)
        _drop(game, "s_dt5")
        expect(target.ball_search(3, 2)).to_be_true()   # down: reset it
        expect(_pulses(game, "c_dt5_reset")).to_be_greater_than(1)

    def it_resets_a_bank_thats_down(game):
        _drop(game, "s_dt1")
        expect(_bank(game).ball_search(1, 1)).to_be_true()
        expect(_pulses(game, "c_bank_reset")).to_equal(1)


def describe_config():
    @pytest.mark.parametrize(
        ("change", "message"),
        [
            (lambda c: c["drop_targets"]["dt1"].pop("switch"), "needs a switch"),
            (lambda c: c["drop_targets"]["dt1"].update(color="red"), "unknown setting"),
            (
                lambda c: c["drop_targets"]["dt1"].update(reset_coil_max_wait_ms=100),
                "not supported yet",
            ),
            (lambda c: c["drop_targets"]["dt1"].update(reset_coil="c_nope"), "no coil named"),
            (lambda c: c["drop_targets"]["dt1"].update(playfield="upper"), "one playfield"),
            (
                lambda c: c["drop_target_banks"]["bank"].update(drop_targets="dt1, dt9"),
                "no drop target named dt9",
            ),
            (lambda c: c["drop_target_banks"]["bank"].pop("drop_targets"), "needs drop_targets"),
        ],
    )
    def it_refuses_what_it_cant_use(tmp_path, change, message):
        def broken(config):
            _targets(config)
            change(config)

        with pytest.raises(ConfigError, match=message):
            _rig(tmp_path, broken)

    def it_resets_the_devices_at_power_on(game: GameRig):  # MPF's machine_reset_phase_3
        expect(game).to_have_posted("machine_reset_phase_3", times=1)
