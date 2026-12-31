"""Handing the machine to something else (another program playing the game, say): a mode takes
the switches, and gives them back as at power-on."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError, VukeryError
from vukery.core.switches import Taken
from vukery.testing import GameRig, expect

ORIGINAL = '''
    from vukery import Mode, on


    class Original(Mode):
        start_on = "start_mode_original"
        stop_on = "stop_mode_original"
        is_game = False

        def mode_start(self):
            self.heard = []
            self.take_switches(self.heard_switch, sharing=("s_start",))

        def heard_switch(self, name, is_active):
            self.heard.append((name, is_active))

        @on.event("let_go")
        def let_go(self):
            self.give_switches_back()
'''


def _hole(config):
    config["switches"]["s_hole"] = {"number": 9}
    config["coils"]["c_hole"] = {"number": 5}
    config["ball_devices"]["bd_hole"] = {
        "ball_switches": "s_hole",
        "eject_coil": "c_hole",
        "ball_search_order": 1,
    }
    config.setdefault("playfields", {}).setdefault("playfield", {})["is_ball_search_enabled"] = True


@pytest.fixture
def machine(tmp_path):
    rig = GameRig(basic_machine(tmp_path, edit=_hole, files={"modes/original/mode.py": ORIGINAL}))
    rig.advance(5)                  # the machine has settled from its start, balls collected
    rig.post("start_mode_original")
    yield rig
    rig.stop()


def describe_taking_the_switches():
    def it_hands_every_change_to_the_mode(machine):
        machine.switch("s_target")

        expect(machine.mode("original").heard).to_equal([("s_target", True), ("s_target", False)])
        expect(machine.times_posted("s_target_active")).to_equal(0)
        expect(machine.machine.switches["s_target"].state).to_equal(0)

    def it_shares_the_switches_it_says(machine):
        machine.switch("s_start")

        expect(machine.mode("original").heard).to_contain(("s_start", True))
        expect(machine.times_posted("s_start_active")).to_equal(1)

    def it_keeps_the_balls_devices_out_of_it(machine):
        machine.switch("s_hole", state="active")
        machine.advance(5)

        expect(machine.machine.coils["c_hole"]).not_to_have_pulsed()

    def it_stops_ball_search(machine):
        search, original = machine.machine.ball_search, machine.mode("original")
        original.give_switches_back()
        search.enable()
        expect(search.is_enabled).to_be_true()

        original.take_switches(original.heard_switch)
        expect(search.is_enabled).to_be_false()

    def it_still_tells_the_switches_monitors(machine):
        seen = []
        machine.machine.switches.monitors.append(lambda name, state: seen.append((name, state)))
        machine.switch("s_target")

        expect(seen).to_equal([("s_target", 1), ("s_target", 0)])

    def it_refuses_a_switch_to_share_that_isnt_there(machine):
        original = machine.mode("original")

        with pytest.raises(ConfigError, match="no switch named 's_nope'"):
            original.take_switches(original.heard_switch, sharing=("s_nope",))

    def it_refuses_switches_another_mode_has(machine):
        machine.machine.switches.taken = Taken("emulator", print)
        original = machine.mode("original")

        with pytest.raises(VukeryError, match="emulator has them"):
            original.take_switches(original.heard_switch)


def describe_giving_them_back():
    def it_posts_their_events_again(machine):
        machine.post("let_go")
        machine.switch("s_target")

        expect(machine.times_posted("s_target_active")).to_equal(1)
        expect(machine.mode("original").heard).to_equal([])

    def it_sends_a_ball_left_in_a_hole_home(machine):
        machine.switch("s_hole", state="active")
        machine.post("let_go")
        machine.advance(5)

        expect(machine.machine.coils["c_hole"]).to_have_pulsed(1)

    def it_gives_them_back_as_the_mode_stops(machine):
        machine.post("stop_mode_original")

        expect(machine.mode("original")).to_be_stopped()
        expect(machine.machine.switches.taken).to_be_none()

    def it_leaves_another_modes_alone(machine):
        machine.machine.switches.taken = Taken("emulator", print)
        machine.post("let_go")

        expect(machine.machine.switches.taken.by).to_equal("emulator")
