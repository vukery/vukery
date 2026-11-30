"""Maintenance: the switch, lamp and coil tests, from the machine's own buttons, between games."""

import pytest

from tests.helpers import basic_machine
from vukery.testing import GameRig, expect

OFF = (0, 0, 0)
WHITE = (255, 255, 255)


def _lights(config):
    config["lights"] = {"l_one": {"number": 0}, "l_two": {"number": 1}, "l_three": {"number": 2}}


@pytest.fixture
def game(tmp_path):
    rig = GameRig(basic_machine(tmp_path, example="display", edit=_lights))
    yield rig
    rig.stop()


def _enter(game):
    game.switch("s_left_flipper", "s_right_flipper", state="active")   # both flippers first
    game.switch("s_start", state="active")                             # then start
    game.advance(2)
    game.switch("s_start", "s_left_flipper", "s_right_flipper", state="inactive")


def _both_flippers(game):
    game.switch("s_left_flipper", "s_right_flipper", state="active")
    game.switch("s_left_flipper", "s_right_flipper", state="inactive")


def _pick(game, item):
    for _ in range(item):
        game.switch("s_right_flipper")
    game.switch("s_start")


def describe_getting_in():
    def it_opens_with_both_flippers_then_start_held(game):
        _enter(game)
        expect(game.mode("maintenance")).to_be_running()
        expect(game).to_have_posted("service_mode_entered")
        expect(game.game).to_be_none()                              # start didn't start a game
        expect(game.screen()).to_equal(["MAINTENANCE", "SWITCH TEST", "1/3"])

    def it_needs_the_whole_hold(game):
        game.switch("s_left_flipper", "s_right_flipper", state="active")
        game.switch("s_start", state="active")
        game.advance(1)
        game.switch("s_start", state="inactive")
        game.advance(2)
        expect(game.mode("maintenance")).to_be_stopped()

    def it_leaves_start_alone_otherwise(game):
        game.switch("s_left_flipper", state="active")              # one flipper is fine
        game.switch("s_start")
        expect(game.game).not_to_be_none()

    def it_stays_shut_during_a_game(game):
        game.start_game()
        _enter(game)
        expect(game.mode("maintenance")).to_be_stopped()

    def it_opens_with_a_service_button_too(tmp_path):
        def edit(config):
            config["switches"]["s_service_enter"] = {"number": "40", "tags": "service_enter"}

        game = GameRig(basic_machine(tmp_path, edit=edit))
        try:
            game.switch("s_service_enter")
            expect(game.mode("maintenance")).to_be_running()
        finally:
            game.stop()

    def it_is_off_wherever_its_turned_off(tmp_path):
        def edit(config):
            config["maintenance"] = {"enabled": False}

        game = GameRig(basic_machine(tmp_path, edit=edit))
        try:
            expect(list(game.machine.modes.modes)).not_to_contain("maintenance")
        finally:
            game.stop()


def describe_getting_around():
    def it_moves_with_the_flippers_and_backs_out_with_both(game):
        _enter(game)
        game.switch("s_right_flipper")
        expect(game.screen()[1:]).to_equal(["LAMP TEST", "2/3"])
        game.switch("s_left_flipper")
        game.switch("s_left_flipper")
        expect(game.screen()[1:]).to_equal(["COIL TEST", "3/3"])
        _pick(game, 0)
        expect(game.screen()[0]).to_equal("COIL TEST")
        _both_flippers(game)                                          # back to the menu
        expect(game.screen()[0]).to_equal("MAINTENANCE")
        _both_flippers(game)                                          # and out
        expect(game.mode("maintenance")).to_be_stopped()
        expect(game).to_have_posted("service_mode_exited")

    def it_lets_a_game_start_again_once_its_left(game):
        _enter(game)
        _both_flippers(game)
        game.switch("s_start")
        expect(game.game).not_to_be_none()


def describe_the_switch_test():
    TROUGH = ["s_trough1", "s_trough2", "s_trough3"]   # balls sit on them the whole time

    def _slots(game):
        values = game.display.values["maintenance"]
        return [values[f"switch_{i}"] for i in range(1, 11)]

    def _lit(game, slot):
        values = game.display.values["maintenance"]
        return (values[f"switch_{slot}_background"], values[f"switch_{slot}_color"])

    def _test(game):
        _enter(game)
        _pick(game, 0)

    def it_starts_with_the_switches_already_active(game):
        _test(game)
        expect(_slots(game)[:4]).to_equal([*TROUGH, ""])
        expect(_lit(game, 1)).to_equal(("00c000", "000000"))   # active: green, black text
        expect(_lit(game, 4)).to_equal(("000000", "ffffff"))

    def it_gives_a_switch_the_next_empty_slot_and_keeps_it_there(game):
        _test(game)
        game.switch("s_target", state="active")
        expect(_slots(game)[3]).to_equal("s_target")
        expect(_lit(game, 4)).to_equal(("00c000", "000000"))
        game.switch("s_target", state="inactive")
        expect(_slots(game)[3]).to_equal("s_target")             # it stays, no longer green
        expect(_lit(game, 4)).to_equal(("000000", "ffffff"))
        game.switch("s_left_sling")
        game.switch("s_target")                                  # hit again: same slot
        expect(_slots(game)[3:5]).to_equal(["s_target", "s_left_sling"])

    def it_draws_the_grid_with_borders_and_colors(game):
        from vukery.mc.state import DrawRect

        _test(game)
        rects = [d for d in game.display.draws("main") if isinstance(d, DrawRect)]
        expect([r.color for r in rects].count("808080")).to_equal(10)     # each slot's border
        expect([r.color for r in rects].count("00c000")).to_equal(3)      # the trough's, active

    def it_reuses_the_oldest_inactive_slot_once_the_grid_is_full(tmp_path):
        def edit(config):
            config["switches"] |= {f"s_extra_{i}": {"number": str(50 + i)} for i in range(9)}

        game = GameRig(basic_machine(tmp_path, example="display", edit=edit))
        try:
            _test(game)
            for i in range(7):
                game.switch(f"s_extra_{i}")                     # the trough's 3, then 7 more: full
            expect(_slots(game)[3]).to_equal("s_extra_0")
            game.switch("s_extra_7")
            slots = _slots(game)
            expect(slots[:3]).to_equal(TROUGH)                      # still active: they stay
            expect(slots[3]).to_equal("s_extra_7")                  # in the place of the oldest open one
            game.switch("s_extra_8")
            expect(_slots(game)[4]).to_equal("s_extra_8")
        finally:
            game.stop()

    def it_counts_active_switches_it_has_no_room_for(tmp_path):
        def edit(config):
            config["switches"] |= {f"s_extra_{i}": {"number": str(50 + i)} for i in range(8)}

        game = GameRig(basic_machine(tmp_path, example="display", edit=edit))
        try:
            _test(game)
            for i in range(8):
                game.switch(f"s_extra_{i}", state="active")     # 11 closed at once
            expect(game.screen()[-1]).to_equal("+1 MORE ACTIVE")
        finally:
            game.stop()


def describe_the_lamp_test():
    def _color(game, light):
        return game.machine.lights[light].current_color()

    def it_lights_one_at_a_time_and_steps_with_the_flippers(game):
        _enter(game)
        _pick(game, 1)
        expect(game.screen()[1:]).to_equal(["l_one", "1/3"])
        expect((_color(game, "l_one"), _color(game, "l_two"))).to_equal((WHITE, OFF))
        game.switch("s_right_flipper")
        expect((_color(game, "l_one"), _color(game, "l_two"))).to_equal((OFF, WHITE))

    def it_runs_through_them_by_itself_from_start(game):
        _enter(game)
        _pick(game, 1)
        game.switch("s_start")
        game.advance(1)
        expect(game.screen()[1]).to_equal("l_two")
        game.advance(1)
        expect(game.screen()[1:]).to_equal(["l_three", "3/3"])            # once through, then it stops
        game.advance(1)
        expect(game.screen()[1]).to_equal("l_three")

    def it_gives_the_lights_back_when_its_done(game):
        game.machine.lights["l_two"].color("ff0000")   # an attract show's, say
        _enter(game)
        _pick(game, 1)
        expect(_color(game, "l_two")).to_equal(OFF)
        _both_flippers(game)
        expect(_color(game, "l_two")).to_equal((255, 0, 0))


def describe_the_coil_test():
    def it_pulses_the_coil_it_shows(game):
        _enter(game)
        _pick(game, 2)
        expect(game.screen()[1]).to_equal("c_trough_eject")
        game.switch("s_right_flipper")
        expect(game.screen()[1]).to_equal("c_left_flipper")
        game.switch("s_start")
        expect(game.machine.coils["c_left_flipper"].pulses).to_equal(1)


def describe_the_coil_test_and_hold_coils():
    def it_leaves_out_a_flippers_hold_coil(tmp_path):
        def edit(config):
            config["coils"]["c_left_hold"] = {"number": "20", "allow_enable": True}
            config["flippers"]["left_flipper"]["hold_coil"] = "c_left_hold"

        game = GameRig(basic_machine(tmp_path, example="display", edit=edit))
        try:
            _enter(game)
            _pick(game, 2)
            seen = set()
            for _ in range(len(game.machine.coils)):
                seen.add(game.screen()[1])
                game.switch("s_right_flipper")
            expect(seen).not_to_contain("c_left_hold")
            expect(seen).to_contain("c_left_flipper")
        finally:
            game.stop()


def describe_free_play():
    def it_is_a_setting_every_machine_has(game):
        expect(game.machine.settings.get("free_play")).to_equal(1)
        expect(game.machine.settings.label("free_play")).to_equal("On")


def describe_its_default():
    @pytest.mark.parametrize(("env", "on"), [("production", True), ("test", True), ("development", False)])
    def it_is_on_in_production_and_test_and_off_in_development(tmp_path, env, on):
        from vukery.core.config import load_game_config
        from vukery.core.machine import Machine

        folder = basic_machine(tmp_path)
        machine = Machine(load_game_config(folder, "test"))
        try:
            machine.environment = env   # only the default's choice is under test: no hardware is opened
            expect(machine.maintenance_enabled).to_equal(on)
        finally:
            machine.loop.close()

    def it_is_written_out_in_a_new_machines_production_config(tmp_path):
        import yaml

        from vukery.generator import create_machine

        create_machine(tmp_path / "combat")
        text = (tmp_path / "combat" / "config" / "environments" / "production.yaml").read_text()
        expect(yaml.safe_load(text)["maintenance"]).to_equal({"enabled": True})
        expect(text).to_contain("unattended without service switches")


def describe_maintenance_and_the_balls():   # seen on COMBAT: a trough that ejects to a plunger lane
    def _machine(tmp_path, plunger_lane=True):
        from tests.devices.test_ball_devices import _plunger_lane

        def edit(config):
            config["playfields"] = {"playfield": {"enable_ball_search": True}}
            config["switches"]["s_target"]["tags"] = "playfield_active"
            if plunger_lane:
                _plunger_lane(config)

        return GameRig(basic_machine(tmp_path, example="display", edit=edit))

    def _eject_from_the_trough(game):
        _enter(game)
        _pick(game, 2)                                         # the coil test: c_trough_eject first
        game.switch("s_start")
        game.advance(2)

    def it_doesnt_search_for_balls_while_its_open(tmp_path):
        game = _machine(tmp_path, plunger_lane=False)       # the ball goes straight to the playfield
        try:
            _eject_from_the_trough(game)
            game.advance(60)
            expect(game).not_to_have_posted("ball_search_started")
        finally:
            game.stop()

    def it_ejects_through_the_device_so_the_ball_is_expected(tmp_path):
        game = _machine(tmp_path)
        try:
            _eject_from_the_trough(game)
            expect(game.machine.ball_devices["bd_shooter_lane"].balls).to_equal(1)
            expect(game).not_to_have_posted("balldevice_bd_trough_ball_missing")
            _both_flippers(game)
            _both_flippers(game)                               # out
            game.switch("s_shooter_lane", state="inactive")   # plunged
            game.advance(1)
            game.switch("s_target")
            game.switch("s_trough1", state="active")          # it drains home
            game.advance(2)
            expect(game.machine.playfield.balls).to_equal(0)  # no ball left on the books
            game.advance(60)
            expect(game).not_to_have_posted("ball_search_started")
            game.switch("s_start")
            expect(game.game).not_to_be_none()
        finally:
            game.stop()
