"""``wired: false``: switches, coils and lights in the config before they're in the machine."""

import pytest

from tests.helpers import basic_machine
from vukery.core import machine as machine_module
from vukery.core.errors import ConfigError
from vukery.core.machine import Machine
from vukery.platforms.simulated import SimulatedPlatform
from vukery.testing import GameRig, expect


class Boards:
    """Stands in for real boards: not the simulated platform, and it keeps what it was asked for."""

    def __init__(self, host):
        self.inside = SimulatedPlatform(host, simulate_balls=False)

    def __getattr__(self, name):
        return getattr(self.inside, name)


def _config(config):
    config["switches"]["s_tilt"] = {"number": "40", "is_wired": False}
    config["switches"]["s_knock"] = {"is_wired": False}
    config["coils"]["c_post"] = {"is_wired": False, "default_pulse_ms": 30}
    config["lights"]["l_quest"] = {"is_wired": False, "previous": "l_frenzy", "type": "grb"}
    config["autofire_coils"] = {"ac_post": {"coil": "c_post", "switch": "s_target"}}


@pytest.fixture
def boards(tmp_path, monkeypatch):
    """A game on what it takes for real boards."""
    def set_switch(machine, name, state):
        machine.switches.set_state(name, state)

    monkeypatch.setattr(machine_module, "create_platform", lambda machine, _: Boards(machine))
    monkeypatch.setattr(Machine, "set_switch", set_switch)
    rig = GameRig(basic_machine(tmp_path, edit=_config))
    yield rig
    rig.stop()


def describe_on_real_boards():
    def it_never_tells_them(boards):
        platform = boards.machine.platform.inside
        expect(platform.switches).not_to_contain("40")
        expect(platform.drivers).not_to_contain("c_post")
        expect([number for number in platform.lights if "l_quest" in number]).to_equal([])

    def it_names_them(boards):
        expect(boards.machine.not_wired()).to_equal(["s_tilt", "s_knock", "c_post", "l_quest"])

    def it_still_works_in_code(boards):
        machine = boards.machine
        machine.coils["c_post"].pulse()
        machine.lights["l_quest"].color("red")

        expect(machine.coils["c_post"]).to_have_pulsed(times=1)
        expect(machine.lights["l_quest"]).to_have_color("red")
        expect(machine.switches["s_tilt"].state).to_equal(0)

    def it_keeps_a_rule_that_needs_one_off_them(boards):
        boards.machine.autofire_coils["ac_post"].enable()
        expect(boards.machine.unwired.rules).not_to_equal({})
        expect(boards.machine.platform.inside.rules.values()).not_to_contain("pulse_on_hit")


def describe_simulated():
    def it_plays_like_any_other(tmp_path):
        game = GameRig(basic_machine(tmp_path, edit=_config))
        game.switch("s_tilt", "s_knock")
        expect(game).to_have_posted("s_tilt_active")
        expect(game).to_have_posted("s_knock_active")
        game.stop()


def describe_mistakes():
    def it_wants_true_or_false(tmp_path):
        def edit(config):
            config["switches"]["s_tilt"] = {"is_wired": "soon"}

        with pytest.raises(ConfigError, match="s_tilt: is_wired: expected true or false"):
            GameRig(basic_machine(tmp_path, edit=edit))

    def it_refuses_a_light_chained_after_one(tmp_path):
        def edit(config):
            config["lights"]["l_quest"] = {"is_wired": False}
            config["lights"]["l_next"] = {"previous": "l_quest", "type": "grb"}

        with pytest.raises(ConfigError, match="'l_quest' isn't wired yet"):
            GameRig(basic_machine(tmp_path, edit=edit))
