# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/opp/opp.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""CobraPin hardware platform, and the legacy OPP boards that speak the same protocol.

Changes from MPF (trimmed to what vukery supports):
- Inputs, coils, lamps and LEDs. No switch or lamp matrix, servos, kickbacks or EOS rules.
- Built from a ``PlatformHost`` and a typed ``CobraPinConfig`` instead of MPF's ``machine``.
  Lifecycle is explicit methods the host calls (``initialize``, ``soft_reset``, ``start``,
  ``stop``) instead of init-phase events.
- A chain of boards from before firmware 2.1.0.0 has to say so (``is_opp: true``).
- The protocol has no watchdog that we know of, and the boards keep their rules when vukery stops.
  So both as it starts and as it stops, vukery turns every coil off and takes away every rule.
"""

import asyncio
from typing import Any, ClassVar

from vukery.core.errors import ConfigError
from vukery.core.log import Logs
from vukery.platforms.cobrapin import protocol
from vukery.platforms.cobrapin.chain import Board, Chain, numbers
from vukery.platforms.cobrapin.coils import (
    DEFAULT_RECYCLE_FACTOR,
    MAX_RECYCLE_FACTOR,
    PLATFORM_SETTINGS,
    CobraPinCoil,
    Setup,
    coils_off,
    forget_rules,
)
from vukery.platforms.cobrapin.config import CobraPinConfig
from vukery.platforms.cobrapin.lamps import LegacyLamp, LegacyLamps, all_lamps
from vukery.platforms.cobrapin.leds import FadingChannel
from vukery.platforms.cobrapin.light_batches import UPDATE_HZ, LightBatches
from vukery.platforms.cobrapin.switches import CobraPinSwitch
from vukery.platforms.interfaces import (
    Cancellable,
    DriverConfig,
    DriverSettings,
    PlatformHost,
    RepulseSettings,
    SwitchConfig,
    SwitchSettings,
)

MAX_LEDS = 0x1000 // 3
REPEAT_SECONDS = 1.0          # between saying again which switches fire which coils, and the lights
BREATHER = 0.02               # between the messages that clear a coil's rules, as the boards start


class _Boards(Logs):
    """The chains of boards, and how a config's numbers find what's on them."""

    features: ClassVar[dict[str, int]] = {"max_pulse": 255}

    def __init__(self, host: PlatformHost, config: CobraPinConfig):
        self.host = host
        self.config = config
        self.configure_logging("cobrapin", config.is_debugging)
        self.chains: dict[str, Chain] = {
            chain.name: Chain(host, self, config, index)
            for index, chain in enumerate(config.chains)
        }
        self.coils: dict[str, CobraPinCoil] = {}
        self.legacy_lamps: dict[tuple[str, int], LegacyLamps] = {}   # by chain and card
        self.light_batches = LightBatches()
        self._updates: list[Cancellable] = []

    def __repr__(self) -> str:
        return f"<CobraPinPlatform {', '.join(c.port_name for c in self.chains.values())}>"

    def get_info_string(self) -> str:
        """The boards, and which numbers each has."""
        lines: list[str] = []
        for chain in self.chains.values():
            legacy = " (legacy OPP)" if chain.legacy else ""
            lines.append(f"Chain {chain.name}: {chain.port_name}{legacy}")
            for board in chain.boards.values():
                lines += [
                    f"  Board {board.card}: firmware {protocol.firmware_name(board.firmware)}",
                    f"    inputs: {_listed(board.inputs)}",
                    f"    coils: {_listed(board.coils)}",
                    f"    lamps: {_listed(board.lamps)}",
                    f"    LEDs: {'yes' if board.has_leds else 'no'}",
                ]
        return "\n".join(lines)

    # --- numbers: chain-board-number, or with one chain, board-number or just the number

    def _find(self, number: str, what: str) -> tuple[Board, int]:
        chain_name, card, index = self._parts(number, what)
        return self._board(chain_name, card, f"{what} {number}"), int(index)

    def _parts(self, number: str, what: str) -> tuple[str, str, str]:
        parts = str(number).split("-")
        if len(parts) < 3:
            if len(self.chains) > 1:
                raise ConfigError(
                    f"{what} {number}: with several chains, a number is chain-board-number "
                    "(0-1-24)"
                )
            parts = [next(iter(self.chains)), *(["0"] if len(parts) == 1 else []), *parts]
        match parts:
            case [chain_name, card, index] if card.isdecimal() and index.isdecimal():
                return chain_name, card, index
            case _:
                raise ConfigError(f"{what} {number!r}: expected chain-board-number (0-1-24)")

    def _board(self, chain_name: str, card: str, where: str) -> Board:
        chain = self.chains.get(chain_name)
        if chain is None:
            known = ", ".join(self.chains)
            raise ConfigError(f"{where}: no chain {chain_name!r} (there's {known})")
        board = chain.boards.get(int(card))
        if board is None:
            known = ", ".join(str(card) for card in chain.boards)
            raise ConfigError(f"{where}: no board {card} on chain {chain_name} (there's {known})")
        return board


class _Running(_Boards):
    """Starting the boards, keeping them told, and stopping them."""

    async def initialize(self) -> None:
        """Connect to every chain and find its boards."""
        for chain in self.chains.values():
            await chain.connect()
            for board in chain.boards.values():
                # before anything else: whatever an earlier run left on
                chain.send(coils_off(board))

    async def soft_reset(self) -> None:
        """Take away every rule the boards still have from before, and read the switches."""
        for chain in self.chains.values():
            for board in chain.boards.values():
                await self._forget(chain, board)
            await chain.read_inputs()
        self.host.sync_switch_states(self, self._switch_states())

    async def _forget(self, chain: Chain, board: Board) -> None:
        """A board's coils without their rules, and its lamps off."""
        for coil in numbers(board.coils):
            configured = board.label(coil) in self.coils
            chain.send(forget_rules(board, coil, configured))
            await asyncio.sleep(BREATHER)
        if board.lamps and board.can_fade_lamps:
            chain.send(all_lamps(board, 0))

    def _switch_states(self) -> dict[int, int]:
        return {
            board.switch_number(index): board.closed(index)
            for chain in self.chains.values()
            for board in chain.boards.values()
            for index in numbers(board.inputs)
        }

    def start(self) -> None:
        """Start reading the switches and updating the lights."""
        if self.host.production:
            self.warning_log(
                "These boards have no watchdog: a coil that's held on stays on if this computer "
                "stops without warning, until vukery starts again"
            )
        for chain in self.chains.values():
            chain.start()
        self._updates = [
            self.host.schedule_interval(self._update_lights, 1 / UPDATE_HZ),
            self.host.schedule_interval(self._update_lamps, 1 / self.config.incand_update_hz),
            self.host.schedule_interval(self._repeat_mappings, REPEAT_SECONDS),
            self.host.schedule_interval(self._repeat_lights, REPEAT_SECONDS),
        ]

    def stop(self) -> None:
        """Turn every coil off, take its rules away, and close the ports."""
        for update in self._updates:
            update.cancel()
        self._updates = []

        for coil in self.coils.values():
            coil.remove_rules()
        for chain in self.chains.values():
            chain.stop(last_words=[coils_off(board) for board in chain.boards.values()])

    def _repeat_mappings(self) -> None:
        """Say which switches fire which coils again, in case a board didn't get it: a flipper
        would be dead for the rest of the ball. The boards don't confirm anything."""
        for chain in self.chains.values():
            mine = [coil for coil in self.coils.values() if coil.board.chain is chain]
            if mappings := b"".join(coil.mappings() for coil in mine):
                chain.send(mappings + bytes((protocol.END,)), quiet=True)

    def _update_lights(self) -> None:
        self.light_batches.update(self.host.now())

    def _update_lamps(self) -> None:
        for lamps in self.legacy_lamps.values():
            lamps.update(self.host.now())

    def _repeat_lights(self) -> None:
        """Say every light's color again, in case a board didn't get it: a light that changes once
        a game would be wrong for the rest of it."""
        self.light_batches.repeat(self.host.now())
        for lamps in self.legacy_lamps.values():
            lamps.repeat()


class _Rules(_Running):
    """Switches and coils, and the rules that have a board fire a coil by itself when a switch on
    it closes."""

    def configure_switch(
        self,
        number: str,
        config: SwitchConfig,
        platform_settings: dict[str, Any] | None = None,
    ) -> CobraPinSwitch:
        if platform_settings:
            raise ConfigError(f"switches: {config.name}: CobraPin has no platform_settings")
        board, index = self._find(number, f"switches: {config.name}:")
        if not board.inputs >> index & 1:
            raise ConfigError(
                f"switches: {config.name}: board {board.card} has no input {index} "
                f"(it has {_listed(board.inputs)})"
            )
        switch = CobraPinSwitch(board, index, config.invert)
        board.chain.switches[switch.number] = config.invert
        return switch

    def configure_driver(
        self,
        config: DriverConfig,
        number: str,
        platform_settings: dict[str, Any] | None = None,
    ) -> CobraPinCoil:
        where = f"coils: {config.name}"
        recycle_factor = _recycle_factor(where, platform_settings or {})
        if config.default_timed_enable_ms:
            raise ConfigError(f"{where}: CobraPin boards have no timed enable")

        board, index = self._find(number, f"{where}:")
        if not board.coils >> index & 1:
            raise ConfigError(
                f"{where}: board {board.card} has no coil {index} "
                f"(it has {_listed(board.coils)})"
            )
        coil = CobraPinCoil(board, index, config, recycle_factor)
        self.coils[coil.number] = coil
        return coil

    def set_pulse_on_hit_rule(self, enable_switch: SwitchSettings, coil: DriverSettings) -> None:
        """Pulse when the switch goes active: slingshots, pop bumpers."""
        self._add_rule(enable_switch, coil, can_cancel=False)

    def set_pulse_on_hit_and_release_rule(
        self,
        enable_switch: SwitchSettings,
        coil: DriverSettings,
    ) -> None:
        """Pulse, ended by letting go: a dual-wound flipper's main coil."""
        self._add_rule(enable_switch, coil, can_cancel=True)

    def set_pulse_on_hit_and_enable_and_release_rule(
        self,
        enable_switch: SwitchSettings,
        coil: DriverSettings,
    ) -> None:
        """Pulse, then hold until letting go: single-wound flippers, and hold coils."""
        self._add_rule(enable_switch, coil, can_cancel=True)

    def set_pulse_on_hit_and_release_and_disable_rule(
        self,
        enable_switch: SwitchSettings,
        eos_switch: SwitchSettings,
        coil: DriverSettings,
        repulse_settings: RepulseSettings | None = None,
    ) -> None:
        self._no_eos(coil)

    def set_pulse_on_hit_and_enable_and_release_and_disable_rule(
        self,
        enable_switch: SwitchSettings,
        eos_switch: SwitchSettings,
        coil: DriverSettings,
        repulse_settings: RepulseSettings | None = None,
    ) -> None:
        self._no_eos(coil)

    @staticmethod
    def _no_eos(coil: DriverSettings) -> None:
        raise ConfigError(
            f"Coil {coil.hw_driver.config.name}: CobraPin boards can't end a pulse with an EOS "
            "switch (flippers: use_eos: false)"
        )

    def _add_rule(self, switch: SwitchSettings, coil: DriverSettings, can_cancel: bool) -> None:
        hw_switch: CobraPinSwitch = switch.hw_switch
        hw_coil: CobraPinCoil = coil.hw_driver
        name = hw_coil.config.name
        if switch.invert:
            raise ConfigError(f"Coil {name}: an NC switch can't fire a coil on CobraPin boards")
        if hw_switch.board is not hw_coil.board:
            raise ConfigError(
                f"Coil {name}: switch {hw_switch.label} and coil {hw_coil.number} must be on the "
                "same board for the board to fire it"
            )

        rule = Setup(
            pulse=coil.pulse_settings,
            hold_power=coil.hold_settings.power if coil.hold_settings else 0.0,
            recycle=bool(coil.recycle),
            can_cancel=can_cancel,
        )
        hw_coil.add_rule(hw_switch.index, rule)

    def clear_hw_rule(self, switch: SwitchSettings, coil: DriverSettings) -> None:
        coil.hw_driver.remove_rule(switch.hw_switch.index)


class CobraPinPlatform(_Rules):
    """Platform class for CobraPin boards."""

    def parse_light_number_to_channels(
        self,
        number: str,
        subtype: str | None = None,
    ) -> list[dict[str, str]]:
        board, index = self._find(number, "lights: number")
        match subtype:
            case None | "led":
                return [{"number": board.label(index * 3 + channel)} for channel in range(3)]
            case "incand" | "matrix":
                return [{"number": board.label(index)}]
            case _:
                raise ConfigError(
                    f"lights: number {number}: subtype must be led, incand or matrix, "
                    f"not {subtype!r}"
                )

    def configure_light(
        self,
        number: str,
        subtype: str | None = None,
        config: Any = None,
        platform_settings: dict[str, Any] | None = None,
    ) -> LegacyLamp | FadingChannel:
        """Configure an LED's channel, or a lamp."""
        where = f"lights: {config.name}" if config is not None else f"lights: number {number}"
        board, index = self._find(number, f"{where}:")
        if subtype in (None, "led"):
            if not board.has_leds or index >= MAX_LEDS * 3:
                raise ConfigError(f"{where}: board {board.card} has no LED for {number}")
            return self._fading(board, index)
        if subtype == "matrix" and board.can_fade_lamps:
            raise ConfigError(
                f"{where}: the lamp matrix isn't supported (a lamp on a wing of its own is "
                "subtype: incand)"
            )
        return self._lamp(where, board, index)

    def _lamp(self, where: str, board: Board, index: int) -> LegacyLamp | FadingChannel:
        if not board.lamps >> index & 1:
            raise ConfigError(
                f"{where}: board {board.card} has no lamp {index} (it has {_listed(board.lamps)})"
            )
        if board.can_fade_lamps:
            return self._fading(board, protocol.LAMP_OFFSET + index)
        key = (board.chain.name, board.card)
        return self.legacy_lamps.setdefault(key, LegacyLamps(board)).lamp(index)

    def _fading(self, board: Board, pixel: int) -> FadingChannel:
        channel = FadingChannel(board, pixel, self.light_batches.changed)
        self.light_batches.changed(channel)   # off, to start with
        return channel


def _recycle_factor(where: str, settings: dict[str, Any]) -> int:
    """The coil's own platform_settings: only recycle_factor."""
    if unknown := sorted(set(settings) - PLATFORM_SETTINGS):
        raise ConfigError(f"{where}: unknown platform_settings: {', '.join(unknown)}")
    recycle_factor = settings.get("recycle_factor") or DEFAULT_RECYCLE_FACTOR
    if not 0 < recycle_factor <= MAX_RECYCLE_FACTOR:
        raise ConfigError(f"{where}: recycle_factor can be 1 to {MAX_RECYCLE_FACTOR}")
    return recycle_factor


def _listed(mask: int) -> str:
    return ", ".join(str(index) for index in numbers(mask)) or "none"
