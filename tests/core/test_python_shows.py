"""Shows written in Python: ``@show`` functions, the steps they make, and playing them."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.shows import HOLD, flash, frames, show, step
from vukery.testing import GameRig, expect

RED, BLACK = (255, 0, 0), (0, 0, 0)

SHOWS = """
    from vukery.shows import HOLD, frames, show, step


    @show
    def sweep(color):
        for light in ("l_one", "l_two"):
            yield step(1, lights={"l_both": "off", light: color})


    @show
    def knock():
        yield step(0.1, coils={"c_knocker": 12}, events="knocked")
        yield step(HOLD)


    @show
    def grid():
        return frames(
            \"\"\"
            R.
            .R
            \"\"\",
            lights="l_both",
            every=0.5,
            colors={"R": "ff0000"},
        )
"""

MODE = """
    from vukery import Mode
    from vukery.shows import flash

    from .shows import grid, knock, sweep


    class Lights(Mode):
        start_on = "reset_complete"
        is_game = False

        def play(self, show, **options):
            return self.play_show(show, **options)
"""


def _machine(tmp_path, shows=SHOWS):
    def devices(config):
        config["lights"] |= {"l_one": {"number": 50}, "l_two": {"number": 51}}
        config.setdefault("light_groups", {})["l_both"] = ["l_one", "l_two"]
        config["coils"]["c_knocker"] = {"number": 20, "default_pulse_ms": 20}

    files = {"modes/lights/mode.py": MODE, "modes/lights/shows.py": shows}
    return basic_machine(tmp_path, edit=devices, files=files)


@pytest.fixture
def game(tmp_path):
    rig = GameRig(_machine(tmp_path))
    yield rig
    rig.stop()


def _shows(game):
    """The game's shows.py."""
    import sys

    return sys.modules[type(game.mode("lights")).__module__]


def _colors(game):
    return [game.machine.lights[name].current_color() for name in ("l_one", "l_two")]


def describe_playing_one():
    def it_takes_arguments(game):
        game.mode("lights").play(_shows(game).sweep("ff0000"))
        expect(_colors(game)).to_equal([RED, BLACK])
        game.advance(1)
        expect(_colors(game)).to_equal([BLACK, RED])

    def it_needs_no_call_without_any(game):
        game.mode("lights").play(_shows(game).knock)
        expect(game.machine.coils["c_knocker"].pulses).to_equal(1)
        expect(game).to_have_posted("knocked")

    def it_stops_by_its_function(game):
        mode, sweep = game.mode("lights"), _shows(game).sweep
        mode.play(sweep("ff0000"))
        mode.stop_show(sweep)
        expect(_colors(game)).to_equal([BLACK, BLACK])

    def it_stops_by_its_key(game):
        mode = game.mode("lights")
        mode.play(flash("l_one", "ff0000"), key="first")
        mode.play(flash("l_two", "ff0000"), key="second")
        mode.stop_show("first")
        expect(_colors(game)).to_equal([BLACK, RED])

    def it_draws_frames_over_a_groups_lights(game):
        game.mode("lights").play(_shows(game).grid)
        expect(_colors(game)).to_equal([RED, BLACK])
        game.advance(0.5)
        expect(_colors(game)).to_equal([BLACK, RED])

    def it_lets_a_light_go_on_stop_so_what_is_under_it_shows(game):
        @show
        def let_go():
            yield step(1, lights={"l_one": "ff0000"})
            yield step(HOLD, lights={"l_one": "stop"})

        game.machine.lights["l_one"].color("0000ff")
        game.mode("lights").play(let_go, priority=10)
        expect(_colors(game)).to_equal([RED, BLACK])
        game.advance(1)
        expect(_colors(game)).to_equal([(0, 0, 255), BLACK])

    def it_stops_with_its_mode(game):
        game.mode("lights").play(_shows(game).sweep("ff0000"))
        game.mode("lights").stop()
        game.advance(0.1)
        expect(_colors(game)).to_equal([BLACK, BLACK])


def describe_mistakes():
    def it_checks_a_show_without_arguments_as_the_machine_starts(tmp_path):
        with pytest.raises(ConfigError, match="no coil named 'c_knocker2'"):
            GameRig(_machine(tmp_path, SHOWS.replace('"c_knocker"', '"c_knocker2"')))

    def it_checks_the_rest_as_they_play(game):
        with pytest.raises(ConfigError, match="No light or light group named 'l_three'"):
            game.mode("lights").play(flash("l_three"))

    def it_refuses_a_show_without_steps():
        @show
        def nothing():
            return ()

        with pytest.raises(ConfigError, match="nothing: it has no steps"):
            nothing()

    def it_refuses_a_coil_action_it_doesnt_know():
        with pytest.raises(ConfigError, match="not 'hit'"):
            step(coils={"c_knocker": "hit"})


def describe_a_step():
    def it_pulses_one_coil_or_several():
        expect(step(coils="c_one").coils).to_equal((("c_one", "pulse"),))
        expect(step(coils=("c_one", "c_two")).coils).to_equal(
            (("c_one", "pulse"), ("c_two", "pulse"))
        )

    def it_fades_its_lights():
        changes = step(HOLD, lights={"l_one": "ff0000"}, fade=0.2).lights
        expect(changes[0].fade_ms).to_equal(200)

    def it_takes_a_list_of_lights_for_frames():
        steps = frames("AB", lights=("l_one", "l_two"), colors={"A": "on", "B": "off"})
        expect(steps[0].width).to_equal(2)
