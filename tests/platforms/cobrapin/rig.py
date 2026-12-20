"""A test rig for the CobraPin platform: mock boards on fake serial ports, a fake host.

The boards answer with what Grand Prix's really sent (its four legacy OPP boards and its CobraPin),
and like the real ones, in pieces.
"""

import asyncio
from typing import Any

from tests.platforms.fast.rig import FakeHost
from vukery.devices.coil import Coil, CoilConfig
from vukery.devices.light import Light, LightConfig
from vukery.platforms.cobrapin import protocol
from vukery.platforms.cobrapin.cobrapin import CobraPinPlatform
from vukery.platforms.cobrapin.config import CobraPinConfig
from vukery.platforms.interfaces import (
    DriverSettings,
    HoldSettings,
    PulseSettings,
    SwitchConfig,
    SwitchSettings,
)

LEGACY_WINGS = ("03030301", "01030302", "01030202", "01030302")
LEGACY_FIRMWARE = "00030001"
COBRAPIN_WINGS = ("08010202",)
COBRAPIN_FIRMWARE = "03000000"
NOTHING_CLOSED = 0xFFFFFFFF

COBRAPIN = {"ports": "cobra"}
GRAND_PRIX = {"chains": {"0": {"port": "legacy", "is_opp": True}, "1": "cobra"}}

LENGTHS = {
    protocol.FIRE_COILS: 7,
    protocol.SET_LAMPS: 8,
    protocol.CONFIGURE_COIL: 7,
    protocol.MAP_INPUT_TO_COIL: 5,
    protocol.SET_PULSE_POWER: 5,
    protocol.GET_WINGS: 7,
    protocol.GET_FIRMWARE: 7,
    protocol.READ_INPUTS: 7,
}
QUESTIONS = {protocol.GET_WINGS, protocol.GET_FIRMWARE, protocol.READ_INPUTS}


class MockBoards:
    """A chain of boards: answers questions, and keeps every other message in ``heard``."""

    def __init__(self, wings: tuple[str, ...], firmware: str):
        self.wings = [bytes.fromhex(each) for each in wings]
        self.firmware = [bytes.fromhex(firmware)] * len(wings)
        self.inputs = [NOTHING_CLOSED] * len(wings)
        self.heard: list[str] = []       # without their CRCs, which are checked here
        self.queue: list[bytes] = []
        self.silent = False
        self.garble = 0                  # spoil this many answers
        self.blanks = 0                  # answer this many reads with zeros

    def read(self, count: int) -> bytes:
        return self.queue.pop(0)

    def write(self, data: bytes) -> None:
        answer = b""
        while data:
            match data[0]:
                case protocol.END:
                    answer += data[:1]
                    data = data[1:]
                    continue
                case protocol.INVENTORY:
                    answer += data[:1] + bytes(0x20 + card for card in range(len(self.wings)))
                    data = data[1:]
                    continue
                case _:
                    pass
            command = data[1]
            length = 9 + data[5] if command == protocol.FADE_LIGHTS else LENGTHS[command]
            message, data = data[:length], data[length:]
            if protocol.crc(message[:-1]) != message[-1]:
                raise ValueError(f"Bad CRC: {message.hex(' ')}")

            if command in QUESTIONS:
                answer += self._answer(message[0] - 0x20, command)
            else:
                self.heard.append(message[:-1].hex(" "))
        self._reply(answer)

    def _answer(self, card: int, command: int) -> bytes:
        match command:
            case protocol.GET_WINGS:
                body = self.wings[card]
            case protocol.GET_FIRMWARE:
                body = self.firmware[card]
            case _ if self.blanks:
                self.blanks -= 1
                body = bytes(4)
            case _:
                body = self.inputs[card].to_bytes(4)
        reply = protocol.message(0x20 + card, command, *body)
        if self.garble:
            self.garble -= 1
            return reply[:-1] + bytes((reply[-1] ^ 1,))
        return reply

    def _reply(self, answer: bytes) -> None:
        if not self.silent:
            # in pieces, never along the messages' edges
            self.queue += [answer[at : at + 5] for at in range(0, len(answer), 5)]

    def close_switch(self, card: int, index: int) -> None:
        self.inputs[card] &= ~(1 << index)

    def open_switch(self, card: int, index: int) -> None:
        self.inputs[card] |= 1 << index


class CobraPinRig:
    """Boots the platform as the engine does, with Grand Prix's boards to choose from."""

    def __init__(
        self,
        cobrapin: dict[str, Any] = COBRAPIN,
        switches: dict[str, dict[str, Any]] | None = None,
        coils: dict[str, dict[str, Any]] | None = None,
        lights: dict[str, dict[str, Any]] | None = None,
    ):
        self.loop = asyncio.new_event_loop()
        self.cobra = MockBoards(COBRAPIN_WINGS, COBRAPIN_FIRMWARE)
        self.legacy = MockBoards(LEGACY_WINGS, LEGACY_FIRMWARE)
        self.host = FakeHost(self.loop, {"cobra": self.cobra, "legacy": self.legacy})
        self.platform = CobraPinPlatform(self.host, CobraPinConfig.from_yaml(cobrapin))
        self.config = (switches or {}, coils or {}, lights or {})
        self.switches: dict[str, SwitchSettings] = {}
        self.coils: dict[str, Coil] = {}
        self.lights: dict[str, Light] = {}

    def run(self, work: Any) -> Any:
        return self.loop.run_until_complete(work)

    def settle(self, seconds: float = 0.08) -> None:
        self.run(asyncio.sleep(seconds))

    def start(self) -> None:
        self.run(self.platform.initialize())
        switches, coils, lights = self.config
        for name, entry in switches.items():
            invert = entry.get("type") == "NC"
            hw = self.platform.configure_switch(
                entry["number"],
                SwitchConfig(name=name, invert=invert, debounce="auto"),
                entry.get("platform_settings"),
            )
            self.switches[name] = SwitchSettings(hw, invert, debounce=False)
            self.host.add_switch(name, hw.number, invert)
        for name, entry in coils.items():
            self.coils[name] = Coil(CoilConfig.from_yaml(name, entry), self.platform, 255)
        for name, entry in lights.items():
            self.lights[name] = Light(
                LightConfig.from_yaml(name, entry),
                self.platform,
                self.lights,
                self.host.now,
            )
        self.run(self.platform.soft_reset())
        self.platform.start()
        self.settle()

    def stop(self) -> None:
        if self.loop.is_closed():
            return
        self.host.is_shutting_down = True
        self.platform.stop()
        pending = asyncio.all_tasks(self.loop)
        for task in pending:
            task.cancel()
        if pending:
            self.run(asyncio.gather(*pending, return_exceptions=True))
        self.loop.close()

    def driver(self, name: str, hold: bool = False, recycle: bool = False) -> DriverSettings:
        coil = self.coils[name]
        return DriverSettings(
            hw_driver=coil.hw_driver,
            pulse_settings=PulseSettings(coil.pulse_power(), coil.pulse_ms()),
            hold_settings=HoldSettings(coil.hold_power()) if hold else None,
            recycle=recycle,
        )

    def told(self, boards: MockBoards) -> list[str]:
        """What the boards have been told since the last look."""
        heard, boards.heard = boards.heard, []
        return heard


