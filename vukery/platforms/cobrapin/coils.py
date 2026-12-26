# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/opp/opp_coil.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""Coils, and the rules that let a board fire one by itself when a switch goes active.

Changes from MPF:
- One class, built from its ``Board``. No delayed pulses (kickbacks) and no timed enable.
- A pulse from the game is left to finish before the coil's rule is put back: a board that's told
  how to fire a coil forgets what the coil was doing (the firmware's digital_upd_sol_cfg), and
  some versions leave it on.
- Clearing a rule only takes its switch away, for the same reason: the coil may be firing. The
  game sets the coil up again before it fires it.
- The boards drop a garbled message without saying so, so which switches fire a coil is said again
  regularly (``mappings``). That's safe whatever the coil is doing; setting it up isn't.
- Before a setup that can hold, the coil is told to be off: a kick still waiting in the board
  would otherwise hold it on.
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
SETTLE_MS = 20                # after a pulse ends, before its coil is set up again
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


class _Telling:
    """One coil, and how its board is told to fire it."""

    rule: Setup | None              # what its switches do
    _sent: Setup | None             # what the board was last told
    _held: bool                     # by the game
    _mapped: dict[int, bool]        # the switches it's had a rule for: fire it now?
    _mapped_at: float | None        # when the board was last told them

    def __init__(
        self,
        board: Board,
        index: int,
        config: DriverConfig,
        recycle_factor: int = DEFAULT_RECYCLE_FACTOR,
    ):
        self.board, self.index, self.config = board, index, config
        self.recycle_factor = recycle_factor
        self.rule, self._sent, self._held = None, None, False
        self._mapped, self._mapped_at = {}, None
        self.resting = Setup(
            PulseSettings(config.default_pulse_power, config.default_pulse_ms),
            hold_power=config.default_hold_power,
        )
        self._check_pulse_power(config.default_pulse_power)
        self._set_up(self.resting)

    @property
    def number(self) -> str:
        return self.board.label(self.index)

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
        if setup.hold_power:
            self._switch(on=False)
        self._set_pulse_power(setup.pulse.power)
        self._sent = setup
        self._send(
            protocol.message(
                self.board.address,
                protocol.CONFIGURE_COIL,
                self.index,
                self._flags(setup),
                setup.pulse.duration,
                self._hold_and_rest(setup),
            )
        )

    def _flags(self, setup: Setup) -> int:
        flags, _ = self._hold(setup.hold_power)
        if self._own_input in setup.inputs:
            flags |= protocol.OWN_INPUT
        if setup.inputs and setup.can_cancel:
            flags |= protocol.CAN_CANCEL
        return flags

    def _hold_and_rest(self, setup: Setup) -> int:
        """Its hold, in 16ths, and how long it rests after a pulse, in one byte."""
        _, hold = self._hold(setup.hold_power)
        rest = self.recycle_factor if setup.recycle else 0
        return hold | rest << 4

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

    def _switch(self, on: bool) -> None:
        mask = protocol.two_bytes(1 << self.index)
        value = mask if on else (0, 0)
        self._send(protocol.message(self.board.address, protocol.FIRE_COILS, *value, *mask))

    def _mapping(self, switch: int, fires: bool) -> bytes:
        coil = self.index if fires else self.index | protocol.UNMAP
        return protocol.message(self.board.address, protocol.MAP_INPUT_TO_COIL, switch, coil)

    def _send(self, data: bytes) -> None:
        self.board.chain.send(data + bytes((protocol.END,)))


class _Firing(_Telling):
    """Firing it from the game."""

    def pulse(self, pulse_settings: PulseSettings) -> None:
        """Pulse it. If its switches fire it too, their rule comes back once the pulse is over."""
        if self._is_rule_this(pulse_settings):
            self._switch(on=True)
            return

        setup = Setup(pulse_settings)
        self._fire(setup)
        if self.rule is not None:
            self.board.chain.host.call_later(
                f"cobrapin_coil_{self.number}",
                pulse_settings.duration + SETTLE_MS,
                self._pulse_over,
            )

    def enable(self, pulse_settings: PulseSettings, hold_settings: HoldSettings) -> None:
        """Pulse it, then hold it on until ``disable``."""
        self._fire(Setup(pulse_settings, hold_power=hold_settings.power))
        self._held = True

    def timed_enable(self, pulse_settings: PulseSettings, hold_settings: HoldSettings) -> None:
        raise HardwareError(f"Coil {self.config.name}: CobraPin boards have no timed enable")

    def disable(self) -> None:
        self._switch(on=False)
        self._held = False
        if self.rule is not None and self._sent != self.rule:
            self._set_up(self.rule)

    def _pulse_over(self) -> None:
        if self.rule is not None and not self._held:
            self._set_up(self.rule)

    def _is_rule_this(self, pulse: PulseSettings) -> bool:
        """Whether its rule is this very pulse, so there's nothing to set up. A pulse that letting
        go can end isn't: with no switch held, it would end at once."""
        rule = self.rule
        if rule is None or rule != self._sent:
            return False
        return rule.pulse == pulse and not rule.hold_power and not rule.can_cancel

    def _fire(self, setup: Setup) -> None:
        self._check_pulse_power(setup.pulse.power)
        if self.rule is not None:
            setup = replace(setup, inputs=self.rule.inputs)
        self._held = False
        self._set_up(setup)
        self._switch(on=True)


class CobraPinCoil(_Firing):
    """One coil, and the switches that fire it by themselves."""

    def add_rule(self, switch: int, rule: Setup) -> None:
        """Fire from ``switch`` (an input on the same board) as well."""
        inputs = self.rule.inputs if self.rule is not None else frozenset[int]()
        if self.rule is not None and replace(rule, inputs=inputs) != self.rule:
            raise ConfigError(f"Coil {self.config.name}: its two switches want different pulses")

        self._check_pulse_power(rule.pulse.power)
        self.rule = replace(rule, inputs=inputs | {switch})
        self._set_up(self.rule)
        self._map(switch, fires=True)

    def remove_rule(self, switch: int) -> None:
        if self.rule is None or switch not in self.rule.inputs:
            return
        self._map(switch, fires=False)
        inputs = self.rule.inputs - {switch}

        if inputs:
            self.rule = replace(self.rule, inputs=inputs)
            return
        self.rule = None
        self.disable()

    def remove_rules(self) -> None:
        for switch in sorted(self.rule.inputs) if self.rule is not None else ():
            self.remove_rule(switch)

    def _map(self, switch: int, fires: bool) -> None:
        self._mapped[switch] = fires
        self._mapped_at = self.board.chain.host.now()
        self._send(self._mapping(switch, fires))

    def mappings(self) -> bytes:
        """Which switches fire it and which don't any more, to say again."""
        if self._mapped:
            self._mapped_at = self.board.chain.host.now()
        return b"".join(self._mapping(switch, fires) for switch, fires in self._mapped.items())

    def report(self) -> str:
        """What its board was last told about firing it, for a flipper's log: ``c_flipper1
        (0-3-0, legacy OPP 0.3.0.1): input 24 fires it, 32 ms then hold 12/16, can cancel; told
        0.42 s ago``. The boards never say when a rule fires a coil."""
        where = self._where()
        rule = self.rule
        if rule is None:
            return f"{where}: no switch fires it"

        inputs = ", ".join(str(switch) for switch in sorted(rule.inputs))
        cancel = ", can cancel" if rule.can_cancel else ""
        waiting = "" if self._sent == rule else ", after a pulse from the game"
        firing = f"{rule.pulse.duration} ms{self._holding(rule)}{cancel}{waiting}"
        return f"{where}: input {inputs} fires it, {firing}{self._told()}"

    def _where(self) -> str:
        board = self.board
        kind = "legacy OPP" if board.chain.legacy else "CobraPin"
        firmware = protocol.firmware_name(board.firmware)
        return f"{self.config.name} ({self.number}, {kind} {firmware})"

    def _holding(self, rule: Setup) -> str:
        flags, hold = self._hold(rule.hold_power)
        match rule.hold_power, flags:
            case 0 | 0.0, _:
                return ""
            case _, protocol.FULL_HOLD:
                return " then full hold"
            case _:
                return f" then hold {hold}/{HOLD_STEPS}"

    def _told(self) -> str:
        if self._mapped_at is None:
            return ""
        return f"; told {self.board.chain.host.now() - self._mapped_at:.2f} s ago"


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

    A coil the config names has been set up already. Any other is blanked here, as OPP's interface
    document says to: the input next to it is part of a coil's setup, not only of the board's
    mapping.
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
            protocol.message(board.address, protocol.CONFIGURE_COIL, coil, 0, 0, 0)
        )
    return b"".join((*messages, bytes((protocol.END,))))
