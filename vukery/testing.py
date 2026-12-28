"""Testing a vukery game: RSpec-style specs on virtual time.

In a game's ``tests/`` (every spec that names ``game`` gets one, see
``vukery.pytest_plugin``)::

    from vukery.testing import expect

    def describe_base_mode():
        def it_scores_the_target(game):
            game.start_game()
            game.switch("s_target")
            expect(game.player.score).to_equal(1000)

The game runs in the ``test`` environment on a virtual clock: nothing
happens until the test does something, and ``advance()`` jumps time forward
instantly.

One verb per concept (no combined helpers): ``switch()`` changes switches,
``advance()`` moves time. "Hold a switch for 2 seconds" is two calls::

    game.switch("s_hole", state="active")
    game.advance(2)
"""

import asyncio
import re
import shutil
import tempfile
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from vukery.core.balls_home import POWERED_ON_SECONDS
from vukery.core.clock import VirtualClock, settle
from vukery.core.cue import Cue
from vukery.core.errors import ConfigError
from vukery.core.machine import Machine
from vukery.core.modes import Mode
from vukery.core.player import Player
from vukery.core.serial_ports import GameSerialPort
from vukery.core.switches import Switch
from vukery.dashboard.state import DashboardState
from vukery.devices.coil import Coil
from vukery.devices.light import Light, parse_color
from vukery.devices.segment_display import SegmentDisplay
from vukery.mc.state import MediaState

__all__ = ["GameRig", "expect"]

STEP_SECONDS = 0.1          # how often wait_for looks
PLAYING_OUT_SECONDS = 0.5   # between a player's moves, as play_out plays


class _Starting:
    """A game folder's machine, powered on in the test environment: what it posts, and what its
    displays and the dashboard would show."""

    loop: asyncio.AbstractEventLoop
    clock: VirtualClock
    machine: Machine
    posted: list[tuple[str, dict[str, Any]]]
    display: MediaState          # an in-process media controller on virtual time
    dashboard: DashboardState    # what vuk me would show
    _heard: dict[int, dict[str, Any]]     # the sounds that report back and are still going
    _own_data = True

    def _power_on(
        self,
        game_dir: Path,
        will_simulate_balls: bool,
        has_dashboard: bool,
        data_dir: Path | str | None,
    ) -> None:
        self.machine = Machine.from_folder(
            game_dir,
            env="test",
            clock=self.clock,
            dashboard=has_dashboard,
        )
        self._own_data = data_dir is None
        self.machine.data_dir = (
            Path(data_dir) if data_dir is not None else Path(tempfile.mkdtemp(prefix="vukery-"))
        )
        self.machine.platform.simulate_balls = will_simulate_balls
        self._listen()
        self.loop.run_until_complete(self.machine.start())
        self._show(has_dashboard)

    def _listen(self) -> None:
        """What's posted, and what the displays are told, from power-on: the first sounds too."""
        self.posted = []
        self.machine.events.monitors.append(
            lambda event, kwargs: self.posted.append((event, kwargs)),
        )
        # what the screens would show, entrances included
        self.display = MediaState(now=self.clock.now)
        self._heard = {}
        if self.machine.media is not None:
            self.machine.media.attach(self._receive)

    def _show(self, has_dashboard: bool) -> None:
        self.dashboard = DashboardState(now=self.clock.now)
        if self.machine.media is not None:
            # the scenes the modes defined as it started
            self.display.apply(self.machine.media.welcome())
            if has_dashboard:
                self.machine.media.attach(self.dashboard.apply, dashboard=True)

    def _receive(self, message: dict[str, Any]) -> None:
        """Every sound is heard as soon as it's played, and until it's stopped or finished."""
        self.display.apply(message)
        match message:
            case {"type": "sound", "action": "play", "report": True, "id": int() as sound_id}:
                self._heard[sound_id] = message
                self._tell_sound(sound_id, "played")
            case {"type": "sound", "action": "stop", "id": int() as sound_id} if (
                sound_id in self._heard
            ):
                self._tell_sound(sound_id, "stopped")
            case _:
                pass

    def _tell_sound(self, sound_id: int, action: str) -> None:
        if action == "stopped":
            del self._heard[sound_id]
        if self.machine.media is not None:
            message = {"type": "sound", "action": action, "id": sound_id}
            self.machine.media.handle(message, from_dashboard=False)

    def advance(self, seconds: float = 0.0) -> None:
        """Move time forward, letting everything that comes due happen."""
        self.clock.advance(seconds)

    def stop(self) -> None:
        """Stop the machine, at the end of a spec."""
        if self.loop.is_closed():
            return
        self.machine.stop("test finished")
        _cancel_pending(self.loop)
        settle(self.loop)
        self.loop.close()
        if self._own_data:
            shutil.rmtree(self.machine.data_dir, ignore_errors=True)


def _cancel_pending(loop: asyncio.AbstractEventLoop) -> None:
    pending = [task for task in asyncio.all_tasks(loop) if not task.done()]
    for task in pending:
        task.cancel()
    if pending:
        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))


def _switch_values(state: str | None) -> tuple[int, ...]:
    """What a switch is set to in turn: a tap is active, then inactive."""
    match state:
        case None:
            return (1, 0)
        case "active":
            return (1,)
        case "inactive":
            return (0,)
        case _:
            raise ValueError(f"state must be 'active' or 'inactive', got {state!r}")


class _Switching(_Starting):
    """What a spec does: switches, chance, events, and waiting for what it's after."""

    def switch(
        self,
        *names: str,
        state: str | None = None,
        hold: float = 0.0,
        times: int = 1,
        every: float = 0.0,
    ) -> None:
        """Change one or more switches, then let the machine react.

        - no ``state``: a tap (active, then inactive), held for ``hold`` seconds;
        - ``state="active"`` or ``"inactive"``: set it and leave it;
        - ``times`` / ``every``: repeat, ``every`` seconds apart.
        Several names change at the same moment.
        """
        for name in names:
            self.machine.switches[name]  # fail early on a typo
        values = _switch_values(state)
        for repeat in range(times):
            if repeat and every:
                self.advance(every)
            self._change(names, values, hold)

    def _change(self, names: tuple[str, ...], values: tuple[int, ...], hold: float) -> None:
        """Set the switches to each of ``values`` in turn, ``hold`` seconds apart."""
        for index, value in enumerate(values):
            if index and hold:
                self.advance(hold)
            for name in names:
                self.machine.set_switch(name, value)
            self.advance()

    def random(self, *picks: Any, seed: int | None = None) -> None:
        """Fix what ``machine.random`` picks next: each of ``picks`` in order, one per ``chance``
        (``True``/``False``), ``choice`` (one of what's offered), ``randint`` (an int in range) or
        ``random`` (a float) call. ``seed``: start it over from a seed, for picks after those."""
        if seed is not None:
            self.machine.random.seed(seed)
        self.machine.random.force(*picks)

    def settle(self, most: float = 5.0) -> None:
        """Let every ball device count the balls it holds (a switch must be still for
        ``entrance_count_delay`` first), for at most ``most`` seconds."""
        waited = 0.0
        while waited < most and any(
            d.counter.count_now() != d.counted for d in self.machine.ball_devices.values()
        ):
            self.advance(0.1)
            waited += 0.1

    def post(self, event: str, **kwargs: Any) -> None:
        """Post an event, with these arguments, and let it be handled."""
        self.machine.events.post(event, **kwargs)
        self.advance()

    def cue(self, mode: str, most: float = 60.0) -> None:
        """Run the mode's cue, as ``vuk me``'s mode list does, until it's done (for at most
        ``most`` seconds of the game's time)."""
        cue = Cue(self.machine)
        cue.run(mode)
        waited = 0.0
        while cue.is_running and waited < most:
            self.advance(0.1)
            waited += 0.1
        if cue.is_running:
            raise AssertionError(f"Cueing {mode} took more than {most} seconds")

    def wait_for(self, is_there: Callable[[], Any], most: float = 60.0) -> None:
        """Let time go by until ``is_there()`` is true, for at most ``most`` seconds of the game's
        time: ``game.wait_for(lambda: not game.mode("frenzy").is_running())``."""
        until = self.clock.now() + most
        while not is_there():
            if self.clock.now() >= until:
                raise AssertionError(f"It didn't happen in {most} seconds")
            self.advance(STEP_SECONDS)

    def at_power_on(self, *balls: str, empty: Iterable[str] = ()) -> None:
        """Where the balls were when the machine was turned on: each of ``balls`` (a ball
        device's switches, or a drop target's that's down) active, each of ``empty`` inactive
        (``"s_trough3"``, for the ball that's in a hole instead), all still since power-on. Do
        it first: the machine sends a ball it finds away from home on its way a moment after it
        starts."""
        for name in balls:
            self.machine.set_switch(name, 1)
        for name in empty:
            self.machine.set_switch(name, 0)
        for switch in self.machine.switches.switches.values():
            switch.last_change = self.clock.now() - POWERED_ON_SECONDS
        self.machine.baseline_devices()
        self.advance()


class _Playing(_Switching):
    """A player's moves: starting, plunging, draining, and playing a game out."""

    def start_game(self, players: int = 1) -> None:
        """Press start (a switch tagged ``start``) once per player and let the first ball start."""
        start = self.machine.switches.tagged("start")
        if not start:
            raise ConfigError("No switch is tagged start")
        for _ in range(players):
            self.switch(start[0].name)
        self.advance(1)

    def plunge(self) -> None:
        """Shoot the ball waiting in a plunger lane (``is_mechanical_eject``) onto the playfield."""
        self.settle()                  # the lane counts it first
        waiting = self._waiting_to_plunge()
        if not waiting:
            raise AssertionError("There's no ball in a plunger lane to shoot")
        self.switch(waiting[0], state="inactive")

    def _waiting_to_plunge(self) -> list[str]:
        return [
            switch
            for device in self.machine.ball_devices.values()
            if device.config.is_mechanical_eject
            for switch in device.config.ball_switches
            if self.machine.switches[switch].state
        ]

    def drain(self, balls: int = 1, *, is_saved: bool = True) -> None:
        """Put balls back into the trough, as if they drained. A ball still waiting in a
        plunger lane (``is_mechanical_eject``) is shot first: it can't drain from there.
        ``is_saved=False``: the ball saves have run out, so it's lost for good."""
        trough = self.machine.trough()
        if trough is None:
            raise ConfigError("There's no trough to drain into")
        self.settle()
        if not is_saved:
            for save in self.machine.ball_saves.values():
                save.disable()
        self._on_their_way(balls)
        self._into_trough(trough, balls)
        # a second after the trough counts them
        self.advance(trough.config.entrance_count_delay + 1)

    def _on_their_way(self, balls: int) -> None:
        """Balls in a plunger lane are shot, and balls on their way get there first, as a real
        one does (or it would count as an eject that came back)."""
        for name in self._waiting_to_plunge()[:balls]:
            self.machine.set_switch(name, 0)
            self.advance()
        for _ in list(self.machine.playfield.incoming)[:balls]:
            self.machine.playfield.ball_arrived()
            self.advance()

    def _into_trough(self, trough: Any, balls: int) -> None:
        empty = [s for s in trough.config.ball_switches if not self.machine.switches[s].state]
        for name in empty[:balls]:
            self.machine.set_switch(name, 1)
            self.advance()

    def play_out(self, most: float = 1800.0) -> None:
        """The rest of the game, as a player who's done would play it: each ball is plunged and
        lost for good, and each high score is signed (start, a letter at a time), until the game
        is over. For at most ``most`` seconds of the game's time."""
        until = self.clock.now() + most
        while self.machine.game is not None:
            if self.clock.now() >= until:
                raise AssertionError(f"The game wasn't over after {most} seconds")
            self._play_a_move()
            self.advance(PLAYING_OUT_SECONDS)

    def _play_a_move(self) -> None:
        start = self.machine.switches.tagged("start")
        high_score = self.machine.modes.modes.get("high_score")
        if high_score is not None and high_score.is_running() and start:
            self.switch(start[0].name)
        elif self._waiting_to_plunge():
            self.plunge()
            self.advance(1)
            self.drain(is_saved=False)
        elif self.machine.playfield.balls > 0:
            self.drain(is_saved=False)


class _Looking(_Playing):
    """What a spec looks at: the game, its devices, its displays and its sounds."""

    @property
    def game(self) -> Any:
        """The running game, or ``None``."""
        return self.machine.game

    @property
    def player(self) -> Player:
        """The current player (``.score``, ``.ball``, the game's variables): fails with no game."""
        if self.machine.game is None or self.machine.game.player is None:
            raise AssertionError("No game is running")
        return self.machine.game.player

    def mode(self, name: str) -> Mode:
        """A mode, by name: ``expect(game.mode("base")).to_be_running()``."""
        return self.machine.modes[name]

    def lights(self, name: str) -> Light:
        """A light, for ``expect(game.lights("l_lane_a")).to_be_on()``."""
        if name not in self.machine.lights:
            raise ConfigError(f"There's no light named {name!r}")
        return self.machine.lights[name]

    def coils(self, name: str) -> Coil:
        """A coil, for ``expect(game.coils("c_knocker")).to_have_pulsed()``."""
        if name not in self.machine.coils:
            raise ConfigError(f"There's no coil named {name!r}")
        return self.machine.coils[name]

    def segment_displays(self, name: str) -> SegmentDisplay:
        """A segment display, for ``expect(game.segment_displays("display1")).to_show("1000")``."""
        if name not in self.machine.segment_displays:
            raise ConfigError(f"There's no segment display named {name!r}")
        return self.machine.segment_displays[name]

    def serial_port(self, name: str) -> GameSerialPort:
        """One of the game's own boards: never opened in specs, it keeps what was written
        (``written``)."""
        return self.machine.serial_port(name)

    def switches(self, name: str) -> Switch:
        """A switch, for ``expect(game.switches("s_hole")).to_be_active()``."""
        return self.machine.switches[name]


class GameRig(_Looking):
    """Runs a game folder in the test environment, for specs."""

    def __init__(  # smells fine: the specs' own options, by keyword
        self,
        game_dir: Path | str,
        will_simulate_balls: bool = True,
        will_fill_troughs: bool = True,
        has_dashboard: bool = False,
        data_dir: Path | str | None = None,
    ):
        """``will_simulate_balls``: ejected balls leave the trough by themselves (as in
        development). ``will_fill_troughs``: every trough switch starts active (all balls home).
        ``has_dashboard``: attach an in-process vuk me dashboard, as ``rig.dashboard``.
        ``data_dir``: where the machine keeps its data (high scores…). A temporary folder by
        default, removed when the rig stops, so specs never write into the machine folder; pass
        another rig's ``machine.data_dir`` to read what it saved."""
        self.loop = asyncio.new_event_loop()
        self.clock = VirtualClock(self.loop)
        try:
            self._power_on(Path(game_dir), will_simulate_balls, has_dashboard, data_dir)
            if will_fill_troughs:
                self.machine.fill_troughs()   # balls start in the trough, as in the engine
            self.advance()
        except BaseException:
            self.loop.close()
            raise

    def screen(self, display: str | None = None) -> list[str]:
        """The text on a display right now (the first display by default)."""
        return [text.text for text in self.display.texts(display or self._first_display())]

    def images(self, display: str | None = None) -> list[str]:
        """The images on a display right now, by name (the first display by default)."""
        return [
            picture.image for picture in self.display.pictures(display or self._first_display())
        ]

    def shapes(self, display: str | None = None) -> list[str]:
        """The shapes on a display right now, by kind (``line``, ``polygon``, ``circle``,
        ``arc``), in the order they're drawn (the first display by default)."""
        drawn = self.display.shapes_on(display or self._first_display())
        return [shape.shape for shape in drawn]

    def shaders(self, display: str | None = None) -> list[str]:
        """The shaders on a display right now, by name (the first display by default)."""
        drawn = self.display.shaders_on(display or self._first_display())
        return [shader.shader for shader in drawn]

    def scene(self, display: str | None = None) -> str | None:
        """The name of the scene on a display right now."""
        return self.display.showing.get(display or self._first_display())

    def overlays(self, display: str | None = None) -> list[str]:
        """The names of the overlays on a display right now, lowest first."""
        return list(self.display.overlays.get(display or self._first_display(), []))

    def _first_display(self) -> str:
        if self.machine.media is None:
            raise ConfigError("This game has no displays")
        return self.machine.media.default_display

    def times_posted(self, event: str) -> int:
        """How many times an event was posted."""
        return sum(1 for name, _ in self.posted if name == event)

    def last_posted(self, event: str) -> dict[str, Any]:
        """The arguments ``event`` was last posted with (MPF: ``_last_event_kwargs``)."""
        for name, kwargs in reversed(self.posted):
            if name == event:
                return kwargs
        raise AssertionError(f"{event!r} hasn't been posted")

    def sounds(self) -> list[str]:
        """The sounds played so far, in order (a pool's pick, not the pool's name)."""
        return [m["sound"] for m in self.display.played] if self.machine.media is not None else []

    def finish_sound(self, sound: str) -> None:
        """A sound (or a pool's) with ``events_when_stopped`` gets to its end: specs don't know how
        long a file is."""
        playing = [i for i, m in self._heard.items() if sound in (m["sound"], m["name"])]
        if not playing:
            raise AssertionError(
                f"{sound!r} isn't playing, or has no events_when_played or events_when_stopped"
            )
        for sound_id in playing:
            self._tell_sound(sound_id, "stopped")
        self.advance()

    def is_playing(self, sound: str) -> bool:
        """A sound, or one of a pool's, was played and nothing has stopped it. Specs don't know how
        long a file is, so one that doesn't loop counts until its mode stops it."""
        if self.machine.media is None:
            return False
        return any(sound in (m["sound"], m["name"]) for m in self.machine.media.playing())

    def is_flashing(self, light: str, within: float = 2.0) -> bool:
        """Whether a light changes over the next ``within`` seconds (time moves on that long)."""
        watched = self.lights(light)
        seen = {watched.current_color()}

        for _ in range(round(within / 0.05)):
            self.advance(0.05)
            seen.add(watched.current_color())
        return len(seen) > 1

    def times_played(self, sound: str) -> int:
        """How many times a sound, or any of a pool's, was played."""
        if self.machine.media is None:
            return 0
        return sum(1 for m in self.display.played if sound in (m["sound"], m["name"]))


class _Values:
    """Expectations of any value (named after MPF's assertions: assertEqual, assertTrue,
    assertIn…)."""

    def __init__(self, value: Any):
        self.value = value

    def _as[T](self, kind: type[T], what: str) -> T:
        """The value, if it's of this kind: a mode, a light…"""
        if isinstance(self.value, kind):
            return self.value
        raise TypeError(f"expected {what}, got {self.value!r}")

    def to_equal(self, expected: Any) -> None:
        """The value equals this (``==``)."""
        assert self.value == expected, f"expected {expected!r}, got {self.value!r}"

    def to_be(self, expected: Any) -> None:
        """The very same object (``is``), not just an equal one."""
        assert self.value is expected, f"expected {expected!r} itself, got {self.value!r}"

    def not_to_be(self, unexpected: Any) -> None:
        """Not that very object: an equal one will do."""
        assert self.value is not unexpected, f"expected anything but {unexpected!r} itself"

    def not_to_equal(self, unexpected: Any) -> None:
        """The value doesn't equal this (``!=``)."""
        assert self.value != unexpected, f"expected anything but {unexpected!r}"

    def to_be_true(self) -> None:
        """The value is true (``bool``)."""
        assert self.value, f"expected something true, got {self.value!r}"

    def to_be_false(self) -> None:
        """The value is false (``bool``)."""
        assert not self.value, f"expected something false, got {self.value!r}"

    def to_be_none(self) -> None:
        """The value is ``None``."""
        assert self.value is None, f"expected None, got {self.value!r}"

    def not_to_be_none(self) -> None:
        """The value isn't ``None``."""
        assert self.value is not None, "expected a value, got None"

    def to_contain(self, item: Any) -> None:
        """The value contains this (``in``): a list, a string, a dict."""
        assert item in self.value, f"expected {self.value!r} to contain {item!r}"

    def not_to_contain(self, item: Any) -> None:
        """The value doesn't contain this (``not in``)."""
        assert item not in self.value, f"expected {self.value!r} not to contain {item!r}"

    def to_start_with(self, prefix: str) -> None:
        """The value, as text, starts with this."""
        assert str(self.value).startswith(prefix), (
            f"expected {self.value!r} to start with {prefix!r}"
        )

    def to_match(self, pattern: str) -> None:
        """The value, as text, matches a regular expression (``re.search``)."""
        assert re.search(pattern, str(self.value)), f"expected {self.value!r} to match {pattern!r}"

    def to_end_with(self, suffix: str) -> None:
        """The value, as text, ends with this."""
        assert str(self.value).endswith(suffix), f"expected {self.value!r} to end with {suffix!r}"

    def to_be_close_to(self, expected: float, within: float = 1e-6) -> None:
        """A number within ``within`` of this: for floats."""
        assert abs(self.value - expected) <= within, (
            f"expected {expected!r} (within {within}), got {self.value!r}"
        )

    def to_be_greater_than(self, other: Any) -> None:
        """The value is more than this."""
        assert self.value > other, f"expected more than {other!r}, got {self.value!r}"

    def to_be_less_than(self, other: Any) -> None:
        """The value is less than this."""
        assert self.value < other, f"expected less than {other!r}, got {self.value!r}"


class _Devices(_Values):
    """Expectations of the machine's modes, switches, lights, coils, segment displays and
    serial ports."""

    def to_be_running(self) -> None:
        """A mode is running."""
        mode = self._as(Mode, "a mode")
        assert mode.is_active, f"expected mode {mode.name} to be running, but it's stopped"

    def to_be_stopped(self) -> None:
        """A mode isn't running."""
        mode = self._as(Mode, "a mode")
        assert not mode.is_active, f"expected mode {mode.name} to be stopped, but it's running"

    def to_be_active(self) -> None:
        """A switch is active."""
        switch = self._as(Switch, "a switch")
        assert switch.state == 1, f"expected switch {switch.name} to be active"

    def to_be_inactive(self) -> None:
        """A switch is inactive."""
        switch = self._as(Switch, "a switch")
        assert switch.state == 0, f"expected switch {switch.name} to be inactive"

    def to_be_on(self) -> None:
        """A light shows any color but black (MPF: assertLightOn), once its fade is done."""
        light = self._as(Light, "a light")
        assert any(light.current_color()), f"expected light {light.name} to be on, but it's off"

    def to_be_off(self) -> None:
        """A light shows black, once its fade is done."""
        light = self._as(Light, "a light")
        assert not any(light.current_color()), (
            f"expected light {light.name} to be off, but it shows {light.current_color()}"
        )

    def to_have_color(self, color: Any) -> None:
        """A light shows this color: a name, hex or (r, g, b) (MPF: assertLightColor)."""
        light = self._as(Light, "a light")
        expected, shown = parse_color(color), light.current_color()
        assert shown == expected, (
            f"expected light {light.name} to show {expected}, but it shows {shown}"
        )

    def to_have_pulsed(self, times: int | None = None) -> None:
        """A coil was pulsed (``times``: exactly that many)."""
        coil = self._as(Coil, "a coil")
        match times:
            case None:
                assert coil.pulses > 0, f"expected coil {coil.name} to have been pulsed"
            case int():
                assert coil.pulses == times, (
                    f"expected coil {coil.name} pulsed {times} time(s), got {coil.pulses}"
                )

    def not_to_have_pulsed(self) -> None:
        """A coil was never pulsed."""
        coil = self._as(Coil, "a coil")
        assert coil.pulses == 0, (
            f"expected coil {coil.name} not to have been pulsed, but it was "
            f"({coil.pulses} time(s))"
        )

    def to_show(self, text: str, is_flashing: bool | None = None) -> None:
        """A segment display shows ``text`` (``""``: blank), as it was given, and is flashing or
        not (``is_flashing``: either, if left out)."""
        display = self._as(SegmentDisplay, "a segment display")
        assert display.text == text, (
            f"expected {display.name} to show {text!r}, but it shows {display.text!r}"
        )
        if is_flashing is not None:
            assert display.is_flashing == is_flashing, (
                f"expected {display.name} {'' if is_flashing else 'not '}to be flashing"
            )

    def to_have_written(self, data: bytes, times: int | None = None) -> None:
        """A serial port was sent ``data`` in one write (``times``: exactly that many)."""
        port = self._as(GameSerialPort, "a serial port")
        count = port.written.count(data)
        match times:
            case None:
                assert count > 0, f"expected {data!r} written to {port.name}, got {port.written!r}"
            case int():
                assert count == times, (
                    f"expected {data!r} written to {port.name} {times} time(s), got {count}"
                )

    def not_to_have_written(self, data: bytes) -> None:
        """A serial port was never sent ``data`` in one write."""
        port = self._as(GameSerialPort, "a serial port")
        count = port.written.count(data)
        assert count == 0, (
            f"expected {data!r} not written to {port.name}, but it was ({count} time(s))"
        )


class Expectation(_Devices):
    """``expect(value)``'s: of a value, a device, or the game rig (``expect(game)``)."""

    def _rig(self) -> GameRig:
        return self._as(GameRig, "the game rig")

    def to_be_flashing(self, light: str, within: float = 2.0) -> None:
        """``expect(game).to_be_flashing("l_lane")``: the light changes over the next ``within``
        seconds."""
        flashing = self._rig().is_flashing(light, within)
        assert flashing, f"expected light {light} to be flashing, but it stayed the same"

    def not_to_be_flashing(self, light: str, within: float = 2.0) -> None:
        """``expect(game).not_to_be_flashing("l_lane")``: the light stays the same over the next
        ``within`` seconds."""
        flashing = self._rig().is_flashing(light, within)
        assert not flashing, f"expected light {light} not to be flashing, but it changed"

    def to_have_posted(self, event: str, times: int | None = None) -> None:
        """``expect(game).to_have_posted("ball_started")``: posted at least once (``times``: exactly
        that many)."""
        rig = self._rig()
        count = rig.times_posted(event)
        match times:
            case None:
                assert count > 0, f"expected {event!r} to have been posted"
            case int():
                assert count == times, f"expected {event!r} posted {times} time(s), got {count}"

    def not_to_have_posted(self, event: str) -> None:
        """The event was never posted."""
        count = self._rig().times_posted(event)
        assert count == 0, (
            f"expected {event!r} not to have been posted, but it was ({count} time(s))"
        )

    def to_have_played(self, sound: str, times: int | None = None) -> None:
        """A sound, or a pool (any of its sounds), was played."""
        count = self._rig().times_played(sound)
        if times is None:
            assert count > 0, f"expected {sound!r} to have been played, but it wasn't"
        else:
            assert count == times, f"expected {sound!r} played {times} time(s), got {count}"

    def not_to_have_played(self, sound: str) -> None:
        """The sound, or any of a pool's, was never played."""
        count = self._rig().times_played(sound)
        assert count == 0, (
            f"expected {sound!r} not to have been played, but it was ({count} time(s))"
        )

    def to_be_playing(self, sound: str) -> None:
        """``expect(game).to_be_playing("theme")``: played, and nothing has stopped it."""
        assert self._rig().is_playing(sound), f"expected {sound!r} to be playing, but it isn't"

    def not_to_be_playing(self, sound: str) -> None:
        """The sound isn't playing: never played, or stopped."""
        assert not self._rig().is_playing(sound), f"expected {sound!r} not to be playing, but it is"


def expect(value: Any) -> Expectation:
    """``expect(game.player.score).to_equal(1000)``,
    ``expect(game.mode("base")).to_be_running()``…"""
    return Expectation(value)
