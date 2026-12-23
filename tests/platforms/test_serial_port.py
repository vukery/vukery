"""Real serial ports, tested on a pseudo-terminal: a real serial device, with the board's end in
the spec."""

import asyncio
import os
import pty

import pytest

from vukery.platforms.serial_port import list_serial_ports, open_serial, usb_drivers
from vukery.testing import expect

BAUD = 115200   # a pseudo-terminal takes standard speeds; the Nano's 921600 needs a real port


@pytest.fixture
def board():
    """(our end's path, the board's end as a file descriptor)."""
    board_end, our_end = pty.openpty()
    path = os.ttyname(our_end)
    yield path, board_end
    os.close(board_end)
    os.close(our_end)


def _run(coroutine):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coroutine)
    finally:
        loop.close()


def describe_a_serial_port():
    def it_reads_what_the_board_sends(board):
        path, board_end = board

        async def talk():
            port = await open_serial(path, BAUD)
            os.write(board_end, b"ID:NET FP-CPU-002-2 02.13\r")
            data = await asyncio.wait_for(port.read(100), timeout=2)
            port.close()
            return data

        expect(_run(talk())).to_equal(b"ID:NET FP-CPU-002-2 02.13\r")

    def it_reads_no_more_than_asked_and_keeps_the_rest(board):
        path, board_end = board

        async def talk():
            port = await open_serial(path, BAUD)
            os.write(board_end, b"WD:P\rWD:P\r")
            await asyncio.sleep(0.1)
            first = await port.read(5)
            second = await port.read(100)
            port.close()
            return first, second

        expect(_run(talk())).to_equal((b"WD:P\r", b"WD:P\r"))

    def it_writes_to_the_board(board):
        path, board_end = board

        async def talk():
            port = await open_serial(path, BAUD)
            port.write(b"ID:\r")
            port.close()

        _run(talk())
        expect(os.read(board_end, 100)).to_equal(b"ID:\r")

    def it_says_why_a_port_wont_open():
        with pytest.raises(OSError, match="nope"):
            _run(open_serial("/dev/nope", BAUD))

    def it_stops_a_waiting_read_when_closed(board):
        path, _ = board

        async def talk():
            port = await open_serial(path, BAUD)
            reading = asyncio.ensure_future(port.read(10))
            await asyncio.sleep(0.05)
            port.close()
            with pytest.raises(OSError, match="closed"):
                await reading

        _run(talk())


def describe_listing_ports():
    def it_lists_what_the_os_sees():
        ports = list_serial_ports()
        expect(isinstance(ports, list)).to_be_true()


def describe_usb_drivers():
    def it_names_the_drivers_that_have_a_device(tmp_path):
        device = tmp_path / "1-6"
        device.mkdir()
        (device / "idVendor").write_text("04b4\n")
        (device / "idProduct").write_text("0002\n")
        (tmp_path / "drivers" / "cytherm").mkdir(parents=True)
        (tmp_path / "drivers" / "cdc_acm").mkdir()
        for number, driver in ((0, "cytherm"), (1, "cdc_acm"), (2, None)):
            interface = tmp_path / f"1-6:1.{number}"
            interface.mkdir()
            if driver:
                (interface / "driver").symlink_to(tmp_path / "drivers" / driver)

        expect(usb_drivers(0x04B4, 0x0002, tmp_path)).to_equal({"cytherm", "cdc_acm"})
        expect(usb_drivers(0x0483, 0x5740, tmp_path)).to_equal(set())

    def it_finds_none_without_sys(tmp_path):
        expect(usb_drivers(0x04B4, 0x0002, tmp_path / "missing")).to_equal(set())


def describe_a_serial_port_going_wrong():
    def it_fails_a_read_once_the_port_errors(board):
        import serial

        path, board_end = board

        async def talk():
            port = await open_serial(path, BAUD)

            def unplugged(n):
                raise serial.SerialException("readiness to read but returned no data")

            port.port.read = unplugged
            os.write(board_end, b"WD:P\r")
            with pytest.raises(OSError, match="returned no data"):
                await asyncio.wait_for(port.read(100), timeout=2)
            port.close()

        _run(talk())

    def it_fails_a_write_that_doesnt_go(board):
        import serial

        path, _ = board

        async def talk():
            port = await open_serial(path, BAUD)

            def unplugged(data):
                raise serial.SerialException("write failed")

            port.port.write = unplugged
            with pytest.raises(OSError, match="write failed"):
                port.write(b"WD:1\r")
            port.close()

        _run(talk())

    def it_says_its_closed_and_closes_once(board):
        path, _ = board

        async def talk():
            port = await open_serial(path, BAUD)
            port.close()
            port.close()
            with pytest.raises(OSError, match="is closed"):
                await port.read(1)

        _run(talk())
