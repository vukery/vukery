"""Maintenance: the menu, the switch, coil and light tests, adjustments and audits, from the
machine's own buttons, between games."""

import pytest
import yaml

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.core.update import Update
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


TESTS, ADJUSTMENTS, STRENGTH, AUDITS = 0, 1, 2, 3       # their places in the menu, from 0


def _to(game, line):
    """Step through a page (right flipper) to a line."""
    for _ in range(100):
        if game.screen()[1] == line:
            return
        game.switch("s_right_flipper")
    raise AssertionError(f"no line {line!r} on {game.screen()[0]}")
SWITCHES, COILS, LIGHTS = 0, 1, 2          # and in the tests' menu


def _test(game, test):
    _enter(game)
    _pick(game, TESTS)
    _pick(game, test)


def _cells(game):
    """The test's grid, as shown: each cell's name, number, background and text color."""
    values = game.display.values["maintenance"]
    cells = []
    mode = game.machine.modes["maintenance"]
    for i in range(1, mode.cells(mode.page) + 1):
        cell = f"cell_{i}"
        if values[cell]:
            looks = (values[f"{cell}_background"], values[f"{cell}_color"])
            cells.append((values[cell], values[f"{cell}_number"], looks))
    return cells


def _cell(game, name):
    return next(cell for cell in _cells(game) if cell[0] == name)


def describe_getting_in():
    def it_opens_with_both_flippers_then_start_held(game):
        _enter(game)
        expect(game.mode("maintenance")).to_be_running()
        expect(game).to_have_posted("service_mode_entered")
        expect(game.game).to_be_none()                              # start didn't start a game
        expect(game.screen()).to_equal(["MAINTENANCE", "TESTS", "1/4", ""])

    def it_needs_the_whole_hold(game):
        game.switch("s_left_flipper", "s_right_flipper", state="active")
        game.switch("s_start", state="active")
        game.advance(1)
        game.switch("s_start", state="inactive")
        game.advance(2)
        expect(game.mode("maintenance")).to_be_stopped()

    def it_opens_with_start_down_first_too(game):
        game.switch("s_start", state="active")                     # on separate boards, a few
        game.switch("s_left_flipper", "s_right_flipper", state="active")   # ms apart either way
        game.advance(2)
        expect(game.mode("maintenance")).to_be_running()

        game.switch("s_start", "s_left_flipper", "s_right_flipper", state="inactive")
        expect(game.game).to_be_none()

    def it_starts_no_game_when_given_up_on(game):
        game.switch("s_left_flipper", "s_right_flipper", state="active")
        game.switch("s_start", state="active")
        game.advance(1)
        game.switch("s_left_flipper", "s_right_flipper", state="inactive")
        game.switch("s_start", state="inactive")
        game.advance(2)
        expect(game.mode("maintenance")).to_be_stopped()
        expect(game.game).to_be_none()

    def it_leaves_start_alone_otherwise(game):
        game.switch("s_left_flipper", state="active")              # one flipper is fine
        game.switch("s_start")
        expect(game.game).not_to_be_none()

    def it_holds_attract_back_until_its_closed(game):
        _enter(game)
        expect(game.mode("attract")).to_be_stopped()

        _both_flippers(game)                                      # out, from the menu
        expect(game.mode("attract")).to_be_running()

    def context_during_a_game():
        def it_ends_the_game_where_it_is(game):
            game.start_game()
            game.switch("s_target")

            _enter(game)

            expect(game.mode("maintenance")).to_be_running()
            expect(game.game).to_be_none()
            expect(game).to_have_posted("game_ended", times=1)
            expect(game).not_to_have_posted("ball_ending")       # no bonus, high scores or match

        def it_keeps_the_game_until_its_modes_have_stopped(game):
            game.start_game()
            had_game = []
            game.machine.events.add_handler(
                "mode_base_stopped",
                lambda **_: had_game.append(game.machine.game is not None),
            )

            _enter(game)

            expect(had_game).to_equal([True])           # what hears it stop still has the game
            expect(game.game).to_be_none()
            expect(game).to_have_posted("game_ended", times=1)

        def it_starts_no_attract_under_it(game):
            game.start_game()

            _enter(game)

            expect(game.mode("attract")).to_be_stopped()
            expect(game).to_have_posted("mode_attract_started", times=1)    # as the machine began

        def it_turns_the_flippers_off(game):
            game.start_game()

            _enter(game)

            expect(game.machine.flippers["left_flipper"].is_enabled).to_be_false()

        def it_adds_no_player_on_the_way_in(game):
            game.start_game()

            _enter(game)

            expect(game).to_have_posted("player_will_add", times=1)     # only the first

        def it_starts_a_new_game_once_its_left(game):
            game.start_game()
            _enter(game)
            _both_flippers(game)                                  # out, from the menu
            game.drain()                                          # its ball comes home

            game.start_game()

            expect(game.game).not_to_be_none()
            expect(game.game.player.ball).to_equal(1)

    def it_opens_with_a_service_button_too(tmp_path):
        def edit(config):
            config["switches"]["s_service_enter"] = {"number": "40", "tags": "service_enter"}

        game = GameRig(basic_machine(tmp_path, edit=edit))
        try:
            game.switch("s_service_enter")
            expect(game.mode("maintenance")).to_be_running()
        finally:
            game.stop()

    def it_moves_with_the_service_buttons(tmp_path):
        def edit(config):
            for n, button in enumerate(("enter", "up", "down", "esc")):
                tag = f"service_{button}"
                config["switches"][f"s_{tag}"] = {"number": str(40 + n), "tags": tag}

        game = GameRig(basic_machine(tmp_path, edit=edit))
        mode = game.machine.modes["maintenance"]
        try:
            game.switch("s_service_enter")
            game.switch("s_service_up")
            expect(mode.index["menu"]).to_equal(1)
            game.switch("s_service_down")
            game.switch("s_service_enter")            # the tests
            expect(mode.page).to_equal("tests")
            game.switch("s_service_esc")
            expect(mode.page).to_equal("menu")
        finally:
            game.stop()

    def it_is_off_wherever_its_turned_off(tmp_path):
        def edit(config):
            config["maintenance"] = {"is_enabled": False}
            config["switches"]["s_service_enter"] = {"number": "40", "tags": "service_enter"}

        game = GameRig(basic_machine(tmp_path, edit=edit))
        try:
            expect(list(game.machine.modes.modes)).not_to_contain("maintenance")
            game.switch("s_service_enter")
            _enter(game)                                  # the combo: start just starts a game
            expect(game).not_to_have_posted("service_mode_entered")
        finally:
            game.stop()


def describe_getting_around():
    def it_moves_with_the_flippers_and_backs_out_with_both(game):
        _enter(game)
        expect(game.screen()).to_equal(["MAINTENANCE", "TESTS", "1/4", ""])
        game.switch("s_right_flipper")
        expect(game.screen()[1:3]).to_equal(["ADJUSTMENTS", "2/4"])
        game.switch("s_left_flipper")
        game.switch("s_left_flipper")                                 # wraps around to the last
        expect(game.screen()[1:3]).to_equal(["AUDITS", "4/4"])
        game.switch("s_right_flipper")
        _pick(game, 0)                                                # TESTS
        expect(game.screen()[:3]).to_equal(["TESTS", "SWITCHES", "1/3"])
        _pick(game, 2)
        expect(game.screen()[0]).to_equal("LIGHTS")
        _both_flippers(game)                                          # back to the tests
        expect(game.screen()[:2]).to_equal(["TESTS", "LIGHTS"])
        _both_flippers(game)                                          # back to the menu
        expect(game.screen()[:2]).to_equal(["MAINTENANCE", "TESTS"])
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

    def it_shows_every_switch_with_where_its_wired(game):
        _test(game, SWITCHES)
        names = [cell[0] for cell in _cells(game)]
        expect(names).to_equal(list(game.machine.switches.switches))
        expect(_cell(game, "s_target")[1]).to_equal(game.machine.switches["s_target"].config.number)

    def it_is_white_while_open_and_green_while_closed(game):
        _test(game, SWITCHES)
        expect(_cell(game, "s_trough1")[2]).to_equal(("00c000", "000000"))
        expect(_cell(game, "s_target")[2]).to_equal(("ffffff", "000000"))
        game.switch("s_target", state="active")
        expect(_cell(game, "s_target")[2]).to_equal(("00c000", "000000"))
        game.switch("s_target", state="inactive")
        expect(_cell(game, "s_target")[2]).to_equal(("ffffff", "000000"))

    def it_is_red_when_its_missing(tmp_path):
        game = GameRig(basic_machine(tmp_path, example="display", edit=_with_auditor))
        try:
            game.start_game()
            game.switch("s_target")
            for _ in range(3):
                game.drain()                               # a game without s_left_sling
            _test(game, SWITCHES)
            expect(_cell(game, "s_left_sling")[2]).to_equal(("c00000", "ffffff"))
            expect(_cell(game, "s_target")[2]).to_equal(("ffffff", "000000"))
        finally:
            game.stop()

    def it_draws_the_cells_with_borders(game):
        from vukery.mc.state import DrawRect

        _test(game, SWITCHES)
        rects = [d for d in game.display.draws("main") if isinstance(d, DrawRect)]
        borders = [r.color for r in rects].count("808080")
        expect(borders).to_equal(len(game.machine.switches.switches))   # empty cells have none
        expect([r.color for r in rects].count("00c000")).to_equal(len(TROUGH))
        expect(game.screen()).to_contain(_cell(game, "s_target")[1])   # the number, drawn

    def it_turns_the_pages_with_the_flippers(tmp_path):
        def edit(config):
            config["switches"] |= {f"s_extra_{i}": {"number": str(50 + i)} for i in range(40)}
            config["maintenance"] = {"columns": 4, "rows": 9}   # 36 a page

        game = GameRig(basic_machine(tmp_path, example="display", edit=edit))
        try:
            _test(game, SWITCHES)
            expect(game.screen()[1]).to_equal("PAGE 1/2")
            expect(len(_cells(game))).to_equal(36)
            game.switch("s_right_flipper")
            expect(game.screen()[1]).to_equal("PAGE 2/2")
            expect(_cells(game)[-1][0]).to_equal("s_extra_39")
            game.switch("s_right_flipper")                 # around to the first
            expect(game.screen()[1]).to_equal("PAGE 1/2")
        finally:
            game.stop()


def describe_the_grids_size():
    def _grids(tmp_path, width, height, switches=0, maintenance=None):
        def edit(config):
            _lights(config)                                               # 3 lights
            config["displays"]["main"] |= {"width": width, "height": height}
            config["switches"] |= {f"s_x{i}": {"number": str(50 + i)} for i in range(switches)}
            if maintenance:
                config["maintenance"] = maintenance

        folder = tmp_path / f"{width}x{height}"
        folder.mkdir()
        game = GameRig(basic_machine(folder, example="display", edit=edit))
        try:
            return game.machine.modes["maintenance"].grids
        finally:
            game.stop()

    def it_makes_the_cells_as_big_as_fit_them_all_on_a_page(tmp_path):
        grids = _grids(tmp_path, 1920, 720, switches=26)                  # 36 switches, 3 lights
        expect(grids["switches"]).to_equal((4, 9))
        expect(grids["lights"]).to_equal((2, 5))                          # big cells, one page
        expect(grids["coils"]).to_equal((2, 5))

    def it_holds_more_on_a_bigger_display(tmp_path):
        grids = _grids(tmp_path, 1920, 1080, switches=60)                 # 70 switches
        expect(grids["switches"]).to_equal((4, 14))                       # 56 a page
        expect(_grids(tmp_path, 1920, 720, switches=60)["switches"]).to_equal((4, 9))

    def it_never_goes_below_one_cell(tmp_path):
        expect(_grids(tmp_path, 128, 32, switches=10)["switches"]).to_equal((1, 1))

    def it_takes_columns_and_rows_from_the_config(tmp_path):
        grids = _grids(tmp_path, 1920, 720, maintenance={"columns": 6, "rows": 12})
        expect(set(grids.values())).to_equal({(6, 12)})

    def it_refuses_a_size_that_isnt_a_whole_number_above_0(tmp_path):
        from vukery.core.errors import ConfigError

        with pytest.raises(ConfigError, match="whole numbers above 0"):
            _grids(tmp_path, 1920, 720, maintenance={"rows": 0})


def describe_the_light_test():
    def _color(game, light):
        return game.machine.lights[light].current_color()

    def it_blinks_the_light_the_flippers_are_on(game):
        _test(game, LIGHTS)
        expect(_cell(game, "l_one")).to_equal(("l_one", "0", ("ffcc00", "000000")))   # picked
        expect(_cell(game, "l_three")[2]).to_equal(("202020", "ffffff"))
        expect((_color(game, "l_one"), _color(game, "l_three"))).to_equal((WHITE, OFF))
        game.advance(0.25)
        expect(_color(game, "l_one")).to_equal(OFF)                  # blinking
        game.advance(0.25)
        expect(_color(game, "l_one")).to_equal(WHITE)
        game.switch("s_right_flipper")                               # the next by name
        expect(_cell(game, "l_three")[2]).to_equal(("ffcc00", "000000"))
        expect(game.screen()[-1]).to_start_with("l_three")
        expect(_color(game, "l_one")).to_equal(OFF)

    def it_lists_them_by_name_with_numbers_counted(tmp_path):
        def by_board(config):
            config["lights"] = {
                "l_ball10": {"number": 0},
                "l_apron": {"number": 1},
                "l_ball2": {"number": 2},
            }

        game = GameRig(basic_machine(tmp_path, example="display", edit=by_board))
        try:
            names = game.mode("maintenance")._things("lights")
            expect(names).to_equal(["l_apron", "l_ball2", "l_ball10"])
        finally:
            game.stop()

    def it_numbers_a_light_by_its_channels_or_says_its_not_wired(tmp_path):
        def wiring(config):
            channels = {"red": {"number": "4"}, "green": {"number": "5"}, "blue": {"number": "6"}}
            config["lights"] = {
                "l_rgb": {"channels": channels},
                "l_later": {"is_wired": False},
            }

        game = GameRig(basic_machine(tmp_path, example="display", edit=wiring))
        try:
            _test(game, LIGHTS)
            expect(_cell(game, "l_rgb")[1]).to_equal("4 5 6")
            expect(_cell(game, "l_later")[1]).to_equal("NOT WIRED")
        finally:
            game.stop()

    def it_says_none_without_lights(tmp_path):
        def no_lights(config):
            config.pop("lights", None)

        game = GameRig(basic_machine(tmp_path, example="display", edit=no_lights))
        try:
            _test(game, LIGHTS)
            game.switch("s_right_flipper")                  # nothing to move to
            expect(game.screen()[-1]).to_equal("NONE")
        finally:
            game.stop()

    def it_turns_them_all_on_with_start(game):
        _test(game, LIGHTS)
        game.switch("s_start")
        expect([_color(game, name) for name in ("l_one", "l_two", "l_three")]).to_equal([WHITE] * 3)
        game.advance(1)
        expect(_color(game, "l_one")).to_equal(WHITE)                # no blinking now
        expect(game.screen()[-1]).to_start_with("ALL ON")
        game.switch("s_start")                                       # one at a time again
        expect(_color(game, "l_two")).to_equal(OFF)

    def it_gives_the_lights_back_when_its_done(game):
        game.machine.lights["l_two"].color("ff0000")   # an attract show's, say
        _test(game, LIGHTS)
        expect(_color(game, "l_two")).to_equal(OFF)
        _both_flippers(game)
        expect(_color(game, "l_two")).to_equal((255, 0, 0))


def describe_the_coil_test():
    def it_pulses_it_with_start(game):
        _test(game, COILS)
        game.switch("s_start")
        expect(game.coils("c_trough_eject")).to_have_pulsed(times=1)

    def it_pulses_the_coil_the_flippers_are_on(game):
        _test(game, COILS)
        first = _cells(game)[0]
        expect(first[0]).to_equal("c_trough_eject")
        expect(first[1]).to_equal(game.machine.coils["c_trough_eject"].config.number)
        expect(first[2]).to_equal(("ffcc00", "000000"))
        game.switch("s_right_flipper")
        expect(_cell(game, "c_left_flipper")[2]).to_equal(("ffcc00", "000000"))
        game.switch("s_start")
        expect(game.machine.coils["c_left_flipper"].pulses).to_equal(1)


def describe_the_coil_test_and_hold_coils():
    def it_leaves_out_a_flippers_hold_coil(tmp_path):
        def edit(config):
            config["coils"]["c_left_hold"] = {"number": "20", "can_enable": True}
            config["flippers"]["left_flipper"]["hold_coil"] = "c_left_hold"

        game = GameRig(basic_machine(tmp_path, example="display", edit=edit))
        try:
            _test(game, COILS)
            seen = {cell[0] for cell in _cells(game)}
            expect(seen).not_to_contain("c_left_hold")
            expect(seen).to_contain("c_left_flipper")
        finally:
            game.stop()


def describe_free_play():
    def it_is_a_setting_every_machine_has(game):
        expect(game.machine.settings.get("free_play")).to_equal(1)
        expect(game.machine.settings.label("free_play")).to_equal("On")


def describe_its_default():
    @pytest.mark.parametrize(
        ("env", "on"),
        [("production", True), ("test", True), ("development", False)],
    )
    def it_is_on_in_production_and_test_and_off_in_development(tmp_path, env, on):
        from vukery.core.config import load_game_config
        from vukery.core.machine import Machine

        folder = basic_machine(tmp_path)
        machine = Machine(load_game_config(folder, "test"))
        try:
            # only the default's choice is under test: no hardware is opened
            machine.environment = env
            expect(machine.is_maintenance_enabled).to_equal(on)
        finally:
            machine.loop.close()

    def it_is_written_out_in_a_new_machines_production_config(tmp_path):
        import yaml

        from vukery.generator import create_machine

        create_machine(tmp_path / "combat")
        text = (tmp_path / "combat" / "config" / "environments" / "production.yaml").read_text()
        expect(yaml.safe_load(text)["maintenance"]).to_equal({"is_enabled": True})
        expect(text).to_contain("unattended without service switches")


def describe_maintenance_and_the_balls():   # seen on COMBAT: a trough that ejects to a plunger lane
    def _machine(tmp_path, plunger_lane=True):
        from tests.devices.test_ball_devices import _plunger_lane

        def edit(config):
            config["playfields"] = {"playfield": {"is_ball_search_enabled": True}}
            config["switches"]["s_target"]["tags"] = "playfield_active"
            if plunger_lane:
                _plunger_lane(config)

        return GameRig(basic_machine(tmp_path, example="display", edit=edit))

    def _eject_from_the_trough(game):
        _test(game, COILS)                                     # c_trough_eject first
        game.switch("s_start")
        game.advance(2)

    def it_doesnt_search_for_balls_while_its_open(tmp_path):
        # the ball goes straight to the playfield
        game = _machine(tmp_path, plunger_lane=False)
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
            for _ in range(3):
                _both_flippers(game)                           # to the tests, the menu, out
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


def describe_the_adjustments_page():
    def it_shows_each_setting_and_its_value(game):
        _enter(game)
        _pick(game, ADJUSTMENTS)
        expect(game.screen()).to_equal(["ADJUSTMENTS", "VOLUME", "20", "1/4"])
        game.switch("s_right_flipper")
        expect(game.screen()).to_equal(["ADJUSTMENTS", "BALLS PER GAME", "3", "2/4"])
        game.switch("s_right_flipper")
        expect(game.screen()).to_equal(["ADJUSTMENTS", "FREE PLAY", "ON", "3/4"])

    def it_changes_a_setting_and_keeps_it(game):
        _enter(game)
        _pick(game, ADJUSTMENTS)
        _to(game, "FREE PLAY")
        game.switch("s_start")                              # change it
        game.switch("s_right_flipper")                      # On → Off
        expect(game.screen()).to_equal(["ADJUSTMENTS", "FREE PLAY", "OFF", "3/4  START SAVES"])
        expect(game.machine.settings.get("free_play")).to_equal(1)   # not yet
        game.switch("s_start")                              # saved
        expect(game.machine.settings.get("free_play")).to_equal(0)
        expect(game.screen()[2:]).to_equal(["OFF", "3/4"])
        game.advance(1)
        expect(game.machine.variables.get("free_play")).to_equal(0)  # a machine variable: kept

    def it_leaves_a_setting_as_it_was_on_back(game):
        _enter(game)
        _pick(game, ADJUSTMENTS)
        _to(game, "FREE PLAY")
        game.switch("s_start")
        game.switch("s_left_flipper")
        _both_flippers(game)                                # back out of the change
        expect(game.machine.settings.get("free_play")).to_equal(1)
        expect(game.screen()[2]).to_equal("ON")
        _both_flippers(game)                                # back to the menu
        expect(game.screen()[1]).to_equal("ADJUSTMENTS")

    def it_plays_the_operators_balls_per_game(game):
        game.machine.settings.set("balls_per_game", 1)
        game.start_game()
        game.drain()
        expect(game.machine.game).to_be_none()

    def it_resets_the_settings_on_start_twice(game):
        game.machine.settings.set("free_play", 0)
        game.machine.settings.set("volume", 0.5)
        _enter(game)
        _pick(game, ADJUSTMENTS)
        _to(game, "RESET SETTINGS")
        game.switch("s_start")
        expect(game.screen()[2]).to_equal("START AGAIN TO RESET")
        expect(game.machine.settings.get("free_play")).to_equal(0)   # not yet
        game.switch("s_start")
        expect(game.machine.settings.get("free_play")).to_equal(1)
        expect(game.machine.settings.get("volume")).to_equal(1.0)
        expect(game.screen()[2]).to_equal("START RESETS")

    def it_leaves_a_reset_undone_on_a_move(game):
        game.machine.settings.set("free_play", 0)
        _enter(game)
        _pick(game, ADJUSTMENTS)
        _to(game, "RESET SETTINGS")
        game.switch("s_start")
        game.switch("s_left_flipper")                       # moved away: no
        game.switch("s_right_flipper")
        game.switch("s_start")
        expect(game.machine.settings.get("free_play")).to_equal(0)

    def it_lists_the_settings_built_in_modes_add(tmp_path):
        def edit(config):
            _lights(config)
            config["modes"] = ["match", "replay"]

        game = GameRig(basic_machine(tmp_path, example="display", edit=edit))
        try:
            _enter(game)
            _pick(game, ADJUSTMENTS)
            _to(game, "MATCH PERCENTAGE")
            expect(game.screen()[1:4]).to_equal(["MATCH PERCENTAGE", "10%", "4/6"])
            game.switch("s_right_flipper")
            expect(game.screen()[1:3]).to_equal(["REPLAY AUTO PERCENTAGE", "10%"])
        finally:
            game.stop()


def describe_the_volume():
    @pytest.fixture
    def game(game):
        # what a media controller is told
        game.messages = []
        game.machine.media.attach(game.messages.append)
        return game

    def _volumes(game):
        return [m["volume"] for m in game.messages if m.get("type") == "volume"]

    def it_is_full_until_an_operator_turns_it_down(game):
        expect(game.machine.settings.label("volume")).to_equal("20")
        expect(game.messages[0]["volume"]).to_equal(1.0)    # the welcome

    def it_plays_everything_at_the_choice_while_its_chosen(game):
        _enter(game)
        _pick(game, ADJUSTMENTS)
        game.switch("s_start")                              # change it
        game.switch("s_left_flipper", times=5)              # 20 → 15
        expect(game.screen()[2:]).to_equal(["15", "1/4  START SAVES"])
        expect(_volumes(game)[-1]).to_equal(0.75)
        expect(game.machine.settings.get("volume")).to_equal(1.0)    # not yet

    def it_keeps_the_choice_once_saved(game):
        _enter(game)
        _pick(game, ADJUSTMENTS)
        game.switch("s_start")
        game.switch("s_left_flipper", times=4)
        game.switch("s_start")                              # saved
        expect(game.machine.settings.get("volume")).to_equal(0.8)
        game.advance(1)
        expect(game.machine.variables.get("master_volume")).to_equal(0.8)   # MPF's name
        _both_flippers(game)
        _both_flippers(game)                                # out of maintenance
        expect(_volumes(game)[-1]).to_equal(0.8)
        expect(game.machine.media.welcome()["volume"]).to_equal(0.8)

    def it_goes_back_to_the_setting_on_back(game):
        _enter(game)
        _pick(game, ADJUSTMENTS)
        game.switch("s_start")
        game.switch("s_left_flipper", times=10)
        _both_flippers(game)                                # back out of the change
        expect(_volumes(game)[-1]).to_equal(1.0)
        expect(game.machine.settings.get("volume")).to_equal(1.0)


def _with_auditor(config):
    _lights(config)
    config["auditor"] = {
        "events": ["ball_started"],
        "player": ["score"],
        "missing_switch_min_games": 1,
    }


def describe_the_audits_page():
    def it_shows_only_the_totals_with_the_auditor_off(tmp_path):
        def edit(config):
            _lights(config)
            config["auditor"] = {"is_enabled": False}

        game = GameRig(basic_machine(tmp_path, example="display", edit=edit))
        try:
            _totals(game)
        finally:
            game.stop()

    def it_counts_the_games_mpf_played_but_averages_only_the_timed_ones(tmp_path):
        data = tmp_path / "data"
        data.mkdir()
        (data / "audits.yaml").write_text("events:\n  game_ended: 1080\n")
        game = GameRig(basic_machine(tmp_path, example="display", edit=_lights), data_dir=data)
        try:
            game.start_game()
            game.advance(125)
            for _ in range(3):
                game.drain()
            _enter(game)
            _pick(game, AUDITS)
            expect(game.screen()[1:3]).to_equal(["GAMES PLAYED", "1,081"])
            _to(game, "AVERAGE GAME")
            expect(game.screen()[2]).to_start_with("2:")        # the one timed game
        finally:
            game.stop()

    def it_shows_mpfs_audits_without_an_auditor_section(game):
        game.start_game()
        for _ in range(3):
            game.drain()
        _enter(game)
        _pick(game, AUDITS)
        _to(game, "GAME_STARTED")
        expect(game.screen()[2]).to_equal("1")
        _to(game, "SCORE BEST")

    def _totals(game):
        game.start_game()
        game.advance(125)
        for _ in range(3):
            game.drain()
        _enter(game)
        _pick(game, AUDITS)
        lines = [tuple(game.screen()[1:3])]
        while lines[-1][0] != "RESET AUDITS":
            game.switch("s_right_flipper")
            lines.append(tuple(game.screen()[1:3]))
        expect([name for name, _ in lines]).to_equal(
            ["GAMES PLAYED", "BALLS PLAYED", "PLAY TIME", "AVERAGE GAME", "RESET AUDITS"]
        )
        expect(lines[0]).to_equal(("GAMES PLAYED", "1"))
        expect(lines[1]).to_equal(("BALLS PLAYED", "3"))
        expect(lines[2][1]).to_start_with("2:")             # two minutes and a bit

    def it_shows_the_counts_best_scores_and_missing_switches(tmp_path):
        game = GameRig(basic_machine(tmp_path, example="display", edit=_with_auditor))
        try:
            game.start_game()
            game.switch("s_target", times=3)
            for _ in range(3):
                game.drain()
            _enter(game)
            _pick(game, AUDITS)
            _to(game, "BALL_STARTED")
            lines = [tuple(game.screen()[1:3])]
            while lines[-1][0] != "RESET AUDITS":           # step through to the last line
                game.switch("s_right_flipper")
                lines.append(tuple(game.screen()[1:3]))
            expect(lines[:4]).to_equal(
                [
                    ("BALL_STARTED", "3"),
                    ("SCORE BEST", "3,000"),
                    ("SCORE AVERAGE", "3,000"),
                    ("SCORE PLAYERS", "1"),
                ]
            )
            expect(lines).to_contain(("S_LEFT_SLING MISSING", "1 GAMES"))
            expect(lines[-1]).to_equal(("RESET AUDITS", "START RESETS"))
        finally:
            game.stop()

    def it_resets_them_on_start_twice(tmp_path):
        game = GameRig(basic_machine(tmp_path, example="display", edit=_with_auditor))
        try:
            game.start_game()
            for _ in range(3):
                game.drain()
            _enter(game)
            _pick(game, AUDITS)
            game.switch("s_left_flipper")                   # the last line: reset
            game.switch("s_start")
            expect(game.screen()[2]).to_equal("START AGAIN TO RESET")
            expect(game.machine.auditor.get("events", "ball_started")).to_equal(3)
            game.switch("s_start")
            expect(game.machine.auditor.get("events", "ball_started")).to_equal(0)
            expect(game.machine.auditor.get("totals", "games")).to_equal(0)
            expect(game.screen()[1]).to_equal("GAMES PLAYED")
        finally:
            game.stop()


def describe_high_scores():
    def _with_high_score(config):
        _lights(config)
        config["modes"] = ["high_score"]

    def it_shows_them_in_the_audits_and_resets_them(tmp_path):
        game = GameRig(basic_machine(tmp_path, example="display", edit=_with_high_score))
        try:
            high_score = game.mode("high_score")
            high_score.tables["score"][0] = ("ACE", 999_000)
            _enter(game)
            _pick(game, AUDITS)
            _to(game, "GRAND CHAMPION")
            expect(game.screen()[2]).to_equal("ACE 999,000")
            _both_flippers(game)                            # back to the menu, on AUDITS
            game.switch("s_left_flipper", times=2)
            game.switch("s_start")                          # ADJUSTMENTS
            _to(game, "RESET HIGH SCORES")
            game.switch("s_start", times=2)
            expect(high_score.tables["score"][0]).to_equal(("VUK", 50_000))
            saved = yaml.safe_load(high_score.file.read_text())
            expect(saved["score"][0]).to_equal(["VUK", 50_000])
        finally:
            game.stop()

    def it_shows_them_as_their_category_reads(tmp_path):
        mode = """
from vukery.modes import HighScore


class Fastest(HighScore):
    categories = {"score": ["LAP RECORD"]}
    defaults = {"score": [("RIX", 7_900)]}
    reverse_sort = {"score"}
    formats = {"score": lambda ms: f"{ms / 1000:.1f} s"}
"""
        files = {"modes/high_score/mode.py": mode}
        game = GameRig(
            basic_machine(tmp_path, example="display", edit=_with_high_score, files=files),
        )
        try:
            _enter(game)
            _pick(game, AUDITS)
            _to(game, "LAP RECORD")
            expect(game.screen()[2]).to_equal("RIX 7.9 s")
        finally:
            game.stop()

    def it_has_no_reset_line_without_the_high_score_mode(game):
        _enter(game)
        _pick(game, ADJUSTMENTS)
        game.switch("s_left_flipper")                       # the last line
        expect(game.screen()[1]).to_equal("RESET SETTINGS")


def describe_the_switch_sound():
    MODE = """
        from vukery.modes import Maintenance


        class CombatMaintenance(Maintenance):
            switch_sound = "{sound}"
    """

    def _with_sound(tmp_path, sound):
        folder = basic_machine(
            tmp_path,
            example="display",
            edit=_lights,
            files={"modes/maintenance/mode.py": MODE.format(sound=sound)},
        )
        (folder / "assets" / "sounds").mkdir(parents=True, exist_ok=True)
        (folder / "assets" / "sounds" / "click.wav").write_bytes(b"x")
        return folder

    def it_plays_as_each_switch_closes_in_the_switch_test(tmp_path):
        game = GameRig(_with_sound(tmp_path, "click"))
        try:
            _enter(game)
            _test(game, SWITCHES)
            game.switch("s_target")
            expect(game).to_have_played("click", times=1)
            game.switch("s_target", state="inactive")                # opening doesn't
            expect(game).to_have_played("click", times=1)
        finally:
            game.stop()

    def it_is_quiet_elsewhere(tmp_path):
        game = GameRig(_with_sound(tmp_path, "click"))
        try:
            _enter(game)
            game.switch("s_target")
            expect(game).not_to_have_played("click")
        finally:
            game.stop()

    def it_explains_a_sound_it_doesnt_have(tmp_path):
        with pytest.raises(ConfigError, match="switch_sound: no sound or sound pool named 'boop'"):
            GameRig(_with_sound(tmp_path, "boop"))


def describe_a_games_own_items():
    ITEMS = """
        from vukery.modes import Maintenance, MenuItem


        def clear_high_scores(mode):
            mode.post("high_score_reset")
            return "CLEARED"


        class CombatMaintenance(Maintenance):
            items = (MenuItem("CLEAR HIGH SCORES", clear_high_scores),
                     MenuItem("KNOCK", lambda mode: None))
    """

    def it_adds_them_after_vukerys_and_runs_them(tmp_path):
        game = GameRig(
            basic_machine(
                tmp_path,
                example="display",
                edit=_lights,
                files={"modes/maintenance/mode.py": ITEMS},
            )
        )
        try:
            _enter(game)
            _pick(game, 4)
            expect(game).to_have_posted("high_score_reset", times=1)
            expect(game.screen()).to_equal(["MAINTENANCE", "CLEAR HIGH SCORES", "5/6", "CLEARED"])
            game.advance(2)
            expect(game.screen()[3]).to_equal("")
            game.switch("s_right_flipper")
            game.switch("s_start")
            expect(game.screen()[3]).to_equal("DONE")
        finally:
            game.stop()


def describe_coil_strength():
    def _strength(game):
        _enter(game)
        _pick(game, STRENGTH)

    def it_makes_a_coil_stronger_and_fires_it_to_see(game):
        coil = game.machine.coils["c_left_flipper"]
        _strength(game)
        _to(game, "C_LEFT_FLIPPER")
        expect(game.screen()[2:]).to_equal(["NORMAL 30 MS", "2/6"])

        game.switch("s_start")
        expect(game.screen()[2:]).to_equal(["NORMAL 30 MS", "2/6  START SAVES AND FIRES"])
        game.switch("s_right_flipper")
        expect(game.screen()[2]).to_equal("STRONG 34 MS")
        expect((coil.pulses, coil.pulse_ms())).to_equal((0, 30))       # not yet

        game.switch("s_start")
        expect((coil.pulses, coil.pulse_ms())).to_equal((1, 34))
        expect(game.screen()[2:]).to_equal(["STRONG 34 MS", "2/6"])

    def it_stops_at_the_ends(game):
        _strength(game)
        game.switch("s_start")
        game.switch("s_right_flipper", times=5)
        expect(game.screen()[2]).to_equal("STRONGEST 26 MS")
        game.switch("s_left_flipper", times=9)
        expect(game.screen()[2]).to_equal("SOFTEST 14 MS")

    def it_leaves_it_as_it_was_with_both_flippers(game):
        _strength(game)
        game.switch("s_start")
        game.switch("s_right_flipper")
        _both_flippers(game)
        expect(game.screen()[:3]).to_equal(["COIL STRENGTH", "C_TROUGH_EJECT", "NORMAL 20 MS"])
        expect(game.machine.coils["c_trough_eject"].strength).to_equal("normal")

    def it_plays_the_next_game_and_the_next_start_that_way(tmp_path):
        folder = basic_machine(tmp_path, example="display", edit=_lights)
        data = tmp_path / "kept"
        game = GameRig(folder, data_dir=data)
        try:
            _strength(game)
            _to(game, "C_LEFT_FLIPPER")
            game.switch("s_start")
            game.switch("s_right_flipper")
            game.switch("s_start")
            _both_flippers(game)
            _both_flippers(game)
            game.start_game()
            rule = game.machine.flippers["left_flipper"]._driver_settings()
            expect(rule.pulse_settings.duration).to_equal(34)
        finally:
            game.stop()

        game = GameRig(folder, data_dir=data)
        try:
            expect(game.machine.coils["c_left_flipper"].pulse_ms()).to_equal(34)
        finally:
            game.stop()

    def it_puts_them_all_back(game):
        game.machine.set_coil_strength("c_left_flipper", "strong")
        game.machine.set_coil_strength("c_trough_eject", "softest")
        _strength(game)
        game.switch("s_left_flipper")                       # the last line
        expect(game.screen()[1:3]).to_equal(["RESET COIL STRENGTHS", "START RESETS"])
        game.switch("s_start", times=2)
        strengths = {coil.strength for coil in game.machine.coils.values()}
        expect(strengths).to_equal({"normal"})

    def it_leaves_out_coils_that_arent_wired(tmp_path):
        def edit(config):
            config["coils"]["c_knocker"] = {"number": "9", "is_wired": False}

        game = GameRig(basic_machine(tmp_path, example="display", edit=edit))
        try:
            _strength(game)
            expect([name for name, _ in game.mode("maintenance")._entries("strength")]).to_equal(
                [
                    "C_TROUGH_EJECT",
                    "C_LEFT_FLIPPER",
                    "C_RIGHT_FLIPPER",
                    "C_LEFT_SLING",
                    "C_RIGHT_SLING",
                    "RESET COIL STRENGTHS",
                ]
            )
        finally:
            game.stop()


def describe_restart():
    def it_closes_vukery_for_the_service_to_start_again(game):
        game.machine.is_service = True
        _enter(game)
        game.switch("s_left_flipper")                       # the last item
        expect(game.screen()[:3]).to_equal(["MAINTENANCE", "RESTART", "5/5"])

        game.switch("s_start")
        expect(game.screen()[3]).to_equal("RESTARTING")
        expect(game.machine.stopped.is_set()).to_be_false()
        game.advance(0.6)
        expect(game.machine.stopped.is_set()).to_be_true()

    def it_isnt_there_when_nothing_would_start_it_again(game):
        expect([label for label, _ in game.mode("maintenance").menu()]).not_to_contain("RESTART")


def describe_update():
    @pytest.fixture
    def from_git(game):
        game.machine.is_service = True
        (game.machine.config.game_dir / ".git").mkdir()
        return game

    def _updates_to(monkeypatch, result, system=None):
        """The game updates to ``result``; vukery-os to ``system`` (none: it isn't vukery-os)."""
        async def update(game_dir, progress):
            progress("FETCHING")
            return result

        async def update_os(progress):
            return system

        monkeypatch.setattr("vukery.modes.maintenance.update", update)
        monkeypatch.setattr("vukery.modes.maintenance.update_os", update_os)

    def it_is_there_for_a_game_from_git(from_git):
        labels = [label for label, _ in from_git.mode("maintenance").menu()]
        expect(labels[-2:]).to_equal(["UPDATE", "RESTART"])

    def it_isnt_there_for_a_game_copied_over(game):
        game.machine.is_service = True
        expect([label for label, _ in game.mode("maintenance").menu()]).not_to_contain("UPDATE")

    def it_restarts_into_the_new_version(from_git, monkeypatch):
        _updates_to(monkeypatch, Update("v0.3.17", changed=True))
        _enter(from_git)
        _to(from_git, "UPDATE")

        from_git.switch("s_start")
        expect(from_git.screen()[3]).to_equal("v0.3.17: RESTARTING")
        from_git.advance(1.1)
        expect(from_git.machine.stopped.is_set()).to_be_true()

    def it_says_vukery_os_is_up_to_date_too(from_git, monkeypatch):
        _updates_to(monkeypatch, Update("UP TO DATE: v0.3.17"), Update("OS UP TO DATE"))
        _enter(from_git)
        _to(from_git, "UPDATE")

        from_git.switch("s_start")
        expect(from_git.screen()[3]).to_equal("UP TO DATE: v0.3.17, OS UP TO DATE")

    def describe_a_new_vukery_os():
        @pytest.fixture
        def reboots(monkeypatch):
            asked = []

            async def reboot():
                asked.append(True)
                return True

            monkeypatch.setattr("vukery.modes.maintenance.reboot", reboot)
            return asked

        def _installed(from_git, monkeypatch, game=None):
            system = Update("OS 0.0.6 AT POWER-ON", changed=True)
            _updates_to(monkeypatch, game or Update("UP TO DATE: v0.3.17"), system)
            _enter(from_git)
            _to(from_git, "UPDATE")
            from_git.switch("s_start")

        def it_asks_for_start_to_reboot(from_git, monkeypatch, reboots):
            _installed(from_git, monkeypatch)
            expect(from_git.screen()[3]).to_equal("NEW VUKERY-OS INSTALLED, PRESS START TO REBOOT")
            from_git.advance(10)
            expect(reboots).to_equal([])

            from_git.switch("s_start")
            expect(reboots).to_equal([True])
            expect(from_git.screen()[3]).to_equal("REBOOTING")

        def it_reboots_into_a_new_game_too(from_git, monkeypatch, reboots):
            _installed(from_git, monkeypatch, game=Update("v0.3.18", changed=True))
            from_git.advance(5)
            expect(from_git.machine.stopped.is_set()).to_be_false()     # no restart: the reboot
            expect(from_git.screen()[3]).to_equal("NEW VUKERY-OS INSTALLED, PRESS START TO REBOOT")

        def it_forgets_the_prompt_once_its_left(from_git, monkeypatch, reboots):
            _installed(from_git, monkeypatch)
            from_git.mode("maintenance").exit()
            from_git.advance(1)
            _enter(from_git)
            from_git.switch("s_start")
            expect(reboots).to_equal([])

        def it_says_when_it_cant(from_git, monkeypatch):
            async def reboot():
                return False

            monkeypatch.setattr("vukery.modes.maintenance.reboot", reboot)
            _installed(from_git, monkeypatch)
            from_git.switch("s_start")
            expect(from_git.screen()[3]).to_equal("CAN'T REBOOT: SWITCH IT OFF AND ON")

    def it_says_why_it_didnt_and_carries_on(from_git, monkeypatch):
        _updates_to(monkeypatch, Update("LOCAL CHANGES"))
        _enter(from_git)
        _to(from_git, "UPDATE")

        from_git.switch("s_start")
        expect(from_git.screen()[3]).to_equal("LOCAL CHANGES")
        from_git.advance(5)
        expect(from_git.machine.stopped.is_set()).to_be_false()
        expect(from_git.screen()[3]).to_equal("")


def describe_its_font():
    def it_is_plain_whatever_the_games_is(tmp_path):
        def fancy(config):
            config.setdefault("media", {})["font"] = "Brush Script"

        game = GameRig(basic_machine(tmp_path, example="display", edit=fancy))
        _enter(game)
        fonts = {text.font for text in game.display.texts("main")}
        expect(fonts).to_equal({"default"})
        game.stop()
