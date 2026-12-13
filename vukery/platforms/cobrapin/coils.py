# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/opp/opp_coil.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""Coils, and the rules that let a board fire one by itself when a switch closes.

Changes from MPF:
- One class, built from its ``Board``. No delayed pulses (kickbacks) and no timed enable.
- Clearing a rule also turns the coil off, in case its switch is held at that moment.
- ``forget_rules`` clears what a board may still have from before, for coils the config doesn't
  name too.
- A pulse at less than full power is refused when the firmware can't do it.
"""

from dataclasses import dataclass, replace

from vukery.core.errors import ConfigError, HardwareError
from vukery.platforms.cobrapin import protocol
from vukery.platforms.cobrapin.chain import Board, numbers
from vukery.platforms.interfaces import DriverConfig, HoldSettings, PulseSettings

PLATFORM_SETTINGS = frozenset({"recycle_factor"})
DEFAULT_RECYCLE_FACTOR = 2    # how long it rests after a pulse, in pulses
MAX_RECYCLE_FACTOR = 7
DEFAULT_PULSE_MS = 10         # for a coil the config doesn't name
HOLD_STEPS = 16
PULSE_STEPS = 32


@dataclass(frozen=True)
class Setup:
    """How a board is set to fire a coil."""

    pulse: PulseSettings
    hold_power: float = 0.0   # 0: only a pulse
    recycle: bool = False     # rest after each pulse
    can_cancel: bool = False  # letting go of the switch ends the pulse
    inputs: frozenset[int] = frozenset()      # which switches fire it, by themselves


class CobraPinCoil:
    """One coil."""

    def __init__(
        self,
        board: Board,
        index: int,
        config: DriverConfig,
        recycle_factor: int = DEFAULT_RECYCLE_FACTOR,
    ):
        self.board = board
        self.index = index
        self.config = config
        self.recycle_factor = recycle_factor
        self.rule: Setup | None = None        # what its switches do
        self._sent: Setup | None = None       # what the board was last told

        resting_power = config.default_hold_power
        self.resting = Setup(
            PulseSettings(config.default_pulse_power, config.default_pulse_ms),
            hold_power=resting_power,
        )
        self._check_pulse_power(config.default_pulse_power)
        self._set_up(self.resting)

    @property
    def number(self) -> str:
        return self.board.label(self.index)

    # --- firing it from the game

    def pulse(self, pulse_settings: PulseSettings) -> None:
        self._fire(Setup(pulse_settings))

    def enable(self, pulse_settings: PulseSettings, hold_settings: HoldSettings) -> None:
        self._fire(Setup(pulse_settings, hold_power=hold_settings.power))

    def timed_enable(self, pulse_settings: PulseSettings, hold_settings: HoldSettings) -> None:
        raise HardwareError(f"Coil {self.config.name}: CobraPin boards have no timed enable")

    def disable(self) -> None:
        self._switch(on=False)

    def _fire(self, setup: Setup) -> None:
        self._check_pulse_power(setup.pulse.power)
        if self.rule is not None:
            setup = replace(setup, inputs=self.rule.inputs, can_cancel=self.rule.can_cancel)
        self._set_up(setup)
        self._switch(on=True)
        if self.rule is not None:
            self._set_up(self.rule)           # back to what its switches do

    def _switch(self, on: bool) -> None:
        mask = protocol.two_bytes(1 << self.index)
        value = mask if on else (0, 0)
        self._send(protocol.message(self.board.address, protocol.FIRE_COILS, *value, *mask))

    # --- letting its switches fire it

    def add_rule(self, switch: int, rule: Setup) -> None:
        """Fire from ``switch`` (an input on the same board) as well."""
        inputs = self.rule.inputs if self.rule is not None else frozenset[int]()
        if self.rule is not None and replace(rule, inputs=inputs) != self.rule:
            raise ConfigError(f"Coil {self.config.name}: its two switches want different pulses")

        self._check_pulse_power(rule.pulse.power)
        self.rule = replace(rule, inputs=inputs | {switch})
        self._set_up(self.rule)
        self._map(switch, self.index)

    def remove_rule(self, switch: int) -> None:
        if self.rule is None or switch not in self.rule.inputs:
            return
        self._map(switch, self.index | protocol.UNMAP)
        inputs = self.rule.inputs - {switch}

        if inputs:
            self.rule = replace(self.rule, inputs=inputs)
            self._set_up(self.rule)
            return
        self.rule = None
        self._set_up(replace(self.resting, recycle=True))
        self.disable()

    def remove_rules(self) -> None:
        for switch in sorted(self.rule.inputs) if self.rule is not None else ():
            self.remove_rule(switch)

    def _map(self, switch: int, coil: int) -> None:
        self._send(
            protocol.message(self.board.address, protocol.MAP_INPUT_TO_COIL, switch, coil)
        )

    # --- telling the board

    def _check_pulse_power(self, power: float) -> None:
        if power < 1 and self.board.firmware < protocol.PULSE_POWER_FIRMWARE:
            needed = protocol.firmware_name(protocol.PULSE_POWER_FIRMWARE)
            mine = protocol.firmware_name(self.board.firmware)
            raise ConfigError(
                f"Coil {self.config.name}: a pulse at {power} power needs firmware {needed} "
                f"(its board has {mine}, which always pulses at full power)"
            )

    def _set_up(self, setup: Setup) -> None:
        if setup == self._sent:
            return
        self._set_pulse_power(setup.pulse.power)
        self._sent = setup

        flags, hold = self._hold(setup.hold_power)
        if self._own_input in setup.inputs:
            flags |= protocol.OWN_INPUT
        if setup.inputs and setup.can_cancel:
            flags |= protocol.CAN_CANCEL
        rest = self.recycle_factor if setup.recycle else 0

        self._send(
            protocol.message(
                self.board.address,
                protocol.CONFIGURE_COIL,
                self.index,
                flags,
                setup.pulse.duration,
                hold | rest << 4,
            )
        )

    @property
    def _own_input(self) -> int:
        """The input next to it on its wing."""
        return (self.index & 0x0C) << 1 | self.index & 0x03

    @staticmethod
    def _hold(power: float) -> tuple[int, int]:
        """The flags and the 16ths for a hold power."""
        if not power:
            return protocol.PULSE_ONLY, 0
        steps = int(power * HOLD_STEPS)
        return (protocol.FULL_HOLD, 0) if steps >= HOLD_STEPS else (0, steps)

    def _set_pulse_power(self, power: float) -> None:
        if self.board.firmware < protocol.PULSE_POWER_FIRMWARE:
            return
        if self._sent is not None and self._sent.pulse.power == power:
            return
        steps = max(int(power * PULSE_STEPS) - 1, 0)
        self._send(
            protocol.message(self.board.address, protocol.SET_PULSE_POWER, steps, self.index)
        )

    def _send(self, data: bytes) -> None:
        self.board.chain.send(data + bytes((protocol.END,)))


def coils_off(board: Board) -> bytes:
    """Every coil on a board off, now."""
    off = protocol.message(
        board.address,
        protocol.FIRE_COILS,
        0,
        0,
        *protocol.two_bytes(board.coils),
    )
    return off + bytes((protocol.END,))


def forget_rules(board: Board, coil: int, configured: bool) -> bytes:
    """No switch on a board fires a coil by itself.

    A coil the config names has been set up already. Any other is set up here, without a rule:
    the input next to it is part of a coil's setup, not only of the board's mapping.
    """
    messages = [
        protocol.message(
            board.address,
            protocol.MAP_INPUT_TO_COIL,
            switch,
            coil | protocol.UNMAP,
        )
        for switch in numbers(board.inputs)
    ]
    if not configured:
        messages.append(
            protocol.message(
                board.address,
                protocol.CONFIGURE_COIL,
                coil,
                protocol.PULSE_ONLY,
                DEFAULT_PULSE_MS,
                0,
            )
        )
    return b"".join((*messages, bytes((protocol.END,))))
