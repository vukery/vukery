"""A whole vukery machine on FAST System 11 hardware: the real FAST platform and the real
A/C overlay against MPF's mock Retro board, plus simulated and misconfigured hosts.
"""

from types import SimpleNamespace

import pytest

from tests.helpers import basic_machine
from tests.mpf_ported.fast.mock_fast import MockFastNetRetro
from tests.platforms.fast.rig import MockPort
from vukery.core import machine as machine_module
from vukery.core.errors import ConfigError
from vukery.core.hosting import create_system11
from vukery.devices.coil import Coil, CoilConfig
from vukery.platforms.fast.config import FastConfig
from vukery.platforms.fast.fast import FastHardwarePlatform
from vukery.platforms.fast.fast_driver import FASTDriver
from vukery.platforms.fast.fast_gi import FASTGIString
from vukery.platforms.fast.fast_light import FASTMatrixLight
from vukery.platforms.simulated import SimDriver
from vukery.platforms.system11 import System11Driver, System11OverlayPlatform
from vukery.testing import GameRig, expect


class Sys11Board(MockFastNetRetro):
    """MPF's mock FAST Retro board answering a System 11 machine's setup and L1/GI commands."""

    def __init__(self):
        super().__init__(None)
        self.driver_writes: list[str] = []
        self.switch_writes: list[str] = []
        self.lamp_writes: list[str] = []
        self.gi_writes: list[str] = []
        self.trigger_writes: list[str] = []
        self.expected_commands = {}
        self.autorespond_commands.update(
            {
                "CH:1100,FF": "CH:P",
                "SA:": "SA:0E," + "00" * 12,
            }
        )

    def process_msg(self, cmd):
        if cmd.startswith("DL:") and cmd.count(",") == 8:
            self.driver_writes.append(cmd)
            return "DL:P"
        if cmd.startswith("DL:"):
            return f"DL:{cmd[3:]}," + ",".join(["00"] * 8)
        if cmd.startswith("SL:") and cmd.count(",") == 3:
            self.switch_writes.append(cmd)
            return "SL:P"
        if cmd.startswith("SL:"):
            return f"SL:{cmd[3:]},01,04,04"
        if cmd.startswith("L1:"):
            self.lamp_writes.append(cmd)
            return "L1:P"
        if cmd.startswith("GI:"):
            self.gi_writes.append(cmd)
            return "GI:P"
        if cmd.startswith("TL:"):
            self.trigger_writes.append(cmd)
            return "TL:P"
        return super().process_msg(cmd)


def _edit(config: dict) -> None:
    config["hardware"] = {"platform": "fast"}
    config["fast"] = {
        "net": {"controller": "sys11", "port": "com3", "watchdog": 1000}
    }
    config["system11"] = {
        "ac_relay_driver": "c_ac_relay",
        "ac_relay_switch": "s_ac_relay",
        "ac_relay_delay_ms": 400,
        "ac_relay_debounce_ms": 40,
        "prefer_a_side_event": "prefer_a_side",
        "prefer_c_side_event": "prefer_c_side",
        "will_queue_c_side_while_preferred": False,
    }
    config["switches"] = {
        "s_ac_relay": {"number": "s51"},
        "s_start": {"number": "s13", "tags": "start"},
        "s_trough1": {"number": "s23"},
        "s_trough2": {"number": "s24"},
        "s_trough3": {"number": "s25"},
        "s_left_flipper": {"number": "s34", "tags": "left_flipper"},
        "s_right_flipper": {"number": "s32", "tags": "right_flipper"},
        "s_left_sling": {"number": "s27"},
        "s_right_sling": {"number": "s28"},
        "s_target": {"number": "s42"},
    }
    config["coils"] = {
        "c_ac_relay": {"number": "c20", "default_hold_power": 1.0, "max_hold_power": 1.0},
        "c_trough_eject": {"number": "c02a", "default_pulse_ms": 26},
        "c_outhole": {"number": "c01a", "default_pulse_ms": 32},
        "f_flasher": {"number": "c09c", "default_pulse_ms": 100},
        "c_left_flipper": {"number": "fllm", "default_pulse_ms": 30, "default_hold_power": 0.125},
        "c_right_flipper": {"number": "flrm", "default_pulse_ms": 30, "default_hold_power": 0.125},
        "c_left_sling": {"number": "c26", "default_pulse_ms": 14},
        "c_right_sling": {"number": "c28", "default_pulse_ms": 14},
        "c_unwired": {"number": "c03a", "is_wired": False},
    }
    config["lights"] = {
        "l_frenzy": {"number": "l12", "subtype": "matrix"},
        "l_gi": {"number": "G01", "subtype": "gi"},
    }
    config["autofire_coils"]["bad_saucer"] = {
        "coil": "c_outhole",
        "switch": "s_target",
        "enable_events": "test_only_enable_saucer_rule",
    }


@pytest.fixture
def machine_rig(tmp_path, monkeypatch):
    board = Sys11Board()
    monkeypatch.setattr(
        machine_module,
        "create_platform",
        lambda machine, hardware: FastHardwarePlatform(
            machine, FastConfig.from_yaml(machine.config.section("fast"))
        ),
    )
    monkeypatch.setattr(
        "vukery.platforms.serial_port.open_serial",
        lambda port, baud: _open_mock(board, port, baud),
    )
    folder = basic_machine(tmp_path, edit=_edit)
    rig = GameRig(folder, will_simulate_balls=False, will_fill_troughs=False)
    rig.board = board
    yield rig
    rig.stop()


async def _open_mock(board, port, baud):
    return MockPort(board)


def _switch_from_wire(rig, hw_hex: str, active: bool) -> None:
    comm = rig.machine.platform.serial_connections["net"]
    prefix = b"-L:" if active else b"/L:"
    comm.parse_incoming_raw_bytes(prefix + hw_hex.encode() + b"\r")
    rig.advance(0)


def describe_whole_machine_on_fast_system11():
    def it_boots_and_configures_swords_hardware_numbers(machine_rig):
        rig = machine_rig
        machine = rig.machine
        expect(isinstance(machine.platform, FastHardwarePlatform)).to_be_true()
        expect(isinstance(machine.system11, System11OverlayPlatform)).to_be_true()
        board = rig.board

        # set_relay wrote mode 25 on driver 0x13 (c20) with virtual switch 0x20 (s51 -> 0x20)
        expect("DL:13,81,20,25,14,14,00,00,00" in board.driver_writes).to_be_true()

        # A and C suffix coils wrap System11Driver; non-suffixed ones stay FASTDriver
        expect(isinstance(machine.coils["c_outhole"].hw_driver, System11Driver)).to_be_true()
        expect(machine.coils["c_outhole"].hw_driver.side).to_equal("A")
        expect(machine.coils["c_trough_eject"].hw_driver.side).to_equal("A")
        expect(machine.coils["f_flasher"].hw_driver.side).to_equal("C")
        base_drv = machine.coils["c_outhole"].hw_driver.platform_driver
        expect(isinstance(base_drv, FASTDriver)).to_be_true()
        expect(
            isinstance(machine.coils["c_ac_relay"].hw_driver, System11Driver)
        ).to_be_false()

        # Unwired coil stays on the unwired stand-in, never reaches the overlay
        unwired = machine.coils["c_unwired"].hw_driver
        expect(isinstance(unwired, SimDriver)).to_be_true()
        expect(machine.platform_for(machine.coils["c_unwired"])).to_be(machine.unwired)

        # Matrix lamp and GI string are single-channel FAST lights
        matrix_drv = machine.lights["l_frenzy"].hw_drivers["white"][0]
        gi_drv = machine.lights["l_gi"].hw_drivers["white"][0]
        expect(isinstance(matrix_drv, FASTMatrixLight)).to_be_true()
        expect(isinstance(gi_drv, FASTGIString)).to_be_true()

    def it_drives_matrix_and_gi_lights_from_modes_and_code(machine_rig):
        rig = machine_rig
        machine = rig.machine
        board = rig.board
        board.lamp_writes.clear()
        machine.lights["l_frenzy"].on()
        machine.lights["l_gi"].on()
        rig.advance(0.05)
        expect("L1:01,FF" in board.lamp_writes).to_be_true()  # L12 -> 0x01
        expect("GI:00,FF" in board.gi_writes).to_be_true()

        machine.lights["l_frenzy"].off()
        machine.lights["l_gi"].off()
        rig.advance(0.05)
        expect(board.lamp_writes[-1]).to_equal("L1:01,00")
        expect(board.gi_writes[-1]).to_equal("GI:00,00")

    def it_reports_switches_from_serial_bytes_with_matching_platform_identity(machine_rig):
        rig = machine_rig
        machine = rig.machine
        hw_hex = machine.switches["s_target"].hw.hw_number
        _switch_from_wire(rig, hw_hex, True)  # serial -L:<hex> for s_target
        expect(machine.switches["s_target"].state).to_equal(1)
        _switch_from_wire(rig, hw_hex, False)
        expect(machine.switches["s_target"].state).to_equal(0)

    def it_switches_the_ac_relay_via_fast_virtual_relay_switch_and_prefers_c_in_game(machine_rig):
        rig = machine_rig
        machine = rig.machine
        over = machine.system11
        expect(over.a_side_enabled).to_be_true()

        # Game wants C side (Swords posts prefer_c_side on game_will_start)
        machine.events.post("prefer_c_side")
        rig.advance(0)
        expect(over.prefer_a_side).to_be_false()

        # Relay energize command TL:13,03 goes out; C not live until s_ac_relay reports closed
        machine.events.post("game_will_start")  # also default prefer_c if any
        rig.advance(0.05)
        expect(rig.board.msg_history).to_contain("TL:13,03")

        _switch_from_wire(rig, "20", True)  # s_ac_relay (0x20) active
        expect(over.c_side_enabled).to_be_true()

        # Flasher on C side pulses straight through while on C
        before = list(rig.board.msg_history)
        machine.coils["f_flasher"].pulse()
        rig.advance(0.05)
        expect(rig.board.msg_history).not_to_equal(before)

        # Back to A at game end
        machine.events.post("prefer_a_side")
        rig.advance(0.05)
        expect(rig.board.msg_history).to_contain("TL:13,02")
        _switch_from_wire(rig, "20", False)
        expect(over.a_side_enabled).to_be_true()

    def it_sets_flipper_and_sling_rules_through_the_overlay_on_non_switched_coils(machine_rig):
        rig = machine_rig
        machine = rig.machine
        board = rig.board
        board.driver_writes.clear()
        board.trigger_writes.clear()
        machine.events.post("ball_started")  # enables flippers and slings on default events
        rig.advance(0.05)
        # Sling c26 is driver 0x19, flipper fllm is 0x22: rules written directly to FAST
        sling_dl = machine.coils["c_left_sling"].hw_driver.hw_number
        flip_dl = machine.coils["c_left_flipper"].hw_driver.hw_number
        wires = board.driver_writes + board.trigger_writes
        sling_prefixes = (f"DL:{sling_dl},", f"TL:{sling_dl},")
        flip_prefixes = (f"DL:{flip_dl},", f"TL:{flip_dl},")
        expect(any(w.startswith(sling_prefixes) for w in wires)).to_be_true()
        expect(any(w.startswith(flip_prefixes) for w in wires)).to_be_true()

    def it_refuses_hardware_rules_on_a_c_switched_autofire_coil(machine_rig):
        rig = machine_rig
        ac = rig.machine.autofire_coils["bad_saucer"]
        with pytest.raises(ConfigError, match="A/C-switched coils"):
            ac.enable()
        expect(ac.is_enabled).to_be_false()

    def it_stops_the_overlay_and_platform_cleanly(machine_rig):
        rig = machine_rig
        machine = rig.machine
        over = machine.system11
        expect(over.tick_timer is not None).to_be_true()
        machine.stop("spec done")
        expect(over.tick_timer).to_be_none()
        expect(over.events).to_be_none()
        expect(machine.platform.serial_connections).to_equal({})


def describe_system11_on_other_platforms():
    def it_is_ignored_on_simulated_platforms(tmp_path):
        folder = basic_machine(
            tmp_path,
            edit=lambda c: c.update({"system11": {"ac_relay_driver": "c_trough_eject"}}),
        )
        rig = GameRig(folder)
        try:
            expect(rig.machine.system11).to_be_none()
            rig.start_game()
            expect(rig.machine.game is not None).to_be_true()
        finally:
            rig.stop()

    def it_is_refused_on_non_fast_real_hardware():
        machine = SimpleNamespace(
            config=SimpleNamespace(section=lambda name: {"ac_relay_driver": "c1"})
        )
        with pytest.raises(ConfigError, match="hardware: platform: fast"):
            create_system11(machine, object())

    def it_is_none_for_an_empty_section_on_any_platform():
        machine = SimpleNamespace(config=SimpleNamespace(section=lambda name: {}))
        expect(create_system11(machine, object())).to_be_none()

    def it_covers_coil_platform_helper_for_unwired_and_none(tmp_path):
        # Direct unit check on _coil_platform (unwired with overlay present goes to unwired)
        from vukery.core.devices import _coil_platform

        overlay_marker = object()
        unwired_platform = SimpleNamespace(configure_driver=lambda *a: SimpleNamespace())
        machine = SimpleNamespace(
            system11=overlay_marker, unwired=unwired_platform, platform=unwired_platform
        )
        cfg_unwired = CoilConfig.from_yaml("c_x", {"number": "1", "is_wired": False})
        cfg_wired = CoilConfig.from_yaml("c_y", {"number": "2"})
        coil_unwired = Coil(cfg_unwired, machine.unwired, 255)
        expect(_coil_platform(machine, coil_unwired.config)).to_be(unwired_platform)
        coil_wired = Coil(cfg_wired, machine.platform, 255)
        expect(_coil_platform(machine, coil_wired.config)).to_be(overlay_marker)
