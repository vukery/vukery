# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/opp/opp_serial_communicator.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""One serial port, and the chain of boards behind it.

Changes from MPF:
- It's ``Chain``, with a ``Board`` for each board: what its wings are, its firmware and its inputs.
- Replies are read by their length, so a 0xFF inside one isn't taken for its end, and a question
  that gets a garbled answer is asked again.
- ``port: auto`` finds the port by its USB ID.
- The chain polls its own inputs, and stops the machine if the boards go quiet.
"""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass

from vukery.core.errors import HardwareError
from vukery.core.log import Logs, get_logger
from vukery.platforms.cobrapin import protocol
from vukery.platforms.cobrapin.config import AUTO, ChainConfig, CobraPinConfig
from vukery.platforms.interfaces import PlatformHost, SerialPort

THERMOMETER = "cytherm"   # the driver that takes legacy OPP boards, whose USB ID it shares

REPLY_SECONDS = 0.5           # to answer a question while connecting
ATTEMPTS = 3                  # a garbled answer: ask again
SYNC_ATTEMPTS = 20
ENDS = 16                     # a half-sent message swallows some
QUIET_SECONDS = 0.05          # nothing more is on its way
POLL_SECONDS = 0.1            # to answer a poll of the inputs
SILENT_SECONDS = 2.0          # no answer for this long: the boards are gone
REPLY = 7                     # bytes: address, command, 4 of data, CRC
INPUTS_PER_BOARD = 32


class _Garbled(Exception):
    """An answer that didn't make sense."""


@dataclass
class Board:
    """One board: the inputs, coils and lights its wings give it."""

    chain: Chain
    address: int
    inputs: int = 0           # bit masks: which of them it has
    coils: int = 0
    lamps: int = 0
    has_leds: bool = False
    firmware: int = 0
    raw_inputs: int = 0       # as last read: a 0 is a closed switch
    all_closed: bool = False  # the last answer said so, for the first time

    @property
    def card(self) -> int:
        return self.address - protocol.FIRST_BOARD

    @property
    def can_fade_lamps(self) -> bool:
        return self.firmware >= protocol.FADING_FIRMWARE

    def label(self, index: int) -> str:
        return f"{self.chain.name}-{self.card}-{index}"

    def switch_number(self, index: int) -> int:
        return (self.chain.index << 16) | (self.card << 8) | index

    def closed(self, index: int) -> int:
        return 0 if self.raw_inputs >> index & 1 else 1

    def read_wings(self, wings: bytes) -> list[str]:
        """Take in what its four wings are. Returns the ones vukery doesn't support."""
        unsupported: list[str] = []
        for wing, kind in enumerate(wings):
            eight, four = 8 * wing, 4 * wing   # a wing's first input or lamp, and its first coil
            match kind:
                case protocol.COILS_AND_INPUTS:
                    self.coils |= 0x0F << four
                    self.inputs |= 0x0F << eight
                case protocol.COILS:
                    self.coils |= 0xFF << eight
                case protocol.INPUTS:
                    self.inputs |= 0xFF << eight
                case protocol.LAMPS | protocol.HIGH_SIDE_LAMPS:
                    self.lamps |= 0xFF << eight
                case protocol.LEDS:
                    self.has_leds = True
                    self.inputs |= 0xEF << eight
                case protocol.LEDS_AND_COILS:
                    self.has_leds = True
                    self.coils |= 0x0F << four
                    self.inputs |= 0x0E << eight
                case _ if kind in protocol.UNSUPPORTED_WINGS:
                    unsupported.append(protocol.UNSUPPORTED_WINGS[kind])
                case _:
                    pass   # nothing plugged in
        return unsupported


def numbers(mask: int) -> list[int]:
    """The bits that are set."""
    return [index for index in range(mask.bit_length()) if mask >> index & 1]


class Chain(Logs):
    """A chain of boards on one serial port."""

    def __init__(
        self,
        host: PlatformHost,
        platform: object,
        config: CobraPinConfig,
        chain: ChainConfig,
        index: int,
    ):
        self.host = host
        self.platform = platform
        self.config = config
        self.name = chain.name
        self.port_name = chain.port
        self.legacy = chain.opp
        self.index = index
        self.boards: dict[int, Board] = {}   # by card number
        self.switches: dict[int, bool] = {}  # the configured ones, by number: NC?
        self.configure_logging(f"cobrapin.{self.name}", config.is_debugging)
        # lamp and LED changes: many a second in a light show, so they're off (info) unless the
        # logging: config names them
        self.lights_log = get_logger(f"cobrapin.{self.name}.lights")
        if self.lights_log.level == logging.NOTSET:
            self.lights_log.setLevel(logging.INFO)
            if self.log.isEnabledFor(logging.DEBUG):
                self.log.info(
                    "Light changes aren't logged, even at debug: to log them, set logging: "
                    "components: %s: debug",
                    self.lights_log.name.removeprefix("vukery."),
                )
        self._port: SerialPort | None = None
        self._buffer = bytearray()
        self._tasks: list[asyncio.Task[None]] = []
        self._answered = asyncio.Event()
        self._waiting_for: set[int] = set()  # the boards this poll hasn't heard from

    @property
    def where(self) -> str:
        return f"CobraPin chain {self.name} ({self.port_name})"

    # --- connecting

    async def connect(self) -> None:
        """Open the port, and find out which boards are there and what's on them."""
        if self.port_name == AUTO:
            self.port_name = self._find_port()
        try:
            self._port = await self.host.open_serial(self.port_name, self.config.baud)
        except OSError as e:
            raise HardwareError(f"{self.where}: can't open the port: {e}") from e

        await self._get_in_step()
        for address in await self._inventory():
            board = Board(self, address)
            self.boards[board.card] = board
        if not self.boards:
            raise HardwareError(f"{self.where}: it answers, but has no boards")

        for board, wings in await self._ask_every_board(protocol.GET_WINGS, "wings"):
            for kind in board.read_wings(wings):
                self.warning_log("Board %s has a %s, which isn't supported", board.card, kind)
        for board, firmware in await self._ask_every_board(protocol.GET_FIRMWARE, "firmware"):
            board.firmware = int.from_bytes(firmware)
        self._check_firmware()
        await self.read_inputs()

        for board in self.boards.values():
            self.info_log(
                "Board %s: firmware %s, %s inputs, %s coils, %s lamps%s",
                board.card,
                protocol.firmware_name(board.firmware),
                board.inputs.bit_count(),
                board.coils.bit_count(),
                board.lamps.bit_count(),
                ", LEDs" if board.has_leds else "",
            )

    def _find_port(self) -> str:
        """The one port with this chain's kind of board on it, that no other chain names."""
        wanted = protocol.LEGACY_USB_ID if self.legacy else protocol.COBRAPIN_USB_ID
        kind = protocol.USB_IDS[wanted]
        named = {chain.port for chain in self.config.chains}
        found = [
            port.device
            for port in self.host.list_serial_ports()
            if (port.vid, port.pid) == wanted and port.device not in named
        ]
        match found:
            case [device]:
                self.info_log("Found a %s on %s", kind, device)
                return device
            case [] if self.legacy and THERMOMETER in self.host.usb_drivers(*wanted):
                raise HardwareError(
                    f"CobraPin chain {self.name}: the {kind} is plugged in, but the kernel's "
                    f"{THERMOMETER} driver (a USB thermometer's, with the same USB ID) has it, so "
                    f"it has no serial port: sudo modprobe -r {THERMOMETER}, then plug it in "
                    "again. vukery-os 0.0.8 and later keep it away (vuk on does elsewhere)"
                )
            case []:
                raise HardwareError(
                    f"CobraPin chain {self.name}: port: auto found no {kind}. Is it connected?"
                )
            case _:
                raise HardwareError(
                    f"CobraPin chain {self.name}: port: auto found several of this kind "
                    f"({', '.join(found)}): name each chain's port, from /dev/serial/by-id/"
                )

    def _check_firmware(self) -> None:
        versions = {board.firmware for board in self.boards.values()}
        listed = ", ".join(protocol.firmware_name(version) for version in sorted(versions))
        if len(versions) > 1:
            raise HardwareError(f"{self.where}: its boards have different firmware: {listed}")

        firmware = versions.pop()
        if firmware < protocol.MINIMUM_FIRMWARE:
            oldest = protocol.firmware_name(protocol.MINIMUM_FIRMWARE)
            raise HardwareError(f"{self.where}: firmware {listed} is older than {oldest}")
        if firmware < protocol.FADING_FIRMWARE and not self.legacy:
            raise HardwareError(
                f"{self.where}: these are OPP boards from before CobraPin (firmware {listed}). "
                f"vukery runs them as legacy boards: set opp: true on chain {self.name}. If they "
                "should be on another chain, check the ports."
            )

    async def read_inputs(self) -> None:
        for board, state in await self._ask_every_board(protocol.READ_INPUTS, "inputs"):
            board.raw_inputs = int.from_bytes(state)

    # --- asking, while nothing else is reading

    async def _read(self, count: int) -> bytes:
        while len(self._buffer) < count:
            assert self._port is not None
            data = await asyncio.wait_for(self._port.read(256), REPLY_SECONDS)
            self.debug_log("<<< %s", protocol.spelled(data))
            self._buffer += data
        taken = bytes(self._buffer[:count])
        del self._buffer[:count]
        return taken

    async def _first_byte(self) -> int:
        """An answer's first byte. The boards send back every END, so there may be some before
        it."""
        while (byte := (await self._read(1))[0]) == protocol.END:
            pass
        return byte

    async def _get_in_step(self) -> None:
        """Send ENDs until the boards answer with just that: nothing half-sent is in the way."""
        for _ in range(SYNC_ATTEMPTS):
            self._buffer.clear()
            self.send(bytes((protocol.END,)) * ENDS)
            try:
                heard = await self._read(1) + await self._rest()
            except TimeoutError:
                continue
            except OSError as e:
                raise HardwareError(f"{self.where}: {e}") from e
            if not heard.strip(bytes((protocol.END,))):
                return
        raise HardwareError(
            f"{self.where}: no answer. Are the boards powered and connected?"
        )

    async def _rest(self) -> bytes:
        """Whatever else is on its way."""
        assert self._port is not None
        while True:
            try:
                self._buffer += await asyncio.wait_for(self._port.read(256), QUIET_SECONDS)
            except TimeoutError:
                rest = bytes(self._buffer)
                self._buffer.clear()
                return rest

    async def _inventory(self) -> list[int]:
        for _ in range(ATTEMPTS):
            self.send(bytes((protocol.INVENTORY, protocol.END)))
            try:
                if await self._first_byte() != protocol.INVENTORY:
                    raise _Garbled
                addresses: list[int] = []
                while (address := (await self._read(1))[0]) != protocol.END:
                    if address & protocol.BOARD_MASK != protocol.FIRST_BOARD:
                        raise _Garbled
                    addresses.append(address)
                return addresses
            except (_Garbled, TimeoutError):
                await self._get_in_step()
        raise HardwareError(f"{self.where}: couldn't get the list of its boards")

    async def _ask_every_board(self, command: int, what: str) -> list[tuple[Board, bytes]]:
        """Send each board a question, and read their 4-byte answers."""
        question = self.question(command)
        for _ in range(ATTEMPTS):
            self.send(question)
            try:
                return await self._answers(command)
            except (_Garbled, TimeoutError):
                self.warning_log("Garbled answer for its %s: asking again", what)
                await self._get_in_step()
        raise HardwareError(f"{self.where}: couldn't read its boards' {what}")

    async def _answers(self, command: int) -> list[tuple[Board, bytes]]:
        answers: list[tuple[Board, bytes]] = []
        start = bytes((await self._first_byte(),))
        for board in self.boards.values():
            reply = start + await self._read(REPLY - len(start))
            start = b""
            expected = (board.address, command)
            if (reply[0], reply[1]) != expected or protocol.crc(reply[:-1]) != reply[-1]:
                raise _Garbled
            answers.append((board, reply[2:6]))
        if (await self._read(1))[0] != protocol.END:
            raise _Garbled
        return answers

    def question(self, command: int) -> bytes:
        asks = [protocol.message(b.address, command, 0, 0, 0, 0) for b in self.boards.values()]
        return b"".join((*asks, bytes((protocol.END,))))

    # --- running

    def start(self) -> None:
        self._tasks = [
            self.host.create_task(self._listen()),
            self.host.create_task(self._poll()),
        ]

    def send(self, data: bytes, quiet: bool = False, lights: bool = False) -> None:
        """Send ``data`` to the boards. It's logged (debug) unless it's ``quiet``: a poll, or
        something said again that's no news. ``lights``: a lamp or LED change, logged on its own
        (``cobrapin.<chain>.lights``)."""
        if self._port is None:
            return
        if lights:
            self.lights_log.debug(">>> %s", protocol.spelled(data))
        elif not quiet:
            self.debug_log(">>> %s", protocol.spelled(data))
        try:
            self._port.write(data)
        except OSError as e:
            self._lost(str(e))

    async def _poll(self) -> None:
        """Ask for the inputs, wait for every board's answer, and ask again."""
        question = self.question(protocol.READ_INPUTS)
        heard_at = self.host.now()
        while True:
            self._answered.clear()
            self._waiting_for = set(self.boards)
            self.send(question, quiet=True)
            try:
                await asyncio.wait_for(self._answered.wait(), POLL_SECONDS)
                heard_at = self.host.now()
            except TimeoutError:
                if not self._waiting_for:   # they all answered as time ran out: a busy loop
                    heard_at = self.host.now()
                else:
                    self.warning_log("No answer from board(s) %s", sorted(self._waiting_for))
                if self.host.now() - heard_at >= SILENT_SECONDS:
                    self._lost(f"its boards haven't answered for {SILENT_SECONDS:g} seconds")
                    return
            await asyncio.sleep(1 / self.config.poll_hz)

    async def _listen(self) -> None:
        self._buffer.clear()
        while True:
            port = self._port
            if port is None:
                return
            try:
                data = await port.read(256)
            except OSError as e:
                self._lost(str(e))
                return
            self._buffer += data
            self._take_messages()

    def _take_messages(self) -> None:
        """Handle every whole message that has come in. A message can arrive in pieces."""
        while len(self._buffer) >= 2:
            address, command = self._buffer[0], self._buffer[1]
            board = self.boards.get(address - protocol.FIRST_BOARD)
            if board is None or command != protocol.READ_INPUTS:
                if address != protocol.END:
                    self.debug_log("Skipping a stray byte: %02x", address)
                del self._buffer[0]
                continue
            if len(self._buffer) < REPLY:
                return

            reply = bytes(self._buffer[:REPLY])
            if protocol.crc(reply[:-1]) != reply[-1]:
                self.warning_log("Garbled answer: %s", protocol.spelled(reply))
                del self._buffer[0]   # the next message may start inside this one
                continue

            del self._buffer[:REPLY]
            self._inputs_read(board, int.from_bytes(reply[2:6]))

    def _inputs_read(self, board: Board, raw: int) -> None:
        self._waiting_for.discard(board.card)
        if not self._waiting_for:
            self._answered.set()

        # Reading the inputs empties them, so a board asked twice at once answers all zeros: every
        # switch closed. That's believed only when the next answer says it too.
        if not raw and board.raw_inputs & board.inputs and not board.all_closed:
            board.all_closed = True
            return
        board.all_closed = False

        changed = (board.raw_inputs ^ raw) & board.inputs
        board.raw_inputs = raw

        for index in numbers(changed):
            number = board.switch_number(index)
            if number in self.switches:
                state = board.closed(index) ^ int(self.switches[number])
                self.host.switch_changed(self.platform, number, state)

    def _lost(self, why: str) -> None:
        if not self.host.is_shutting_down:
            self.host.stop(f"{self.where}: {why}")

    def stop(self, last_words: Sequence[bytes] = ()) -> None:
        """Send ``last_words``, then stop listening and close the port."""
        for task in self._tasks:
            task.cancel()
        self._tasks = []

        port, self._port = self._port, None
        if port is None:
            return
        try:
            for data in last_words:
                port.write(data)
        except OSError as e:
            self.error_log("Couldn't turn the coils off: %s", e)
        port.close()
