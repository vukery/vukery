"""Shows that play sounds, show scenes and play other shows: one ``@show`` for all of it."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.testing import GameRig, expect

SHOWS = """
from vukery.shows import HOLD, flash, show, step

from .scenes import jackpot, stars


@show
def slideshow():
    yield step(1, scenes=jackpot)
    yield step(1, lights={"l_one": "red"})       # no scene of its own: the jackpot stays
    yield step(HOLD, scenes=stars)               # in its place


@show
def blink():
    yield step(0.5, lights={"l_one": "red"})
    yield step(0.5, lights={"l_one": "off"})


@show
def jackpot_lit():
    yield step(1, sounds="target_hit", scenes=jackpot, shows=blink)
    yield step(HOLD, sounds=["target_hit", "target_hit"])


@show
def chasing(color):
    yield step(HOLD, shows=[flash("l_two", color), blink])


@show
def a_stranger():
    yield step(HOLD, scenes="nowhere")
"""

SCENES = """
from vukery.media.scenes import Scene, Text, scene


@scene
def jackpot():
    return Scene(Text("JACKPOT"))


@scene
def stars():
    return Scene(Text("STARS"))
"""

MODE = """
from vukery import Mode

from .scenes import jackpot, stars
from .shows import a_stranger, chasing, jackpot_lit, slideshow


class Lit(Mode):
    start_on = "light_it"
    stop_on = "unlight_it"
    is_game = False
    scenes = (jackpot, stars)
"""

RED, BLACK = (255, 0, 0), (0, 0, 0)


def _machine(tmp_path):
    def devices(config):
        config.setdefault("lights", {}).update(l_one={"number": 50}, l_two={"number": 51})

    files = {
        "modes/lit/mode.py": MODE,
        "modes/lit/shows.py": SHOWS,
        "modes/lit/scenes.py": SCENES,
    }
    return basic_machine(tmp_path, edit=devices, files=files, example="display")


@pytest.fixture
def game(tmp_path):
    rig = GameRig(_machine(tmp_path))
    rig.post("light_it")
    rig.advance(0.1)
    yield rig
    rig.stop()


def _shows(game):
    """The mode's module, with the shows it imports."""
    import sys

    return sys.modules[type(game.mode("lit")).__module__]


def describe_a_show_with_sounds_scenes_and_shows():
    def it_plays_its_sounds_as_each_step_starts(game):
        game.mode("lit").play_show(_shows(game).jackpot_lit, loops=0)
        game.advance(0.1)
        expect(game).to_have_played("target_hit", times=1)

        game.advance(1)
        expect(game).to_have_played("target_hit", times=3)

    def it_shows_its_scene_until_it_stops(game):
        running = game.mode("lit").play_show(_shows(game).jackpot_lit)
        game.advance(2)
        expect(game.scene()).to_equal("jackpot")

        running.stop()
        game.advance(0.1)
        expect(game.scene()).not_to_equal("jackpot")

    def it_replaces_a_scene_with_a_later_steps_as_a_slideshow(game):
        lit = game.mode("lit")
        lit.play_show(_shows(game).slideshow, loops=0)
        game.advance(1.5)
        expect(game.scene()).to_equal("jackpot")           # through a step with none

        game.advance(1)
        expect(game.scene()).to_equal("stars")
        lit.remove_scene(_shows(game).stars)
        game.advance(0.1)
        expect(game.scene()).not_to_equal("jackpot")       # it went as the stars came

    def it_plays_another_show_until_it_stops(game):
        running = game.mode("lit").play_show(_shows(game).jackpot_lit)
        game.advance(0.1)
        expect(game.lights("l_one")).to_have_color(RED)

        running.stop()
        game.advance(0.1)
        expect(game.lights("l_one")).to_have_color(BLACK)

    def it_plays_several_shows_and_ones_that_take_something(game):
        game.mode("lit").play_show(_shows(game).chasing("00ff00"))
        game.advance(0.1)
        expect(game.lights("l_one")).to_have_color(RED)
        expect(game.lights("l_two")).to_have_color((0, 255, 0))

    def it_ends_them_all_with_its_mode(game):
        game.mode("lit").play_show(_shows(game).jackpot_lit)
        game.advance(0.1)
        game.post("unlight_it")
        game.advance(0.1)
        expect(game.scene()).not_to_equal("jackpot")
        expect(game.lights("l_one")).to_have_color(BLACK)

    def it_refuses_a_scene_its_mode_doesnt_have(game):
        with pytest.raises(ConfigError, match="add it to Lit's scenes"):
            game.mode("lit").play_show(_shows(game).a_stranger)
