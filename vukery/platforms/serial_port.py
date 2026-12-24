"""Real serial ports, for real hardware (pyserial, as MPF uses).

A port is read through the event loop (``add_reader``), so the game never
waits on the serial line. Linux and macOS.
"""

import asyncio
from collections.abc import Callable
from pathlib import Path

import serial
from serial.tools import list_ports

from vukery.core.log import Logs
from vukery.platforms.interfaces import SerialPortInfo


class RealSerialPort(Logs):
    """An open serial port: ``write`` bytes, ``await read(n)`` bytes, ``close``."""

    def __init__(self, port: serial.Serial, loop: asyncio.AbstractEventLoop):
        self.configure_logging("platforms.serial")
        self.port = port
        self.name = port.port or "?"
        self._loop = loop
        self._buffer = bytearray()
        self._waiting: asyncio.Future[None] | None = None
        self._error: OSError | None = None
        self._closed = False
        loop.add_reader(port.fileno(), self._readable)

    def _readable(self) -> None:
        try:
            data = self.port.read(self.port.in_waiting or 1)
        except (OSError, serial.SerialException) as e:   # unplugged
            self._fail(OSError(f"{self.name}: {e}"))
            return
        self._buffer += data
        self._wake()

    def _fail(self, error: OSError) -> None:
        self.error_log("%s", error)
        self._error = error
        self._stop_reading()
        self._wake()

    def _wake(self) -> None:
        if self._waiting is not None and not self._waiting.done():
            self._waiting.set_result(None)

    async def read(self, n: int) -> bytes:
        """Up to ``n`` bytes, once there's at least one."""
        while not self._buffer:
            if self._error is not None:
                raise self._error
            if self._closed:
                raise OSError(f"{self.name} is closed")
            self._waiting = self._loop.create_future()
            await self._waiting
        data = bytes(self._buffer[:n])
        del self._buffer[:n]
        return data

    def write(self, data: bytes) -> None:
        try:
            self.port.write(data)
        except (OSError, serial.SerialException) as e:
            error = OSError(f"{self.name}: {e}")
            self._fail(error)
            raise error from e

    def _stop_reading(self) -> None:
        if not self._closed:
            try:
                self._loop.remove_reader(self.port.fileno())
            except (OSError, ValueError, serial.SerialException):
                pass

    def close(self) -> None:
        if self._closed:
            return
        self._stop_reading()
        self._closed = True
        self.port.close()
        self._wake()


Opener = Callable[..., serial.Serial]


async def open_serial(port: str, baud: int, opener: Opener = serial.Serial) -> RealSerialPort:
    """Open ``port`` at ``baud``. Raises ``OSError`` if it can't be opened (missing, busy, no
    permission)."""
    try:
        opened = opener(port=port, baudrate=baud, timeout=0, write_timeout=1)
    except serial.SerialException as e:
        raise OSError(str(e)) from e
    return RealSerialPort(opened, asyncio.get_running_loop())


def list_serial_ports() -> list[SerialPortInfo]:
    """Every serial device the OS sees, with its USB vendor and product IDs."""
    return [
        SerialPortInfo(device=port.device, vid=port.vid, pid=port.pid)
        for port in list_ports.comports()
    ]


USB_DEVICES = Path("/sys/bus/usb/devices")


def usb_drivers(vid: int, pid: int, devices: Path = USB_DEVICES) -> set[str]:
    """The kernel drivers that have the interfaces of each USB device with these IDs (Linux:
    ``/sys``; nothing elsewhere). ``cdc_acm`` makes a serial port; another driver may have taken
    the device instead."""
    drivers: set[str] = set()
    for device in devices.glob("*") if devices.is_dir() else ():
        if _usb_ids(device) == (vid, pid):
            drivers |= _interface_drivers(devices, device)
    return drivers


def _usb_ids(device: Path) -> tuple[int, int] | None:
    """A USB device's vendor and product IDs, or None for what isn't a device (an interface)."""
    try:
        vendor = int((device / "idVendor").read_text(), 16)
        return vendor, int((device / "idProduct").read_text(), 16)
    except (OSError, ValueError):
        return None


def _interface_drivers(devices: Path, device: Path) -> set[str]:
    return {
        (interface / "driver").resolve().name
        for interface in devices.glob(f"{device.name}:*")
        if (interface / "driver").exists()
    }
