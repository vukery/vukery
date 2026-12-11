"""A game's own serial ports: boards vukery has no platform for (the ``serial_ports:`` section).

A mode writes to one by name::

    self.serial_port("score_displays").write(b"...")

Whether the real port opens follows the environment, so game code never checks it:

- ``test`` never opens it: what's written is kept in ``written``, for specs;
- ``development`` opens it only with ``--hardware``; otherwise what's written is kept and logged;
- ``production`` opens it as the machine starts, and won't start if it can't.

What the board sends back is read and logged at debug level, never kept. A port that fails while
the game runs (unplugged) logs the error once and drops what's written after it, so the game plays
on without the board.
"""

from dataclasses import dataclass
from typing import Any

from vukery.core.errors import ConfigError
from vukery.core.log import Logs
from vukery.platforms.interfaces import PlatformHost, SerialPort

SETTINGS = frozenset({"port", "baud"})
DEFAULT_BAUD = 115200
READ_SIZE = 4096


@dataclass(frozen=True)
class SerialPortConfig:
    """One entry of the ``serial_ports:`` section."""

    name: str
    port: str                   # the device, e.g. /dev/ttyUSB0
    baud: int = DEFAULT_BAUD

    @classmethod
    def from_yaml(cls, name: str, data: dict[str, Any]) -> SerialPortConfig:
        unknown = sorted(set(data) - SETTINGS)
        if unknown:
            raise ConfigError(f"serial_ports: {name}: not supported: {', '.join(unknown)}")

        port = data.get("port")
        if not port:
            raise ConfigError(f"serial_ports: {name}: needs a port, e.g. port: /dev/ttyUSB0")

        return cls(name=name, port=str(port), baud=int(data.get("baud", DEFAULT_BAUD)))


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
        return f"<serial port {self.name} ({self.config.port})>"

    @property
    def is_open(self) -> bool:
        return self._port is not None and not self._failed and not self._closed

    async def open(self, host: PlatformHost) -> None:
        """Open the real port (the machine decides when). Raises ``ConfigError`` if it can't."""
        try:
            self._port = await host.open_serial(self.config.port, self.config.baud)
        except OSError as e:
            message = f"serial_ports: {self.name}: can't open {self.config.port}: {e}"
            raise ConfigError(message) from e

        self.info_log("Opened %s at %d baud", self.config.port, self.config.baud)
        host.create_task(self._read(self._port))

    def write(self, data: bytes) -> None:
        """Send ``data`` to the board, or keep it when the port isn't open."""
        if self._port is None:
            self.written.append(bytes(data))
            self.debug_log("Not open, keeping %r", data)
            return

        if not self.is_open:
            self.debug_log("Failed, dropping %r", data)
            return

        try:
            self._port.write(data)
        except OSError as e:
            self._fail(e)
            return

        self.debug_log("Wrote %r", data)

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
