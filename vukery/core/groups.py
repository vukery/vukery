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

**A ladder** counts steps on a light group, one light a step (bonus X, a
mystery ladder, a countdown). ``advance()`` takes the next step and posts
``<name>_advanced`` (``step``, counting from 1, and ``left``); the last step
posts ``<name>_complete``, and further advances do nothing until ``reset()``.
It goes up the group, first light first, unless ``is_going_down``; and each
step lights its light, unless ``will_unlight``: then they all start lit, and
each step puts one out. ``steps`` names them, a name for each light (tiers, say:
``["50", "50", "500", …]``), for the events and for a ladder of the game's own
(a subclass) to light its own way: its ``color_of(step, name, ladder)`` gives a
step's color, ``color`` unless it says otherwise.

**A counter** is a ladder with no lights: ``Counter(5)``, or a name for each
step. A game's own counter or ladder (a subclass) shows how far it's got its
way, in ``shown(counter)``, after each change.

**Each player keeps their own:** the state is the player variable named
after the bank or ladder (``player.lanes`` is ``"x.x"``, lit and unlit;
``player.bonus_x`` is the step), so a half-lit bank comes back on that
player's next ball, and scenes can read it. ``is_persistent=False`` starts it
over each time the mode starts instead.

The lights show at the mode's priority while it runs, lit in ``color``;
unlit lights show what's under them (a show, or off).
"""

from collections.abc import Iterable, Sequence
from dataclasses import KW_ONLY, dataclass
from functools import partial
from typing import TYPE_CHECKING, Any, cast, overload

from vukery.core.errors import ConfigError
from vukery.core.events import Handler

if TYPE_CHECKING:
    from vukery.core.modes import Mode
    from vukery.devices.light import Light

Names = str | Sequence[str]
LIT, UNLIT = "x", "."


def events_named(mode: Mode, names: Names) -> list[str]:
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

    groups = machine.light_groups
    return [
        light
        for name in listed
        for light in (groups[name] if name in groups else [machine.lights[name]])
    ]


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

    def scenes(self) -> tuple[Any, ...]:
        """The scene functions it shows itself, for its mode to define (a mystery's)."""
        return ()

    def sounds(self) -> tuple[str, ...]:
        """The sounds it plays itself, for vukery's own to be there if the game has none."""
        return ()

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

    def _starts(self, is_persistent: bool, value: Any) -> None:
        """Its player variable, for a player who has none yet: its starting value, so it's there
        to read from the first ball."""
        player = self.mode.player
        if is_persistent and player is not None:
            player.put(self.name, value)

    def _lights(self) -> list[Light]:
        raise NotImplementedError


# --- banks


@dataclass(eq=False)
class Bank(Part["RunningBank"]):
    """``switches``: a switch group or names; ``lights``: a light group or names, as many, in the
    same order. ``rotate_left_on`` / ``rotate_right_on``: switches or events that shift what's
    lit (lane change). ``name``: its events and player variable (default: the attribute's
    name). ``color``: one for them all, or a list, one for each light (in the same order)."""

    switches: Names
    lights: Names
    _: KW_ONLY
    color: Any = "white"
    is_in_order: bool = False
    rotate_left_on: Names = ()
    rotate_right_on: Names = ()
    will_reset_on_complete: bool = True
    is_persistent: bool = True
    name: str = ""

    def bind(self, mode: Mode) -> RunningBank:
        return RunningBank(self, mode)


class RunningBank(Running):
    """What a ``Bank`` is as its mode runs: ``self.<name>`` on the mode."""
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
        self.colors = _colors(bank.color, len(self.lights), where)
        self.lit = [False] * len(self.lights)

    def __repr__(self) -> str:
        return f"<Bank {self.name}: {self.pattern}>"

    @property
    def pattern(self) -> str:
        """What's lit, in order: ``"x.x"``."""
        return "".join(LIT if lit else UNLIT for lit in self.lit)

    @property
    def is_complete(self) -> bool:
        """Every one of its switches is lit."""
        return all(self.lit)

    def start(self) -> None:
        super().start()
        for index, switch in enumerate(self.switches):
            self._on(f"{switch}_active", partial(self._event, self.hit, index))
        for event in events_named(self.mode, self.bank.rotate_left_on):
            self._on(event, partial(self._event, self.rotate, -1))
        for event in events_named(self.mode, self.bank.rotate_right_on):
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
        """Put them all out (kept for the player, if it's persistent)."""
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
        if saved is None:
            self._starts(self.bank.is_persistent, self.pattern)
        self._show()

    def _show(self) -> None:
        for light, lit, color in zip(self.lights, self.lit, self.colors, strict=True):
            if lit:
                light.color(color, priority=self.mode.priority, key=self.key)
            else:
                light.remove(self.key)

    def _lights(self) -> list[Light]:
        return self.lights


def _colors(color: Any, count: int, where: str) -> list[Any]:
    """A bank's color for each light: its one color, or its list of them."""
    match color:
        case list() | tuple() if all(isinstance(each, str) for each in cast(list[Any], color)):
            colors = list(cast(list[Any], color))
        case _:
            return [color] * count
    if len(colors) != count:
        raise ConfigError(f"{where}: {len(colors)} colors for {count} lights: one for each light")
    return colors


# --- counters and ladders


@dataclass(eq=False)
class Counter(Part["RunningCounter"]):
    """``steps``: how many, or a name for each (``["B", "O", "M", "B", "S"]``). ``name``: its
    events and player variable (default: the attribute's name)."""

    steps: int | Sequence[str]
    _: KW_ONLY
    is_persistent: bool = True
    name: str = ""

    def bind(self, mode: Mode) -> RunningCounter:
        return RunningCounter(self, mode, _steps(self.steps))

    def shown(self, counter: RunningCounter) -> None:
        """After every change, and as it starts: a game's own counter shows it its way here (a
        slide, a sound). ``counter.step``, ``counter.left`` and ``counter.name_of(step)`` say
        how far it's got."""


def _steps(steps: int | Sequence[str]) -> list[str]:
    """A name for each step: "" for each of a number of them."""
    return [""] * steps if isinstance(steps, int) else list(steps)


@dataclass(eq=False)
class Ladder(Part["RunningLadder"]):
    """A counter shown on lights. ``lights``: a light group or names, bottom step first, one a
    step. ``steps``: a name for each, in the same order. ``is_going_down``: the steps take them
    from the last to the first. ``will_unlight``: they start lit, and each step puts one out."""

    lights: Names
    _: KW_ONLY
    color: Any = "white"
    steps: Sequence[str] = ()
    is_going_down: bool = False
    will_unlight: bool = False
    is_persistent: bool = True
    name: str = ""

    def bind(self, mode: Mode) -> RunningLadder:
        return RunningLadder(self, mode)

    def color_of(self, step: int, name: str, ladder: RunningLadder) -> Any:
        """The color step ``step`` (from 1, named ``name``, or "") is lit in, while ``ladder``
        has got as far as ``ladder.step``: a game's own ladder says otherwise."""
        return self.color

    def shown(self, counter: RunningCounter) -> None:
        """As a counter's: after every change, besides its lights."""


class RunningCounter(Running):
    """What a ``Counter`` is as its mode runs: ``self.<name>`` on the mode."""
    def __init__(self, part: Counter | Ladder, mode: Mode, names: list[str]):
        super().__init__(mode, part.name)
        self.part, self.names, self.step = part, names, 0

    def __repr__(self) -> str:
        return f"<{type(self.part).__name__} {self.name}: {self.step} of {len(self.names)}>"

    @property
    def is_complete(self) -> bool:
        """It has counted up to its last step."""
        return self.step >= len(self.names)

    @property
    def left(self) -> int:
        """The steps still to go."""
        return len(self.names) - self.step

    def name_of(self, step: int) -> str:
        """Step ``step``'s name (from 1), or "" if its steps aren't named."""
        return self.names[step - 1] if 0 < step <= len(self.names) else ""

    def advance(self, steps: int = 1) -> None:
        """Take the next ``steps`` steps, posting ``<name>_advanced`` for each, and
        ``<name>_complete`` with the last."""
        for _ in range(steps):
            if self.is_complete:
                break
            self.step += 1
            self.mode.post(self.name + "_advanced", **self._told())
            if self.is_complete:
                self.mode.post(f"{self.name}_complete")
        self._save()

    def _told(self) -> dict[str, Any]:
        told: dict[str, Any] = {"step": self.step, "left": self.left}
        return told | {"step_name": self.name_of(self.step)} if any(self.names) else told

    def reset(self) -> None:
        """Back to step 0 (kept for the player, if it's persistent)."""
        self.step = 0
        self._save()

    def _save(self) -> None:
        player = self.mode.player
        if self.part.is_persistent and player is not None:
            player.put(self.name, self.step)
        self._show()

    def start(self) -> None:
        if self.part.is_persistent:
            self._on(f"player_{self.name}", self._changed)
        super().start()

    def _changed(self, value: Any = None, player_num: int = 0, **_: Any) -> None:
        """Its player variable, set by something else (a spec, a cue): it's the count."""
        player = self.mode.player
        if player is not None and player_num == player.number and value != self.step:
            self._load()

    def _load(self) -> None:
        player = self.mode.player
        saved = player.get(self.name) if self.part.is_persistent and player is not None else None
        self.step = min(saved, len(self.names)) if isinstance(saved, int) and saved >= 0 else 0
        if saved is None:
            self._starts(self.part.is_persistent, self.step)
        self._show()

    def _show(self) -> None:
        self.part.shown(self)

    def _lights(self) -> list[Light]:
        return []


class RunningLadder(RunningCounter):
    """What a ``Ladder`` is as its mode runs: a counter shown on its lights."""
    def __init__(self, ladder: Ladder, mode: Mode):
        where = f"{type(mode).__name__}.{ladder.attribute}"
        lights = lights_named(mode, ladder.lights, where)
        if ladder.steps and len(ladder.steps) != len(lights):
            raise ConfigError(f"{where}: {len(ladder.steps)} steps for {len(lights)} lights")
        super().__init__(ladder, mode, list(ladder.steps) or [""] * len(lights))
        self.ladder, self.lights = ladder, lights

    def _show(self) -> None:
        ladder = self.ladder
        steps = reversed(self.lights) if ladder.is_going_down else self.lights
        for number, light in enumerate(steps, start=1):
            if (number <= self.step) != ladder.will_unlight:
                color = ladder.color_of(number, self.name_of(number), self)
                light.color(color, priority=self.mode.priority, key=self.key)
            else:
                light.remove(self.key)
        ladder.shown(self)

    def _lights(self) -> list[Light]:
        return self.lights
