"""A game's own serial ports (serial_ports:): game code writes, the environment decides whether
the real port opens."""

import asyncio
import os
import pty
from typing import Any

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.core.machine import Machine
from vukery.core.serial_ports import GameSerialPort, SerialPortConfig
from vukery.platforms.interfaces import SerialPortInfo
from vukery.testing import GameRig, expect

BAUD = 115200   # a pseudo-terminal takes standard speeds

SCORE_DISPLAYS = '''
    from vukery import Mode, on


    class ScoreDisplays(Mode):
        start_on = "reset_complete"
        game_mode = False

        @on.event("player_score")
        def show_score(self, value=0, **_):
            self.serial_port("score_displays").write(f"{value}\\n".encode())
'''


def _ports(port: str = "/dev/vukery-nothing-here"):
    def edit(config: dict[str, Any]) -> None:
        config["serial_ports"] = {"score_displays": {"port": port, "baud": BAUD}}

    return edit


@pytest.fixture
def board():
    """(our end's path, the board's end as a file descriptor)."""
    board_end, our_end = pty.openpty()
    yield os.ttyname(our_end), board_end
    os.close(board_end)
    os.close(our_end)


class _BrokenPort:
    """A port that was unplugged: writing fails."""

    def __init__(self) -> None:
        self.writes = 0

    def write(self, data: bytes) -> None:
        self.writes += 1
        raise OSError("unplugged")

    async def read(self, n: int) -> bytes:
        await asyncio.Event().wait()
        return b""

    def close(self) -> None:
        pass


class _Host:
    def __init__(
        self,
        port: Any = None,
        error: OSError | None = None,
        attached: list[SerialPortInfo] | None = None,
    ):
        self.port = port
        self.error = error
        self.attached = attached or []
        self.opened: list[str] = []
        self.tasks: list[asyncio.Task[Any]] = []

    async def open_serial(self, port: str, baud: int) -> Any:
        if self.error is not None:
            raise self.error
        self.opened.append(port)
        return self.port

    def list_serial_ports(self) -> list[SerialPortInfo]:
        return self.attached

    def create_task(self, coro: Any) -> asyncio.Task[Any]:
        task = asyncio.get_running_loop().create_task(coro)
        self.tasks.append(task)
        return task


def _run(coroutine: Any) -> Any:
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coroutine)
    finally:
        loop.close()


def describe_serial_ports():
    def describe_the_config():
        def it_defaults_the_baud():
            config = SerialPortConfig.from_yaml("score_displays", {"port": "/dev/ttyUSB0"})

            expect(config.baud).to_equal(115200)

        def it_needs_a_port():
            with pytest.raises(ConfigError, match="score_displays: needs a port"):
                SerialPortConfig.from_yaml("score_displays", {"baud": 9600})

        def it_reads_a_usb_id_for_port_auto():
            config = SerialPortConfig.from_yaml(
                "score_displays",
                {"port": "auto", "usb_id": "2341:0043"},
            )

            expect(config.usb_id).to_equal((0x2341, 0x0043))
            expect(config.shown).to_equal("USB 2341:0043")

        def it_needs_a_usb_id_for_port_auto():
            with pytest.raises(ConfigError, match="port: auto needs the board's usb_id"):
                SerialPortConfig.from_yaml("score_displays", {"port": "auto"})

        def it_refuses_a_usb_id_with_a_named_port():
            with pytest.raises(ConfigError, match="usb_id is for port: auto"):
                SerialPortConfig.from_yaml(
                    "score_displays",
                    {"port": "/dev/ttyACM0", "usb_id": "2341:0043"},
                )

        def it_refuses_a_usb_id_that_isnt_vendor_and_product():
            for wrong in ("2341", "2341:43", 140460, "arduino:uno"):
                with pytest.raises(ConfigError, match="isn't vendor:product in hex"):
                    SerialPortConfig.from_yaml(
                        "score_displays",
                        {"port": "auto", "usb_id": wrong},
                    )

        def it_reads_an_unquoted_usb_id_from_yaml():
            import yaml

            data = yaml.safe_load("port: auto\nusb_id: 2341:0043\n")
            config = SerialPortConfig.from_yaml("score_displays", data)

            expect(config.usb_id).to_equal((0x2341, 0x0043))

        def it_refuses_settings_it_doesnt_take():
            with pytest.raises(ConfigError, match="not supported: debug"):
                SerialPortConfig.from_yaml("score_displays", {"port": "/dev/x", "debug": True})

    def describe_in_test():
        def it_never_opens_the_port_and_keeps_what_was_written(tmp_path):
            folder = basic_machine(
                tmp_path,
                edit=_ports(),
                files={"modes/score_displays/mode.py": SCORE_DISPLAYS},
            )
            game = GameRig(folder)
            try:
                game.start_game()
                game.switch("s_left_sling")

                port = game.serial_port("score_displays")
                expect(port.is_open).to_be_false()
                expect(port).to_have_written(b"10\n", times=1)
                expect(port).not_to_have_written(b"20\n")
            finally:
                game.stop()

        def it_names_the_ports_it_has(tmp_path):
            game = GameRig(basic_machine(tmp_path, edit=_ports()))
            try:
                with pytest.raises(ConfigError, match=r"No serial port 'dmd'.*score_displays"):
                    game.serial_port("dmd")
            finally:
                game.stop()

    def describe_in_development():
        def it_doesnt_open_the_port_without_dash_dash_hardware(tmp_path):
            machine = Machine.from_folder(basic_machine(tmp_path, edit=_ports()), env="development")
            try:
                machine.loop.run_until_complete(machine.start())

                expect(machine.serial_port("score_displays").is_open).to_be_false()
            finally:
                machine.stop()
                machine.loop.close()

        def it_opens_the_port_with_dash_dash_hardware(tmp_path, board):
            path, board_end = board
            folder = basic_machine(tmp_path, edit=_ports(path))
            machine = Machine.from_folder(folder, env="development", hardware=True)
            try:
                machine.loop.run_until_complete(machine.start())
                port = machine.serial_port("score_displays")
                port.write(b"HELLO\n")

                expect(port.is_open).to_be_true()
                expect(os.read(board_end, 100)).to_equal(b"HELLO\n")
                expect(port.written).to_equal([])
            finally:
                machine.stop()
                machine.loop.close()

        def it_wont_start_without_the_port_with_dash_dash_hardware(tmp_path):
            folder = basic_machine(tmp_path, edit=_ports())
            machine = Machine.from_folder(folder, env="development", hardware=True)
            try:
                with pytest.raises(ConfigError, match="score_displays: can't open"):
                    machine.loop.run_until_complete(machine.start())
            finally:
                machine.loop.close()

    def describe_port_auto():
        def _auto() -> GameSerialPort:
            config = SerialPortConfig.from_yaml(
                "score_displays",
                {"port": "auto", "usb_id": "2341:0043"},
            )
            return GameSerialPort(config)

        def it_opens_the_one_port_with_the_usb_id():
            host = _Host(
                _BrokenPort(),
                attached=[
                    SerialPortInfo("/dev/ttyACM1", 0x04B4, 0x0002),
                    SerialPortInfo("/dev/ttyACM3", 0x2341, 0x0043),
                ],
            )

            _run(_auto().open(host))

            expect(host.opened).to_equal(["/dev/ttyACM3"])

        def it_says_when_the_board_isnt_there():
            host = _Host(attached=[SerialPortInfo("/dev/ttyACM1", 0x04B4, 0x0002)])

            with pytest.raises(ConfigError, match="found no USB 2341:0043. Is it connected"):
                _run(_auto().open(host))

        def it_asks_for_the_port_when_there_are_several():
            host = _Host(
                attached=[
                    SerialPortInfo("/dev/ttyACM3", 0x2341, 0x0043),
                    SerialPortInfo("/dev/ttyACM4", 0x2341, 0x0043),
                ],
            )

            with pytest.raises(ConfigError, match=r"several .*ttyACM3, /dev/ttyACM4"):
                _run(_auto().open(host))

    def describe_a_port_that_fails():
        def it_goes_on_without_the_board():
            broken = _BrokenPort()
            port = GameSerialPort(SerialPortConfig("score_displays", "/dev/x"))

            async def play() -> None:
                await port.open(_Host(broken))
                port.write(b"1\n")
                port.write(b"2\n")
                port.close()

            _run(play())

            expect(broken.writes).to_equal(1)
            expect(port.is_open).to_be_false()

        def it_reads_and_drops_what_the_board_sends(board):
            path, board_end = board
            port = GameSerialPort(SerialPortConfig("score_displays", path, BAUD))

            async def talk() -> None:
                from vukery.platforms.serial_port import open_serial

                class _RealHost(_Host):
                    async def open_serial(self, port: str, baud: int) -> Any:
                        return await open_serial(port, baud)

                await port.open(_RealHost())
                os.write(board_end, b"OK\n")
                await asyncio.sleep(0.1)
                port.write(b"0\n")
                port.close()

            _run(talk())

            expect(os.read(board_end, 100)).to_equal(b"0\n")
