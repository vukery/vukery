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
    def __init__(self, port: Any = None, error: OSError | None = None):
        self.port = port
        self.error = error
        self.tasks: list[asyncio.Task[Any]] = []

    async def open_serial(self, port: str, baud: int) -> Any:
        if self.error is not None:
            raise self.error
        return self.port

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
