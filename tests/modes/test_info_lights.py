"""Info lights (an optional built-in mode, MPF's info_lights): the backglass's ball, players, whose
turn it is, shoot again, tilt, game over and match lights."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.testing import GameRig, expect

NAMES = ("ball1", "ball2", "ball3", "player1", "player2", "up1", "up2", "shoot_again", "tilt",
         "game_over", "match00", "match40")
INFO_LIGHTS = {
    "ball_1": {"light": "l_ball1"},                 # MPF's form
    "ball_2": "l_ball2",
    "ball_3": "l_ball3",
    "player_1": "l_player1",
    "player_2": "l_player2",
    "up_1": "l_up1",
    "up_2": "l_up2",
    "shoot_again": "l_shoot_again",
    "tilt": "l_tilt",
    "game_over": "l_game_over",
    "match_00": "l_match00",
    "match_40": "l_match40",
}


def _with(info_lights=None, modes=("info_lights", "tilt")):
    def edit(config):
        config.setdefault("lights", {})
        config["lights"] |= {f"l_{name}": {"number": str(100 + n)} for n, name in enumerate(NAMES)}
        config.setdefault("switches", {})
        config["switches"] |= {"s_plumb_bob": {"number": "40", "tags": "tilt_warning"}}
        config["switches"] |= {"s_tilt": {"number": "41", "tags": "tilt"}}
        config["info_lights"] = INFO_LIGHTS if info_lights is None else info_lights
        config["modes"] = [*config["modes"], *modes]

    return edit


def _rig(tmp_path, files=None, **settings):
    return GameRig(basic_machine(tmp_path, edit=_with(**settings), files=files, example="display"))


@pytest.fixture
def game(tmp_path):
    rig = _rig(tmp_path)
    yield rig
    rig.stop()


def _light(game, name):
    return expect(game.machine.lights[f"l_{name}"])


def _lit(game):
    return sorted(n for n in NAMES if any(game.machine.lights[f"l_{n}"].current_color()))


def describe_between_games():
    def it_flashes_game_over(game):
        expect(game.mode("info_lights").is_running()).to_be_true()
        expect(game).to_be_flashing("l_game_over")
        expect([n for n in _lit(game) if n != "game_over"]).to_equal([])


def describe_a_game():
    def it_lights_the_ball_and_the_players(game):
        game.start_game(players=2)
        expect(_lit(game)).to_equal(["ball1", "player1", "player2", "up1"])
        expect(game).not_to_be_flashing("l_game_over")

    def it_follows_whose_turn_and_which_ball(game):
        game.start_game(players=2)
        game.drain()
        expect(_lit(game)).to_equal(["ball1", "player1", "player2", "up2"])
        game.drain()
        expect(_lit(game)).to_equal(["ball2", "player1", "player2", "up1"])

    def it_lights_shoot_again_for_an_extra_ball(game):
        game.start_game()
        game.game.player.extra_balls += 1
        game.advance(0.1)
        _light(game, "shoot_again").to_be_on()
        game.drain()                                    # the extra ball
        _light(game, "shoot_again").to_be_off()

    def it_lights_tilt_until_the_next_ball(game):
        game.start_game()
        game.switch("s_tilt")
        _light(game, "tilt").to_be_on()
        game.drain()
        game.advance(5)
        _light(game, "tilt").to_be_off()

    def it_goes_back_to_game_over(game):
        game.start_game()
        for _ in range(3):
            game.drain()
        game.advance(10)
        expect(game).to_be_flashing("l_game_over")
        expect([n for n in _lit(game) if n not in ("game_over",)]).to_equal([])


def describe_the_match():
    def it_lights_the_number_drawn(tmp_path):
        rig = _rig(tmp_path, modes=("info_lights", "match"))
        try:
            rig.random(False, 40)                     # nobody's number: 40
            rig.start_game()
            rig.game.player.score = 1230
            for _ in range(3):
                rig.drain()
            rig.advance(10)
            expect(rig.machine.lights["l_match40"]).to_be_on()
            rig.start_game()
            expect(rig.machine.lights["l_match40"]).to_be_off()
        finally:
            rig.stop()


def describe_a_games_own():
    def it_changes_how_they_look(tmp_path):
        files = {"modes/info_lights/mode.py": """
            from vukery.modes import InfoLights


            class MyInfoLights(InfoLights):
                def show_game_over(self, light):
                    self.light(light)                   # steady

                def show_tilt_warning(self, light, warnings):
                    self.post("warned", warnings=warnings)
        """}
        rig = _rig(tmp_path, files=files)
        try:
            expect(rig).not_to_be_flashing("l_game_over")
            expect(rig.machine.lights["l_game_over"]).to_be_on()
            rig.start_game()
            expect(rig.machine.lights["l_game_over"]).to_be_off()
            rig.switch("s_plumb_bob")
            expect(rig.last_posted("warned")).to_equal({"warnings": 1})
        finally:
            rig.stop()


def describe_its_config():
    @pytest.mark.parametrize(
        ("info_lights", "message"),
        [
            ({"ball_one": "l_ball1"}, "not one of"),
            ({"ball_1": "l_nope"}, "no light named 'l_nope'"),
        ],
    )
    def it_explains_a_mistake(tmp_path, info_lights, message):
        with pytest.raises(ConfigError, match=message):
            _rig(tmp_path, info_lights=info_lights)
