"""A game's own serial ports: boards vukery has no platform for (the ``serial_ports:`` section).

A mode writes to one by name::

    self.serial_port("score_displays").write(b"...")

Its ``port`` is the device (``/dev/ttyUSB0``), or ``auto`` with the board's ``usb_id``
(``2341:0043``, as ``lsusb`` shows it), found as the port opens: no udev rule needed.

Whether the real port opens follows the environment, so game code never checks it:

- ``test`` never opens it: what's written is kept in ``written``, for specs;
- ``development`` opens it only with ``--hardware``; otherwise what's written is kept and logged;
- ``production`` opens it as the machine starts, and won't start if it can't.

What the board sends back is read and logged at debug level, never kept. A port that fails while
the game runs (unplugged) logs the error once and drops what's written after it, so the game plays
on without the board.
"""

import re
from dataclasses import dataclass
from typing import Any

from vukery.core.errors import ConfigError
from vukery.core.log import Logs
from vukery.platforms.interfaces import PlatformHost, SerialPort

SETTINGS = frozenset({"port", "baud", "usb_id"})
DEFAULT_BAUD = 115200
READ_SIZE = 4096
AUTO = "auto"
USB_ID = re.compile(r"([0-9a-fA-F]{4}):([0-9a-fA-F]{4})")


@dataclass(frozen=True)
class SerialPortConfig:
    """One entry of the ``serial_ports:`` section."""

    name: str
    port: str                   # the device, e.g. /dev/ttyUSB0, or auto: found by its usb_id
    baud: int = DEFAULT_BAUD
    usb_id: tuple[int, int] | None = None   # (vendor, product), for port: auto

    @classmethod
    def from_yaml(cls, name: str, data: dict[str, Any]) -> SerialPortConfig:
        unknown = sorted(set(data) - SETTINGS)
        if unknown:
            raise ConfigError(f"serial_ports: {name}: not supported: {', '.join(unknown)}")

        port = data.get("port")
        if not port:
            raise ConfigError(f"serial_ports: {name}: needs a port, e.g. port: /dev/ttyUSB0")

        usb_id = _usb_id(name, data.get("usb_id"))
        _check_port(name, str(port), usb_id)

        return cls(
            name=name,
            port=str(port),
            baud=int(data.get("baud", DEFAULT_BAUD)),
            usb_id=usb_id,
        )

    @property
    def shown(self) -> str:
        """The port as the config says it: the device, or the USB ID it's found by."""
        if self.usb_id is None:
            return self.port

        vendor, product = self.usb_id
        return f"USB {vendor:04x}:{product:04x}"


def _usb_id(name: str, value: Any) -> tuple[int, int] | None:
    """``2341:0043`` (vendor:product, in hex) as two numbers."""
    if value is None:
        return None

    found = USB_ID.fullmatch(str(value)) if isinstance(value, str) else None
    if found is None:
        raise ConfigError(
            f"serial_ports: {name}: usb_id: {value!r} isn't vendor:product in hex, "
            "like 2341:0043 (as lsusb shows it; quote it if it's all digits)"
        )

    return int(found[1], 16), int(found[2], 16)


class GameSerialPort(Logs):
    """A port from ``serial_ports:``, as game code sees it: ``write`` bytes."""

    def __init__(self, config: SerialPortConfig):
        self.configure_logging(f"serial_ports.{config.name}")
        self.config = config
        self.name = config.name
        # what was written while the port isn't open (test, development without --hardware)
        self.written: list[bytes] = []
        self._port: SerialPort | None = None
        self._failed = False
        self._closed = False

    def __repr__(self) -> str:
        return f"<serial port {self.name} ({self.config.shown})>"

    @property
    def is_open(self) -> bool:
        return self._port is not None and not self._failed and not self._closed

    async def open(self, host: PlatformHost) -> None:
        """Open the real port (the machine decides when). Raises ``ConfigError`` if it can't."""
        device = self._device(host)
        try:
            self._port = await host.open_serial(device, self.config.baud)
        except OSError as e:
            message = f"serial_ports: {self.name}: can't open {device}: {e}"
            raise ConfigError(message) from e

        self.info_log("Opened %s at %d baud", device, self.config.baud)
        host.create_task(self._read(self._port))

    def _device(self, host: PlatformHost) -> str:
        """The device to open: the configured one, or the one port with the board's USB ID."""
        if self.config.usb_id is None:
            return self.config.port

        found = [
            port.device
            for port in host.list_serial_ports()
            if (port.vid, port.pid) == self.config.usb_id
        ]
        if len(found) != 1:
            raise ConfigError(self._not_one(found))
        self.info_log("Found %s on %s", self.config.shown, found[0])
        return found[0]

    def _not_one(self, found: list[str]) -> str:
        where = f"serial_ports: {self.name}: port: auto found"
        if not found:
            return f"{where} no {self.config.shown}. Is it connected?"
        return (
            f"{where} several {self.config.shown} ({', '.join(found)}): name its port, from "
            "/dev/serial/by-id/"
        )

    def write(self, data: bytes) -> None:
        """Send ``data`` to the board, or keep it when the port isn't open."""
        if self._port is None or not self.is_open:
            self._not_written(data)
            return

        try:
            self._port.write(data)
        except OSError as e:
            self._fail(e)
        else:
            self.debug_log("Wrote %r", data)

    def _not_written(self, data: bytes) -> None:
        """Kept for when the port opens, or dropped if it failed."""
        if self._port is None:
            self.written.append(bytes(data))
            self.debug_log("Not open, keeping %r", data)
        else:
            self.debug_log("Failed, dropping %r", data)

    def close(self) -> None:
        if self._closed:
            return

        self._closed = True
        if self._port is not None:
            self._port.close()

    async def _read(self, port: SerialPort) -> None:
        """Read what the board sends, so it never piles up, and log it."""
        while True:
            try:
                data = await port.read(READ_SIZE)
            except OSError as e:
                if not self._closed:
                    self._fail(e)
                return

            self.debug_log("Read %r", data)

    def _fail(self, error: OSError) -> None:
        if self._failed:
            return

        self._failed = True
        self.error_log("Failed, the game goes on without it: %s", error)


def serial_ports(section: dict[str, Any]) -> dict[str, GameSerialPort]:
    """The ``serial_ports:`` section's ports, by name."""
    return {
        name: GameSerialPort(SerialPortConfig.from_yaml(name, entry or {}))
        for name, entry in section.items()
    }


def _check_port(name: str, port: str, usb_id: tuple[int, int] | None) -> None:
    """``port: auto`` finds the board by its ``usb_id``; a named port has none."""
    if port == "auto" and usb_id is None:
        raise ConfigError(
            f"serial_ports: {name}: port: auto needs the board's usb_id, "
            "e.g. usb_id: 2341:0043 (lsusb shows it)"
        )
    if port != "auto" and usb_id is not None:
        raise ConfigError(
            f"serial_ports: {name}: usb_id is for port: auto, and port names the device"
        )
