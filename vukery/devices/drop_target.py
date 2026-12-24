"""Drop targets (MPF: ``drop_targets:``) and drop target banks (MPF: ``drop_target_banks:``).

As MPF's drop target devices. A **drop target** is a switch that stays
active while the target is down. It may have a ``reset_coil`` (to raise it)
and a ``knockdown_coil`` (to drop it). A **bank** groups targets and knows
when they're all down; it may have its own ``reset_coil`` or ``reset_coils``,
which raise every target at once::

    drop_targets:
      dt_left:
        switch: s_dt_left
      dt_center:
        switch: s_dt_center
      dt_right:
        switch: s_dt_right
    drop_target_banks:
      dt_bank:
        drop_targets: dt_left, dt_center, dt_right
        reset_coil: c_dt_bank_reset
        reset_events:
          drop_target_bank_dt_bank_down: 1s   # a second after the last one drops

From code: ``machine.drop_targets["dt_left"].knockdown()``,
``machine.drop_target_banks["dt_bank"].reset()``; ``.is_complete`` is whether
it's down (a bank: all of them). A bank's ``down`` and ``up`` count its
targets.

- **Down and up** come from the switch. A change counts as playfield
  activity (for ball search), so the switch mustn't also be tagged
  ``playfield_active``.
- **Resetting** pulses the reset coils of what's down (a bank's own coils,
  and those of its targets that are down, each once). Each time a coil
  fires, the switches are ignored for ``ignore_switch_ms`` (the target
  bounces), and then read again. With ``max_reset_attempts``, a target still
  down then is reset again, up to that many times.
- **Ball search** pulses a target's coils (phase 1: put it back as it is;
  phase 2 and 3: both ways) and a bank's own reset coils.
- **Keep up** (``enable_keep_up_events``) holds a target's reset coil on,
  so it can't drop; that needs hold power on the coil.

Events (MPF's): ``drop_target_<name>_down`` and ``_up`` (``device``);
``drop_target_bank_<name>_down``, ``_up`` and ``_mixed`` (``prev_value``,
``down``: the targets down), each posted once per change.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Any, ClassVar

from vukery.core.clock import Timer
from vukery.core.errors import ConfigError, RenamedState, unknown_settings
from vukery.core.log import Logs
from vukery.core.yaml_values import ms_time, names, timed_events
from vukery.devices.device_events import on_events

if TYPE_CHECKING:
    from vukery.core.machine import Machine
    from vukery.core.switches import Switch
    from vukery.devices.coil import Coil

TimedEvents = tuple[tuple[str, float], ...]
TARGET_SETTINGS = frozenset(
    {
        "switch",
        "reset_coil",
        "knockdown_coil",
        "reset_events",
        "knockdown_events",
        "enable_keep_up_events",
        "disable_keep_up_events",
        "ball_search_order",
        "max_reset_attempts",
        "max_knockdown_attempts",
        "ignore_switch_ms",
        "playfield",
        "is_debugging",
    }
)
BANK_SETTINGS = frozenset(
    {
        "drop_targets",
        "reset_coil",
        "reset_coils",
        "reset_events",
        "reset_on_complete",
        "ball_search_order",
        "max_reset_attempts",
        "ignore_switch_ms",
        "playfield",
        "is_debugging",
    }
)
LATER = frozenset({"reset_coil_max_wait_ms", "knockdown_coil_max_wait_ms"})   # MPF's coil queueing
RESET_EVENTS: TimedEvents = (("ball_starting", 0.0), ("machine_reset_phase_3", 0.0))
BALL_SEARCH_STEP = 0.1   # MPF: the second coil, 100ms after the first


def _check(data: dict[str, Any], where: str, settings: frozenset[str]) -> None:
    if later := sorted(set(data) & LATER):
        raise ConfigError(f"{where}: not supported yet: {', '.join(later)}")
    if unknown := sorted(set(data) - settings):
        raise unknown_settings(f"{where}", unknown)
    if data.get("playfield", "playfield") != "playfield":
        raise ConfigError(f"{where}: playfield: there's one playfield, named playfield")


def _timed(data: dict[str, Any], key: str, where: str, default: TimedEvents = ()) -> TimedEvents:
    return timed_events(data[key], f"{where}: {key}") if key in data else default


def _coil(machine: Machine, name: Any, where: str) -> Coil | None:
    if name is None:
        return None
    if str(name) not in machine.coils:
        raise ConfigError(f"{where}: no coil named {name!r}")
    return machine.coils[str(name)]


def _attempts(data: dict[str, Any], key: str = "max_reset_attempts") -> int | None:
    value = data.get(key)
    return None if value is None else int(value)


@dataclass(frozen=True)
class DropTargetConfig:
    name: str
    switch: str
    reset_coil: str | None = None
    knockdown_coil: str | None = None
    reset_events: TimedEvents = RESET_EVENTS
    knockdown_events: TimedEvents = ()
    enable_keep_up_events: TimedEvents = ()
    disable_keep_up_events: TimedEvents = ()
    ball_search_order: int = 100   # 0 leaves it out of ball search
    max_reset_attempts: int | None = None
    max_knockdown_attempts: int | None = None
    ignore_switch_ms: float = 0.5  # in seconds (YAML: MPF's ms)
    is_debugging: bool = False

    @classmethod
    def from_yaml(cls, name: str, data: dict[str, Any]) -> DropTargetConfig:
        where = f"drop_targets: {name}"
        _check(data, where, TARGET_SETTINGS)
        if not data.get("switch"):
            raise ConfigError(f"{where}: needs a switch")
        return cls(
            name=name,
            switch=str(data["switch"]),
            reset_coil=data.get("reset_coil"),
            knockdown_coil=data.get("knockdown_coil"),
            reset_events=_timed(data, "reset_events", where, RESET_EVENTS),
            knockdown_events=_timed(data, "knockdown_events", where),
            enable_keep_up_events=_timed(data, "enable_keep_up_events", where),
            disable_keep_up_events=_timed(data, "disable_keep_up_events", where),
            ball_search_order=int(data.get("ball_search_order", 100)),
            max_reset_attempts=_attempts(data),
            max_knockdown_attempts=_attempts(data, "max_knockdown_attempts"),
            ignore_switch_ms=ms_time(
                data.get("ignore_switch_ms", 500),
                f"{where}: ignore_switch_ms",
            ),
            is_debugging=bool(data.get("is_debugging", False)),
        )


@dataclass(frozen=True)
class DropTargetBankConfig:
    name: str
    drop_targets: tuple[str, ...]
    reset_coils: tuple[str, ...] = ()   # reset_coil and reset_coils together
    reset_events: TimedEvents = RESET_EVENTS
    reset_on_complete: float | None = None
    ball_search_order: int = 100
    max_reset_attempts: int | None = None
    ignore_switch_ms: float = 0.5
    is_debugging: bool = False

    @classmethod
    def from_yaml(cls, name: str, data: dict[str, Any]) -> DropTargetBankConfig:
        where = f"drop_target_banks: {name}"
        _check(data, where, BANK_SETTINGS)
        targets = names(data.get("drop_targets"), f"{where}: drop_targets")
        if not targets:
            raise ConfigError(f"{where}: needs drop_targets")
        coils = names(data.get("reset_coil"), f"{where}: reset_coil") + names(
            data.get("reset_coils"),
            f"{where}: reset_coils",
        )
        complete = data.get("reset_on_complete")
        return cls(
            name=name,
            drop_targets=targets,
            reset_coils=tuple(dict.fromkeys(coils)),
            reset_events=_timed(data, "reset_events", where, RESET_EVENTS),
            reset_on_complete=None
            if complete is None
            else ms_time(complete, f"{where}: reset_on_complete"),
            ball_search_order=int(data.get("ball_search_order", 100)),
            max_reset_attempts=_attempts(data),
            ignore_switch_ms=ms_time(
                data.get("ignore_switch_ms", 500),
                f"{where}: ignore_switch_ms",
            ),
            is_debugging=bool(data.get("is_debugging", False)),
        )


class _Target(RenamedState, Logs):
    """A drop target's switch, read as its coils fire, and those coils."""

    renamed_state: ClassVar[dict[str, str]] = {"complete": "is_complete"}
    config: DropTargetConfig
    name: str
    machine: Machine
    switch: Switch
    reset_coil: Coil | None
    knockdown_coil: Coil | None
    banks: list[DropTargetBank]
    is_complete: bool
    _muted: set[object]
    _ignoring: Timer | None = None

    # --- the switch

    def mute(self, source: object) -> None:
        """Ignore the switch until ``unmute(source)`` (MPF: ``switch.mute``)."""
        self._muted.add(source)

    def unmute(self, source: object) -> None:
        self._muted.discard(source)

    def _switch_changed(self, **_: Any) -> None:
        if not self._muted:
            self.update(reconcile=False)

    def update(self, reconcile: bool = True) -> None:
        """Read the switch. Unless reconciling (after a reset), a change is playfield activity."""
        down = bool(self.switch.state)
        if not reconcile:
            self.machine.playfield.switch_hit()
        if down == self.is_complete:
            return
        self.is_complete = down
        self.debug_log("Down" if down else "Up")
        self.machine.events.post(f"drop_target_{self.name}_{'down' if down else 'up'}", device=self)
        for bank in self.banks:
            bank.member_target_change(reconcile)

    def _ignore_switch(self, attempt: int | None = None, action: str = "reset") -> None:
        """Ignore the switch for ``ignore_switch_ms`` (it bounces as the coil fires), then read
        it."""
        self.mute(self)
        if self._ignoring is not None:
            self._ignoring.cancel()
        self._ignoring = self.machine.clock.call_later(
            self.config.ignore_switch_ms,
            self._restore,
            attempt,
            action,
        )

    def _restore(self, attempt: int | None, action: str = "reset") -> None:
        self._ignoring = None
        self.unmute(self)
        self.update(reconcile=True)
        if attempt:
            self._try_again(attempt, action)

    def _try_again(self, attempt: int, action: str) -> None:
        """Still down after a reset, or up after a knockdown: again, up to its attempts."""
        is_reset = action == "reset"
        if self.is_complete != is_reset:
            return
        most = self.config.max_reset_attempts if is_reset else self.config.max_knockdown_attempts
        state = "down" if self.is_complete else "up"
        if attempt < (most or 0):
            self.debug_log("Still %s after %s attempt %s: trying again", state, action, attempt)
            (self.reset if is_reset else self.knockdown)(attempt + 1)
        else:
            # a coil that doesn't work, or a target that's stuck: someone needs to look at it
            self.error_log("Still %s after %s %s attempt(s): giving up", state, attempt, action)

    # --- actions

    def reset(self, attempt: int | None = None) -> None:
        """Raise it, if it's down and has a reset coil (a bank's coil raises it otherwise)."""
        if self.reset_coil is None or not self.is_complete:
            return
        if self.config.max_reset_attempts and attempt is None:
            attempt = 1
        self._ignore_switch(attempt)
        self.reset_coil.pulse()

    def knockdown(self, attempt: int | None = None) -> None:
        """Drop it, if it's up and has a knockdown coil."""
        if self.knockdown_coil is None or self.switch.state:
            return
        if self.config.max_knockdown_attempts and attempt is None:
            attempt = 1
        self._ignore_switch(attempt, "knockdown")
        self.knockdown_coil.pulse()

    def enable_keep_up(self) -> None:
        """Hold the reset coil on, so the target stays up."""
        if self.reset_coil is not None:
            self.reset_coil.enable()

    def disable_keep_up(self) -> None:
        if self.reset_coil is not None:
            self.reset_coil.disable()


class DropTarget(_Target):

    def __init__(self, config: DropTargetConfig, machine: Machine):
        self.config, self.name, self.machine = config, config.name, machine
        self.configure_logging(f"devices.drop_target.{self.name}", config.is_debugging)
        where = f"drop_targets: {self.name}"
        self.switch = _own_switch(machine, config.switch, where)
        self.reset_coil, self.knockdown_coil = (
            _coil(machine, config.reset_coil, f"{where}: reset_coil"),
            _coil(machine, config.knockdown_coil, f"{where}: knockdown_coil"),
        )
        self.banks: list[DropTargetBank] = []
        self.is_complete = bool(self.switch.state)
        # who's ignoring the switch: this target, or a bank resetting it
        self._muted: set[object] = set()
        self._listen()

    def _listen(self) -> None:
        machine, config = self.machine, self.config
        for state in ("active", "inactive"):
            machine.events.add_handler(
                f"{config.switch}_{state}",
                self._switch_changed,
                priority=2,
            )
        on_events(machine, config.reset_events, self.reset)
        on_events(machine, config.knockdown_events, self.knockdown)
        on_events(machine, config.enable_keep_up_events, self.enable_keep_up)
        on_events(machine, config.disable_keep_up_events, self.disable_keep_up)
        if config.ball_search_order and (self.reset_coil or self.knockdown_coil):
            machine.ball_search.register(config.ball_search_order, self.ball_search, self.name)

    def __repr__(self) -> str:
        return f"<DropTarget {self.name}: {'down' if self.is_complete else 'up'}>"

    def baseline(self) -> None:
        """Down or up as its switch is now (the machine's starting state): no events. The boards
        say how their switches are only after the devices are made."""
        self.is_complete = bool(self.switch.state)

    # --- ball search (MPF's phases)

    def ball_search(self, phase: int, iteration: int) -> bool:
        steps = self._search_steps(phase)
        if steps is None:
            return self._ball_search_as_it_is()
        self._then(*steps)
        return True

    def _search_steps(self, phase: int) -> tuple[Callable[[], None], Any] | None:
        """Phase 2, with both coils: the one that changes it, then the other. Phase 3: the one
        that changes it, then the other if it has one. Otherwise, as it is."""
        reset = self._ball_search_reset if self.reset_coil is not None else None
        knockdown = self._ball_search_knockdown if self.knockdown_coil is not None else None
        first, second = (reset, knockdown) if self.is_complete else (knockdown, reset)
        if first is not None and (phase == 3 or (phase == 2 and second is not None)):
            return first, second
        return None

    def _ball_search_as_it_is(self) -> bool:
        """Phase 1: fire the coil that leaves it as it is (up: reset; down: knockdown)."""
        if not self.is_complete and self.reset_coil is not None:
            self._ball_search_reset()
            return True
        if self.is_complete and self.knockdown_coil is not None:
            self._ball_search_knockdown()
            return True
        return False

    def _then(self, first: Any, second: Any) -> None:
        first()
        if second is not None:
            self.machine.clock.call_later(BALL_SEARCH_STEP, second)

    def _ball_search_reset(self) -> None:
        if self.reset_coil is not None:
            self._ignore_switch()
            self.reset_coil.pulse()

    def _ball_search_knockdown(self) -> None:
        if self.knockdown_coil is not None:
            self._ignore_switch()
            self.knockdown_coil.pulse()


class BankState(Enum):
    UNKNOWN = "unknown"
    UP = "up"
    DOWN = "down"
    MIXED = "mixed"


class _Counting(RenamedState, Logs):
    """How many of a bank's targets are down, and what it posts as that changes."""

    renamed_state: ClassVar[dict[str, str]] = {"complete": "is_complete"}
    config: DropTargetBankConfig
    name: str
    machine: Machine
    drop_targets: list[DropTarget]
    state: BankState
    is_complete: bool
    down: int
    up: int
    _resetting_on_complete: Timer | None = None

    def reset(self, attempt: int | None = None) -> bool:
        raise NotImplementedError     # the bank's

    def baseline(self) -> None:
        """Down, up or mixed as its targets are now (after theirs): no events."""
        self._count()
        self.state = (
            BankState.DOWN
            if self.down == len(self.drop_targets)
            else (BankState.UP if not self.down else BankState.MIXED)
        )
        self.is_complete = self.state is BankState.DOWN

    def _count(self) -> None:
        self.down = sum(1 for target in self.drop_targets if target.is_complete)
        self.up = len(self.drop_targets) - self.down

    def member_target_change(self, reconcile: bool = False) -> None:
        """A target went up or down. While reconciling (a reset's still settling), only count."""
        self._count()
        self.debug_log(
            "Up: %s, down: %s%s",
            self.up,
            self.down,
            " (reconciling)" if reconcile else "",
        )
        if reconcile:
            return
        if self.down == len(self.drop_targets):
            self._bank_down()
        elif not self.down:
            self._bank_up()
        else:
            self._bank_mixed()

    def _bank_down(self) -> None:
        if self.state is BankState.DOWN:
            return
        self.state, self.is_complete = BankState.DOWN, True
        self.debug_log("All down")
        if self.config.reset_on_complete is not None:
            self._resetting_on_complete = self.machine.clock.call_later(
                self.config.reset_on_complete,
                self.reset,
            )
        self.machine.events.post(f"drop_target_bank_{self.name}_down")

    def _bank_up(self) -> None:
        if self.state is BankState.UP:
            return
        self.state, self.is_complete = BankState.UP, False
        self.debug_log("All up")
        self.machine.events.post(f"drop_target_bank_{self.name}_up")

    def _bank_mixed(self) -> None:
        previous, self.state, self.is_complete = self.state, BankState.MIXED, False
        self.machine.events.post(
            f"drop_target_bank_{self.name}_mixed",
            prev_value=previous,
            down=self.down,
        )


class DropTargetBank(_Counting):
    _restoring: Timer | None = None

    def __init__(self, config: DropTargetBankConfig, machine: Machine):
        self.config, self.name, self.machine = config, config.name, machine
        self.configure_logging(f"devices.drop_target_bank.{self.name}", config.is_debugging)
        where = f"drop_target_banks: {self.name}"
        self.drop_targets = _targets(machine, config.drop_targets, where)
        self.reset_coils = [
            coil for name in config.reset_coils if (coil := _coil(machine, name, where))
        ]
        self.state, self.is_complete = BankState.UNKNOWN, False
        self.down = self.up = 0
        self.baseline()
        self._join()

    def _join(self) -> None:
        """Its targets tell it when they change; its reset events and ball search reset it."""
        for target in self.drop_targets:
            target.banks.append(self)
        on_events(self.machine, self.config.reset_events, self.reset)
        if self.config.ball_search_order and self.reset_coils:
            self.machine.ball_search.register(
                self.config.ball_search_order,
                self.ball_search,
                self.name,
            )

    def __repr__(self) -> str:
        return f"<DropTargetBank {self.name}: {self.down}/{len(self.drop_targets)} down>"

    # --- resetting

    def reset(self, attempt: int | None = None) -> bool:
        """Pulse each reset coil once: the bank's own, and those of its targets that are down.
        Whether any fired (none do when every target's up)."""
        if self.down == 0:
            self.debug_log("All up already: no reset")
            return False
        self.info_log("Resetting %s target(s)", self.down)
        coils = self._coils_to_reset()
        for coil in coils:
            coil.pulse()
        if self.config.ignore_switch_ms:
            self._restore_later(attempt)
        return bool(coils)

    def _coils_to_reset(self) -> list[Coil]:
        """Its own and its down targets' reset coils, each once. Its targets' switches are
        ignored as they fire, if it says so."""
        coils: list[Coil] = []
        for target in self.drop_targets:
            if target.reset_coil is not None and target.is_complete:
                coils.append(target.reset_coil)
            if self.config.ignore_switch_ms:
                target.mute(self)
        return list(dict.fromkeys([*coils, *self.reset_coils]))

    def _restore_later(self, attempt: int | None) -> None:
        if self.config.max_reset_attempts and attempt is None:
            attempt = 1
        if self._restoring is not None:
            self._restoring.cancel()
        self._restoring = self.machine.clock.call_later(
            self.config.ignore_switch_ms,
            self._restore,
            attempt,
        )

    def _restore(self, attempt: int | None) -> None:
        self._restoring = None
        for target in self.drop_targets:
            target.unmute(self)
            target.update(reconcile=True)
        self.member_target_change()
        if self.down and attempt is not None:
            self._try_again(attempt)

    def _try_again(self, attempt: int) -> None:
        if self.config.max_reset_attempts is None:
            return
        if attempt < self.config.max_reset_attempts:
            self.debug_log("%s still down after reset attempt %s: trying again", self.down, attempt)
            self.reset(attempt + 1)
        else:
            self.info_log("%s still down after %s reset attempt(s): giving up", self.down, attempt)

    def ball_search(self, phase: int, iteration: int) -> bool:
        """Every phase: reset what's down."""
        return self.reset()


def _own_switch(machine: Machine, name: str, where: str) -> Switch:
    """A drop target's switch, which counts as playfield activity itself."""
    switch = machine.switches[name]
    if "playfield_active" in switch.config.tags:
        raise ConfigError(
            f"{where}: switch {name} is tagged playfield_active; the drop target "
            "counts its own changes as playfield activity, so take that tag off"
        )
    return switch


def _targets(machine: Machine, names: tuple[str, ...], where: str) -> list[DropTarget]:
    if missing := [name for name in names if name not in machine.drop_targets]:
        raise ConfigError(f"{where}: drop_targets: no drop target named {', '.join(missing)}")
    return [machine.drop_targets[name] for name in names]
