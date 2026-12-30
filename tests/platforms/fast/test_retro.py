"""FAST Retro controllers (``sys11``, like Swords of Vengeance's System 11). MPF's scenario runs
as ``wpc95``; vukery runs it as ``sys11``, as it has no WPC game yet.

Uses MPF's ``test_Fast_Retro.py`` expected wire traffic and ``retro.yaml`` (imported
verbatim), plus a ``sys11`` board wired with Swords of Vengeance's own numbers.
"""

import ast
import asyncio

import pytest

from tests.mpf_ported.fast.mock_fast import MockFastNetRetro
from tests.platforms.fast.rig import MPF_FAST, FakeHost, FastRig
from vukery.core.errors import ConfigError, HardwareError
from vukery.devices.coil import Coil, CoilConfig
from vukery.platforms.fast import fast_defines
from vukery.platforms.fast.communicators.net_retro import FastNetRetroCommunicator
from vukery.platforms.fast.config import FastConfig
from vukery.platforms.fast.fast import FastHardwarePlatform
from vukery.platforms.fast.fast_light import SoftwareFade
from vukery.platforms.interfaces import DriverConfig, SwitchConfig
from vukery.testing import expect


def _mpf_startup() -> dict[str, str]:
    """The ``expected_commands`` table in MPF's ``test_Fast_Retro.py``."""
    tree = ast.parse((MPF_FAST / "test_Fast_Retro.py").read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "create_expected_commands":
            dicts = [n for n in ast.walk(node) if isinstance(n, ast.Dict)]
            return ast.literal_eval(dicts[0])
    raise LookupError("No create_expected_commands in test_Fast_Retro.py")


def _mock_retro(controller: str = "sys11") -> MockFastNetRetro:
    board = MockFastNetRetro(None)
    board.autorespond_commands[f"CH:{fast_defines.HARDWARE_KEY[controller]},FF"] = "CH:P"
    board.autorespond_commands["WD:3E8"] = "WD:P"  # vukery's default watchdog is 1000 ms
    return board


@pytest.fixture
def rig():
    retro = FastRig(
        "retro.yaml",
        boards={"com3": _mock_retro()},
        expected={"com3": _mpf_startup()},
    )
    retro.start()
    yield retro
    retro.stop()


def _sends(rig, commands, act):
    rig.expect("com3", dict(commands))
    act()
    rig.settle()
    expect(rig.unsent("com3")).to_equal({})


def describe_fast_retro_mpf():
    def it_sends_every_startup_command_mpf_expects(rig):  # MPF: TestFastRetro.setUp
        expect(rig.unsent("com3")).to_equal({})
        expect(rig.platform.is_retro).to_be_true()
        expect(rig.platform.machine_type).to_equal("sys11")
        expect(len(rig.platform.io_boards)).to_equal(1)
        board = rig.platform.io_boards[0]
        expect(board.switch_count).to_equal(96)
        expect(board.driver_count).to_equal(48)
        expect(rig.platform.io_boards_by_name["retro"]).to_be(board)
        expect(board.get_description_string()).to_contain("FP-RETRO-I/O")
        expect("Board 0 - Model: FP-RETRO-I/O" in rig.platform.get_info_string()).to_be_true()

    def it_lists_l1_p_and_gi_p_as_ignored(rig):
        comm = rig.platform.serial_connections["net"]
        expect(comm.IGNORED_MESSAGES).to_contain("L1:P")
        expect(comm.IGNORED_MESSAGES).to_contain("GI:P")


def describe_retro_matrix_lights():
    def it_turns_a_matrix_light_on_off_and_to_a_brightness(rig):  # MPF: test_matrix_lights
        lamp = rig.lights["test_pdb_light"]  # L54 -> RETRO_LIGHT_MAP '23'
        _sends(rig, {"L1:23,FF": "L1:P"}, lamp.on)
        _sends(rig, {"L1:23,80": "L1:P"}, lambda: lamp.color("808080"))
        _sends(rig, {"L1:23,00": "L1:P"}, lamp.off)

def _auto_bright(board, prefix: str) -> None:
    """Answer every brightness command for ``prefix`` (e.g. ``L1:23``) with its ``:P`` ack."""
    for level in range(256):
        board.autorespond_commands[f"{prefix},{level:02X}"] = f"{prefix[:2]}:P"


def describe_retro_fades():
    def it_fades_a_matrix_light_over_time_and_finishes_on_target(rig):
        lamp = rig.lights["test_pdb_light"]
        board = rig.boards["com3"]
        _auto_bright(board, "L1:23")
        lamp.off()
        rig.settle()
        board.msg_history.clear()
        lamp.color("ffffff", fade_ms=120)
        rig.settle(0.07)
        steps = [m for m in board.msg_history if m.startswith("L1:23,")]
        expect(len(steps)).to_be_greater_than(2)
        expect(steps[-1]).not_to_equal("L1:23,FF")

        rig.expect("com3", {"L1:23,FF": "L1:P"})
        rig.settle(0.15)
        expect(rig.unsent("com3")).to_equal({})

    def it_replaces_a_running_fade_without_leftover_steps(rig):
        lamp = rig.lights["test_pdb_light"]
        board = rig.boards["com3"]
        _auto_bright(board, "L1:23")
        lamp.color("ffffff", fade_ms=200)
        rig.settle(0.05)
        board.msg_history.clear()
        lamp.off()  # cancels the fade's scheduled call and sends 00 once
        rig.settle(0.3)
        lamp_lines = [m for m in board.msg_history if m.startswith("L1:")]
        expect(lamp_lines).to_equal(["L1:23,00"])

    def it_sets_a_past_target_immediately_and_orders_by_number(rig):
        lamp = rig.lights["test_pdb_light"]
        channel = lamp.hw_drivers["white"][0]
        now = rig.host.now()
        _auto_bright(rig.boards["com3"], "L1:23")
        channel.set_fade(0.0, now - 1, 128 / 255, now)
        rig.settle()
        other = type(channel)("24", rig.platform, 33)
        expect(channel.get_board_name()).to_equal("FAST Retro (SYS11)")
        expect(channel < other).to_be_true()
        other.number = "10"
        expect(channel < other).to_be_false()

    def it_names_non_retro_boards_by_driver_index(rig):
        from types import SimpleNamespace

        from vukery.platforms.fast.fast_light import FASTMatrixLight

        fake = SimpleNamespace(
            is_retro=False,
            host=rig.host,
            serial_connections={"net": SimpleNamespace(send_and_forget=lambda m: None)},
            io_boards={
                0: SimpleNamespace(node_id=0, driver_count=4),
                1: SimpleNamespace(node_id=1, driver_count=8),
            },
        )
        assert_right = FASTMatrixLight("05", fake, 33)
        outside = FASTMatrixLight("50", fake, 33)
        expect(assert_right.get_board_name()).to_equal("FAST Board 1")
        expect(outside.get_board_name()).to_equal("FAST Unknown Board")

    def it_has_an_abstract_set_brightness_on_the_base(rig):
        base = SoftwareFade("00", rig.host, 33, "base_fade_test")
        with pytest.raises(NotImplementedError):
            base.set_brightness(0.5)


def describe_retro_gi_lights():
    def it_turns_gi_on_and_off_at_brightness(rig):  # MPF: test_gi_lights
        gi = rig.lights["test_gi"]  # G01 -> RETRO_GI_MAP '00'
        _sends(rig, {"GI:00,FF": "GI:P"}, gi.on)
        _sends(rig, {"GI:00,80": "GI:P"}, lambda: gi.color("808080"))
        _sends(rig, {"GI:00,00": "GI:P"}, gi.off)

    def it_fades_gi_and_maps_higher_strings(rig):
        gi = rig.lights["test_gi"]
        channel = gi.hw_drivers["white"][0]
        expect(channel.get_board_name()).to_equal("FAST Retro")
        board = rig.boards["com3"]
        board.expected_commands = {}
        _auto_bright(board, "GI:00")
        board.msg_history.clear()
        channel.set_fade(0.0, rig.host.now(), 1.0, rig.host.now() + 0.1)
        rig.settle(0.2)
        expect(board.msg_history[-1]).to_equal("GI:00,FF")
        other = type(channel)("01", rig.platform, 33)
        expect(channel < other).to_be_true()

        parsed = rig.platform.parse_light_number_to_channels("g08", "gi")
        expect(parsed).to_equal([{"number": "07"}])

    def it_refuses_unknown_retro_light_and_gi_numbers(rig):
        with pytest.raises(ConfigError, match="Could not find GI G99"):
            rig.platform.parse_light_number_to_channels("G99", "gi")
        with pytest.raises(ConfigError, match="Could not find light L99"):
            rig.platform.parse_light_number_to_channels("L99", "matrix")
        with pytest.raises(ConfigError, match="light subtype"):
            rig.platform.parse_light_number_to_channels("1", "dmx")
        with pytest.raises(ConfigError, match="light subtype"):
            rig.platform.configure_light("23", "dmx")


def describe_retro_numbers():
    @pytest.mark.parametrize(
        ("number", "index"),
        [
            ("S11", 0),
            ("s12", 1),
            ("S81", 0x38),
            ("SD1", 0x50),
            ("DIP1", 0x58),
            ("DIP3", 0x5A),
            ("DIP5", 0x5C),
            ("DIP8", 0x5F),
            ("SF1", 0x58),
        ],
    )
    def it_maps_retro_switches(rig, number, index):
        sw = rig.platform.configure_switch(number, SwitchConfig(name="s", invert=False), {})
        expect(sw.number).to_equal(index)

    def it_refuses_unknown_retro_switches(rig):
        with pytest.raises(ConfigError, match="Could not find switch S99"):
            rig.platform.configure_switch("S99", SwitchConfig(name="s"), {})
        with pytest.raises(ConfigError, match="Switch needs a number"):
            rig.platform.configure_switch("", SwitchConfig(name="s"), {})

    @pytest.mark.parametrize(
        ("number", "index"),
        [
            ("C01", 0),
            ("c20", 0x13),
            ("C32", 0x1F),
            ("C33", 0x24),
            ("C44", 0x2F),
            ("flrm", 0x20),
            ("flrh", 0x21),
            ("fllm", 0x22),
            ("fllh", 0x23),
            ("furm", 0x24),
            ("furh", 0x25),
            ("fulm", 0x26),
            ("fulh", 0x27),
        ],
    )
    def it_maps_retro_drivers(rig, number, index):
        cfg = DriverConfig(name="c", default_pulse_ms=10)
        driver = rig.platform.configure_driver(cfg, number, None)
        expect(driver.number).to_equal(index)
        expect(driver.hw_number).to_equal(f"{index:02X}")

    def it_refuses_unknown_retro_drivers(rig):
        with pytest.raises(ConfigError, match="Could not find Retro driver C99"):
            rig.platform.configure_driver(DriverConfig(name="c"), "C99", None)

    def it_parses_non_retro_matrix_and_gi_numbers():
        platform = FastHardwarePlatform(
            None, FastConfig.from_yaml({"net": {"controller": "nano", "port": "/dev/null"}})
        )
        expect(platform.is_retro).to_be_false()
        expect(platform.parse_light_number_to_channels("35", "matrix")).to_equal(
            [{"number": "23"}]
        )
        expect(platform.parse_light_number_to_channels("7", "gi")).to_equal(
            [{"number": "07"}]
        )
        expect(len(platform.parse_light_number_to_channels("3-24", None))).to_equal(3)
        with pytest.raises(HardwareError, match="no connection to a NET"):
            platform.configure_light("23", "matrix")
        with pytest.raises(HardwareError, match="no connection to a NET"):
            platform.configure_light("00", "gi")

    def it_refuses_expansion_board_leds(rig):
        with pytest.raises(ConfigError, match="expansion board"):
            rig.platform.configure_light("300-0", None)


def describe_retro_rules():
    def it_sets_and_clears_a_pulse_rule_on_retro(rig):
        _sends(rig, {"TL:10,00,28": "TL:P"}, lambda: rig.enable_autofire("ac_baseline"))
        _sends(rig, {"TL:10,02": "TL:P"}, lambda: rig.disable_autofire("ac_baseline"))


def _shutdown(loop, platform) -> None:
    """Stop the platform and its tasks, as ``FastRig.stop`` does (never gather in a task)."""
    platform.stop()
    pending = [t for t in asyncio.all_tasks(loop) if not t.done()]
    for task in pending:
        task.cancel()
    if pending:
        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
    loop.close()


@pytest.mark.parametrize("controller", ["sys11"])
def test_controller_types_connect(controller):
    loop = asyncio.new_event_loop()
    board = _mock_retro(controller)
    host = FakeHost(loop, {"com3": board})
    platform = FastHardwarePlatform(
        host, FastConfig.from_yaml({"net": {"controller": controller, "port": "com3"}})
    )
    try:
        loop.run_until_complete(platform.initialize())
        expect(platform.is_retro).to_be_true()
        expect(f"CH:{fast_defines.HARDWARE_KEY[controller]},FF" in board.msg_history).to_be_true()
        comm = platform.serial_connections["net"]
        expect(isinstance(comm, FastNetRetroCommunicator)).to_be_true()
    finally:
        _shutdown(loop, platform)


def describe_fast_sys11():
    """Swords of Vengeance's ``controller: sys11`` board and A/C relay coil on FAST."""

    @pytest.fixture
    def sys11():
        loop = asyncio.new_event_loop()
        board = _mock_retro("sys11")
        host = FakeHost(loop, {"com3": board})
        platform = FastHardwarePlatform(
            host, FastConfig.from_yaml({"net": {"controller": "sys11", "port": "com3"}})
        )
        loop.run_until_complete(platform.initialize())

        switches = {}
        for name, number in (("s_ac_relay", "s51"), ("s_start", "s11"), ("s_menu", "DIP3")):
            sw = platform.configure_switch(number, SwitchConfig(name=name), None)
            switches[name] = sw
            host.add_switch(name, sw.number, False)

        relay = Coil(
            CoilConfig.from_yaml(
                "c_ac_relay",
                {"number": "c20", "default_hold_power": 1.0, "max_hold_power": 1.0},
            ),
            platform,
            25500,
        )
        board.expected_commands = {}
        yield loop, platform, board, host, switches, relay
        _shutdown(loop, platform)

    def it_connects_with_ch_1100_and_registers_its_fake_io_board(sys11):
        _, platform, board, _, switches, relay = sys11
        comm = platform.serial_connections["net"]
        expect(isinstance(comm, FastNetRetroCommunicator)).to_be_true()
        expect(platform.machine_type).to_equal("sys11")
        expect("CH:1100,FF" in board.msg_history).to_be_true()
        expect(switches["s_ac_relay"].number).to_equal(0x20)  # S51 -> 0x20
        expect(switches["s_start"].number).to_equal(0x00)  # S11 -> 0x00
        expect(switches["s_menu"].number).to_equal(0x5A)  # DIP3 -> 0x5A
        expect(relay.hw_driver.hw_number).to_equal("13")  # C20 -> 0x13

    def it_sets_the_ac_relay_driver_to_mode_25_and_triggers_it(sys11):
        loop, _, board, _, switches, relay = sys11
        relay_sw = switches["s_ac_relay"]
        board.expected_commands = {"DL:13,81,20,25,14,14,00,00,00": "DL:P"}
        relay.hw_driver.set_relay(relay_sw, 20, 20)
        loop.run_until_complete(asyncio.sleep(0.05))
        expect(board.expected_commands).to_equal({})
        expect(relay.hw_driver.current_driver_config.mode).to_equal("25")

        board.expected_commands = {"TL:13,03": ""}
        relay.enable()
        loop.run_until_complete(asyncio.sleep(0.05))
        expect(board.expected_commands).to_equal({})
        expect(relay.hw_driver.current_driver_config.mode).to_equal("25")

        board.expected_commands = {"TL:13,02": ""}
        relay.disable()
        loop.run_until_complete(asyncio.sleep(0.05))
        expect(board.expected_commands).to_equal({})

    def it_reports_relay_switch_events_from_the_board(sys11):
        loop, platform, board, host, _, _ = sys11
        board.queue.insert(0, "-L:20")  # relay switch closes (C side): -L:<hex>
        board.queue.insert(0, "/L:20")  # relay switch opens (A side): /L:<hex>
        loop.run_until_complete(asyncio.sleep(0.05))
        states = [state for name, state in host.switch_events if name == "s_ac_relay"]
        expect(states[-2:]).to_equal([1, 0])
        expect(host.switch_states["s_ac_relay"]).to_equal(0)
        expect(platform.parse_light_number_to_channels("l12", "matrix")).to_equal(
            [{"number": "01"}]
        )
