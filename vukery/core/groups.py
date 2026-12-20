"""Banks and ladders: the inserts a game lights one at a time, kept for each player.

Both are declared on a mode, like its ``scoring``::

    from vukery import Bank, Ladder, Mode, on

    class Lanes(Mode):
        start_on = "ball_started"

        lanes = Bank(
            "lanes",
            "l_lanes",
            rotate_left_on="s_left_flipper",
            rotate_right_on="s_right_flipper",
        )
        bonus_x = Ladder("l_bonus_x")

        @on.event("lanes_complete")
        def advance_bonus_x(self, **_):
            self.bonus_x.advance()

**A bank** pairs a switch group with a light group of the same length (or
lists of names). Hitting a switch lights its light; once every light is lit
the bank is complete. ``is_in_order`` lights only the next one in order (MPF's
sequences); lane change rotates which are lit (MPF's shot group rotation).
Events: ``<name>_hit`` (``index``, ``switch``, ``lit``: whether the hit lit
it), ``<name>_lit`` (``index``) and ``<name>_complete``. Once complete, it
starts over unlit (``will_reset_on_complete``).

**A ladder** is a light group lit from the bottom up, one step at a time
(bonus X, a mystery ladder). ``advance()`` lights the next step and posts
``<name>_advanced`` (``step``, counting from 1); the top step posts
``<name>_complete``, and further advances do nothing until ``reset()``.

**Each player keeps their own:** the state is the player variable named
after the bank or ladder (``player.lanes`` is ``"x.x"``, lit and unlit;
``player.bonus_x`` is the step), so a half-lit bank comes back on that
player's next ball, and scenes can read it. ``is_persistent=False`` starts it
over each time the mode starts instead.

The lights show at the mode's priority while it runs, lit in ``color``;
unlit lights show what's under them (a show, or off).
"""

from collections.abc import Iterable, Sequence
from functools import partial
from typing import TYPE_CHECKING, Any, cast, overload

from vukery.core.errors import ConfigError
from vukery.core.events import Handler

if TYPE_CHECKING:
    from vukery.core.modes import Mode
    from vukery.devices.light import Light

Names = str | Sequence[str]
LIT, UNLIT = "x", "."


def _events(mode: Mode, names: Names) -> list[str]:
    """Switch names become their ``_active`` events; anything else is an event."""
    listed = [names] if isinstance(names, str) else list(names)
    return [f"{name}_active" if name in mode.machine.switches.switches else name for name in listed]


def lights_named(mode: Mode, names: str | Iterable[str], where: str) -> list[Light]:
    """The lights these names say, in order: each a light or a light group."""
    machine = mode.machine
    listed = [names] if isinstance(names, str) else list(names)
    known = {*machine.lights, *machine.light_groups}
    if unknown := [name for name in listed if name not in known]:
        raise ConfigError(f"{where}: no light or light group named {', '.join(unknown)}")

    found: list[Light] = []
    for name in listed:
        if name in machine.light_groups:
            found.extend(machine.light_groups[name])
        else:
            found.append(machine.lights[name])
    return found


def _switches(mode: Mode, names: Names, where: str) -> list[str]:
    machine = mode.machine
    if isinstance(names, str) and names in machine.switch_groups:
        return [switch.name for switch in machine.switch_groups[names]]
    listed = [names] if isinstance(names, str) else list(names)
    if unknown := [name for name in listed if name not in machine.switches.switches]:
        raise ConfigError(f"{where}: no switch or switch group named {', '.join(unknown)}")
    return listed


class Part[R]:
    """Something declared on a mode that runs with it: one per mode instance
    (``mode.<attribute>``)."""

    name: str = ""

    def __set_name__(self, owner: type, name: str) -> None:
        if not self.name:
            self.name = name
        self.attribute = name

    @overload
    def __get__(self, mode: None, owner: type) -> Part[R]: ...
    @overload
    def __get__(self, mode: Mode, owner: type) -> R: ...

    def __get__(self, mode: Mode | None, owner: type) -> Part[R] | R:
        if mode is None:
            return self
        running: dict[str, Any] = mode.__dict__.setdefault("_running_parts", {})
        if self.attribute not in running:
            running[self.attribute] = self.bind(mode)
        return running[self.attribute]

    def bind(self, mode: Mode) -> R:
        raise NotImplementedError

    def mode_started(self, mode: Mode) -> None:
        """Its mode has started."""
        cast(Any, self.__get__(mode, type(mode))).start()

    def mode_stopped(self, mode: Mode) -> None:
        cast(Any, self.__get__(mode, type(mode))).stop()


class Running:
    """A part, running on one mode."""

    def __init__(self, mode: Mode, name: str):
        self.mode, self.name = mode, name
        self.key = f"{mode.name}.{name}"
        self._handlers: list[Handler] = []

    def _on(self, event: str, callback: Any) -> None:
        self._handlers.append(
            self.mode.events.add_handler(event, callback, priority=self.mode.priority)
        )

    def start(self) -> None:
        self._on("player_turn_started", self._turn)
        self._load()

    def _turn(self, **_: Any) -> None:
        self._load()

    def stop(self) -> None:
        self.mode.events.remove_handlers(self._handlers)
        self._handlers = []
        for light in self._lights():
            light.remove(self.key)

    def _load(self) -> None:
        raise NotImplementedError

    def _lights(self) -> list[Light]:
        raise NotImplementedError


# --- banks


class Bank(Part["RunningBank"]):
    def __init__(
        self,
        switches: Names,
        lights: Names,
        *,
        color: Any = "white",
        is_in_order: bool = False,
        rotate_left_on: Names = (),
        rotate_right_on: Names = (),
        will_reset_on_complete: bool = True,
        is_persistent: bool = True,
        name: str = "",
    ):
        """``switches``: a switch group or names; ``lights``: a light group or names, as many, in
        the same order. ``rotate_left_on`` / ``rotate_right_on``: switches or events that shift
        what's lit (lane change). ``name``: its events and player variable (default: the
        attribute's name)."""
        self.switches, self.lights, self.color = switches, lights, color
        self.is_in_order = is_in_order
        self.will_reset_on_complete = will_reset_on_complete
        self.is_persistent = is_persistent
        self.rotate_left_on, self.rotate_right_on = rotate_left_on, rotate_right_on
        self.name = name

    def bind(self, mode: Mode) -> RunningBank:
        return RunningBank(self, mode)


class RunningBank(Running):
    def __init__(self, bank: Bank, mode: Mode):
        super().__init__(mode, bank.name)
        where = f"{type(mode).__name__}.{bank.attribute}"
        self.bank = bank
        self.switches = _switches(mode, bank.switches, where)
        self.lights = lights_named(mode, bank.lights, where)
        if len(self.switches) != len(self.lights):
            raise ConfigError(
                f"{where}: {len(self.switches)} switches and {len(self.lights)} lights: "
                "a bank needs one light for each switch"
            )
        self.lit = [False] * len(self.lights)

    def __repr__(self) -> str:
        return f"<Bank {self.name}: {self.pattern}>"

    @property
    def pattern(self) -> str:
        """What's lit, in order: ``"x.x"``."""
        return "".join(LIT if lit else UNLIT for lit in self.lit)

    @property
    def is_complete(self) -> bool:
        return all(self.lit)

    def start(self) -> None:
        super().start()
        for index, switch in enumerate(self.switches):
            self._on(f"{switch}_active", partial(self._event, self.hit, index))
        for event in _events(self.mode, self.bank.rotate_left_on):
            self._on(event, partial(self._event, self.rotate, -1))
        for event in _events(self.mode, self.bank.rotate_right_on):
            self._on(event, partial(self._event, self.rotate, 1))

    @staticmethod
    def _event(action: Any, value: int, **_: Any) -> None:
        action(value)

    def hit(self, index: int) -> None:
        """Its switch at ``index`` was hit: light it (in order, only if it's the next one)."""
        is_next = not self.bank.is_in_order or index == self.lit.index(False)
        lights = not self.lit[index] and is_next
        self.mode.post(f"{self.name}_hit", index=index, switch=self.switches[index], lit=lights)
        if lights:
            self.light(index)

    def light(self, index: int) -> None:
        """Light one, as if it was hit (an award that lights a lane, say)."""
        if self.lit[index]:
            return
        self.lit[index] = True
        self.mode.post(f"{self.name}_lit", index=index)
        if self.is_complete:
            self.mode.post(f"{self.name}_complete")
            if self.bank.will_reset_on_complete:
                self.lit = [False] * len(self.lit)
        self._save()

    def rotate(self, steps: int = 1) -> None:
        """Shift what's lit ``steps`` places right (negative: left), wrapping around."""
        steps %= len(self.lit)
        if not steps or self.is_complete or not any(self.lit):
            return
        self.lit = self.lit[-steps:] + self.lit[:-steps]
        self._save()

    def reset(self) -> None:
        self.lit = [False] * len(self.lit)
        self._save()

    def _save(self) -> None:
        player = self.mode.player
        if self.bank.is_persistent and player is not None:
            player.put(self.name, self.pattern)
        self._show()

    def _load(self) -> None:
        player = self.mode.player
        saved = player.get(self.name) if self.bank.is_persistent and player is not None else None
        if isinstance(saved, str) and len(saved) == len(self.lit):
            self.lit = [mark == LIT for mark in saved]
        else:
            self.lit = [False] * len(self.lit)
        self._show()

    def _show(self) -> None:
        for light, lit in zip(self.lights, self.lit, strict=True):
            if lit:
                light.color(self.bank.color, priority=self.mode.priority, key=self.key)
            else:
                light.remove(self.key)

    def _lights(self) -> list[Light]:
        return self.lights


# --- ladders


class Ladder(Part["RunningLadder"]):
    def __init__(
        self,
        lights: Names,
        *,
        color: Any = "white",
        is_persistent: bool = True,
        name: str = "",
    ):
        """``lights``: a light group or names, bottom step first."""
        self.lights, self.color, self.is_persistent = lights, color, is_persistent
        self.name = name

    def bind(self, mode: Mode) -> RunningLadder:
        return RunningLadder(self, mode)


class RunningLadder(Running):
    def __init__(self, ladder: Ladder, mode: Mode):
        super().__init__(mode, ladder.name)
        self.ladder = ladder
        self.lights = lights_named(mode, ladder.lights, f"{type(mode).__name__}.{ladder.attribute}")
        self.step = 0

    def __repr__(self) -> str:
        return f"<Ladder {self.name}: {self.step} of {len(self.lights)}>"

    @property
    def is_complete(self) -> bool:
        return self.step >= len(self.lights)

    def advance(self, steps: int = 1) -> None:
        """Light the next ``steps`` steps, posting ``<name>_advanced`` for each, and
        ``<name>_complete`` at the top."""
        for _ in range(steps):
            if self.is_complete:
                break
            self.step += 1
            self.mode.post(f"{self.name}_advanced", step=self.step)
            if self.is_complete:
                self.mode.post(f"{self.name}_complete")
        self._save()

    def reset(self) -> None:
        self.step = 0
        self._save()

    def _save(self) -> None:
        player = self.mode.player
        if self.ladder.is_persistent and player is not None:
            player.put(self.name, self.step)
        self._show()

    def _load(self) -> None:
        player = self.mode.player
        saved = player.get(self.name) if self.ladder.is_persistent and player is not None else None
        self.step = min(saved, len(self.lights)) if isinstance(saved, int) and saved >= 0 else 0
        self._show()

    def _show(self) -> None:
        for number, light in enumerate(self.lights, start=1):
            if number <= self.step:
                light.color(self.ladder.color, priority=self.mode.priority, key=self.key)
            else:
                light.remove(self.key)

    def _lights(self) -> list[Light]:
        return self.lights
