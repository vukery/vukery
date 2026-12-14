"""Testing a vukery game: RSpec-style specs on virtual time.

In a game's ``tests/``::

    import pytest
    from vukery.testing import GameRig, expect

    @pytest.fixture
    def game():
        rig = GameRig(Path(__file__).parents[1])   # the game folder
        yield rig
        rig.stop()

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
import shutil
import tempfile
from pathlib import Path
from typing import Any

from vukery.core.clock import VirtualClock, settle
from vukery.core.errors import ConfigError
from vukery.core.machine import Machine
from vukery.core.modes import Mode
from vukery.core.player import Player
from vukery.core.serial_ports import GameSerialPort
from vukery.core.switches import Switch
from vukery.dashboard.state import DashboardState
from vukery.devices.light import Light, parse_color
from vukery.mc.state import MediaState

__all__ = ["GameRig", "expect"]


class GameRig:
    """Runs a game folder in the test environment, for specs."""

    def __init__(self, game_dir: Path | str, simulate_balls: bool = True, fill_troughs: bool = True,
                 dashboard: bool = False, data_dir: Path | str | None = None):
        """``simulate_balls``: ejected balls leave the trough by themselves (as in development).
        ``fill_troughs``: every trough switch starts active (all balls home). ``dashboard``:
        attach an in-process vuk me dashboard, as ``rig.dashboard``. ``data_dir``: where the
        machine keeps its data (high scores…). A temporary folder by default, removed when the
        rig stops, so specs never write into the machine folder; pass another rig's
        ``machine.data_dir`` to read what it saved."""
        self.loop = asyncio.new_event_loop()
        self.clock = VirtualClock(self.loop)
        try:
            self.machine = Machine.from_folder(
                Path(game_dir),
                env="test",
                clock=self.clock,
                dashboard=dashboard,
            )
            self._own_data = data_dir is None
            self.machine.data_dir = (
                Path(data_dir) if data_dir is not None else Path(tempfile.mkdtemp(prefix="vukery-"))
            )
            self.machine.platform.simulate_balls = simulate_balls
            self.posted: list[tuple[str, dict[str, Any]]] = []
            self.machine.events.monitors.append(
                lambda event, kwargs: self.posted.append((event, kwargs)),
            )
            # an in-process media controller on virtual time: what the screens would show, entrances
            # included
            self.display = MediaState(now=self.clock.now)
            # listening from power-on, so it hears the first sounds too
            # the sounds that report back and are still going: id -> what was played
            self._heard: dict[int, dict[str, Any]] = {}
            if self.machine.media is not None:
                self.machine.media.attach(self._receive)
            self.loop.run_until_complete(self.machine.start())
            self.dashboard = DashboardState(now=self.clock.now)  # what vuk me would show
            if self.machine.media is not None:
                # the scenes the modes defined as it started
                self.display.apply(self.machine.media.welcome())
                if dashboard:
                    self.machine.media.attach(self.dashboard.apply, dashboard=True)
            if fill_troughs:
                self.machine.fill_troughs()   # balls start in the trough, as in the engine
            self.advance()
        except BaseException:
            self.loop.close()
            raise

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

    # --- actions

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
        match state:
            case None:
                values: tuple[int, ...] = (1, 0)
            case "active":
                values = (1,)
            case "inactive":
                values = (0,)
            case _:
                raise ValueError(f"state must be 'active' or 'inactive', got {state!r}")
        for repeat in range(times):
            if repeat and every:
                self.advance(every)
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

    def advance(self, seconds: float = 0.0) -> None:
        """Move time forward, letting everything that comes due happen."""
        self.clock.advance(seconds)

    def start_game(self, players: int = 1) -> None:
        """Press start (a switch tagged ``start``) once per player and let the first ball start."""
        start = self.machine.switches.tagged("start")
        if not start:
            raise ConfigError("No switch is tagged start")
        for _ in range(players):
            self.switch(start[0].name)
        self.advance(1)

    def drain(self, balls: int = 1) -> None:
        """Put balls back into the trough, as if they drained. A ball still waiting in a
        plunger lane (``mechanical_eject``) is shot first: it can't drain from there."""
        trough = self.machine.trough()
        if trough is None:
            raise ConfigError("There's no trough to drain into")
        self.settle()
        waiting = [
            s
            for d in self.machine.ball_devices.values()
            if d.config.mechanical_eject
            for s in d.config.ball_switches
            if self.machine.switches[s].state
        ]
        for name in waiting[:balls]:
            self.machine.set_switch(name, 0)
            self.advance()
        # balls on their way get there first, as a
        for _ in list(self.machine.playfield.incoming)[:balls]:
            # real one does (or it would count as an
            self.machine.playfield.ball_arrived()
            self.advance()                                        # eject that came back)
        empty = [s for s in trough.config.ball_switches if not self.machine.switches[s].state]
        for name in empty[:balls]:
            self.machine.set_switch(name, 1)
            self.advance()
        # a second after the trough counts them
        self.advance(trough.config.entrance_count_delay + 1)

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
        self.machine.events.post(event, **kwargs)
        self.advance()

    def stop(self) -> None:
        if self.loop.is_closed():
            return
        self.machine.stop("test finished")
        pending = [task for task in asyncio.all_tasks(self.loop) if not task.done()]
        for task in pending:
            task.cancel()
        if pending:
            self.loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        settle(self.loop)
        self.loop.close()
        if self._own_data:
            shutil.rmtree(self.machine.data_dir, ignore_errors=True)

    # --- what to look at

    @property
    def game(self) -> Any:
        return self.machine.game

    @property
    def player(self) -> Player:
        if self.machine.game is None or self.machine.game.player is None:
            raise AssertionError("No game is running")
        return self.machine.game.player

    def mode(self, name: str) -> Mode:
        return self.machine.modes[name]

    def lights(self, name: str) -> Light:
        """A light, for ``expect(game.lights("l_lane_a")).to_be_on()``."""
        if name not in self.machine.lights:
            raise ConfigError(f"There's no light named {name!r}")
        return self.machine.lights[name]

    def serial_port(self, name: str) -> GameSerialPort:
        """One of the game's own boards: never opened in specs, it keeps what was written
        (``written``)."""
        return self.machine.serial_port(name)

    def switches(self, name: str) -> Switch:
        return self.machine.switches[name]

    def screen(self, display: str | None = None) -> list[str]:
        """The text on a display right now (the first display by default)."""
        return [text.text for text in self.display.texts(display or self._first_display())]

    def images(self, display: str | None = None) -> list[str]:
        """The images on a display right now, by name (the first display by default)."""
        return [
            picture.image for picture in self.display.pictures(display or self._first_display())
        ]

    def scene(self, display: str | None = None) -> str | None:
        """The name of the scene on a display right now."""
        return self.display.showing.get(display or self._first_display())

    def _first_display(self) -> str:
        if self.machine.media is None:
            raise ConfigError("This game has no displays")
        return self.machine.media.default_display

    def times_posted(self, event: str) -> int:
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

    def times_played(self, sound: str) -> int:
        """How many times a sound, or any of a pool's, was played."""
        if self.machine.media is None:
            return 0
        return sum(1 for m in self.display.played if sound in (m["sound"], m["name"]))


class Expectation:
    def __init__(self, value: Any):
        self.value = value

    # --- values (named after MPF's assertions: assertEqual, assertTrue, assertIn…)

    def to_equal(self, expected: Any) -> None:
        assert self.value == expected, f"expected {expected!r}, got {self.value!r}"

    def to_be(self, expected: Any) -> None:
        """The very same object (``is``), not just an equal one."""
        assert self.value is expected, f"expected {expected!r} itself, got {self.value!r}"

    def not_to_equal(self, unexpected: Any) -> None:
        assert self.value != unexpected, f"expected anything but {unexpected!r}"

    def to_be_true(self) -> None:
        assert self.value, f"expected something true, got {self.value!r}"

    def to_be_false(self) -> None:
        assert not self.value, f"expected something false, got {self.value!r}"

    def to_be_none(self) -> None:
        assert self.value is None, f"expected None, got {self.value!r}"

    def not_to_be_none(self) -> None:
        assert self.value is not None, "expected a value, got None"

    def to_contain(self, item: Any) -> None:
        assert item in self.value, f"expected {self.value!r} to contain {item!r}"

    def not_to_contain(self, item: Any) -> None:
        assert item not in self.value, f"expected {self.value!r} not to contain {item!r}"

    def to_start_with(self, prefix: str) -> None:
        assert str(self.value).startswith(prefix), (
            f"expected {self.value!r} to start with {prefix!r}"
        )

    def to_end_with(self, suffix: str) -> None:
        assert str(self.value).endswith(suffix), f"expected {self.value!r} to end with {suffix!r}"

    def to_be_close_to(self, expected: float, within: float = 1e-6) -> None:
        assert abs(self.value - expected) <= within, (
            f"expected {expected!r} (within {within}), got {self.value!r}"
        )

    def to_be_greater_than(self, other: Any) -> None:
        assert self.value > other, f"expected more than {other!r}, got {self.value!r}"

    def to_be_less_than(self, other: Any) -> None:
        assert self.value < other, f"expected less than {other!r}, got {self.value!r}"

    # --- the machine

    def to_be_running(self) -> None:
        mode = self._mode()
        assert mode.active, f"expected mode {mode.name} to be running, but it's stopped"

    def to_be_stopped(self) -> None:
        mode = self._mode()
        assert not mode.active, f"expected mode {mode.name} to be stopped, but it's running"

    def to_be_active(self) -> None:
        switch = self._switch()
        assert switch.state == 1, f"expected switch {switch.name} to be active"

    def to_be_inactive(self) -> None:
        switch = self._switch()
        assert switch.state == 0, f"expected switch {switch.name} to be inactive"

    def to_be_on(self) -> None:
        """A light shows any color but black (MPF: assertLightOn), once its fade is done."""
        light = self._light()
        assert any(light.current_color()), f"expected light {light.name} to be on, but it's off"

    def to_be_off(self) -> None:
        light = self._light()
        assert not any(light.current_color()), (
            f"expected light {light.name} to be off, but it shows {light.current_color()}"
        )

    def to_have_color(self, color: Any) -> None:
        """A light shows this color: a name, hex or (r, g, b) (MPF: assertLightColor)."""
        light = self._light()
        expected, shown = parse_color(color), light.current_color()
        assert shown == expected, (
            f"expected light {light.name} to show {expected}, but it shows {shown}"
        )

    def to_have_posted(self, event: str, times: int | None = None) -> None:
        rig = self._rig()
        count = rig.times_posted(event)
        match times:
            case None:
                assert count > 0, f"expected {event!r} to have been posted"
            case int():
                assert count == times, f"expected {event!r} posted {times} time(s), got {count}"

    def not_to_have_posted(self, event: str) -> None:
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
        count = self._rig().times_played(sound)
        assert count == 0, (
            f"expected {sound!r} not to have been played, but it was ({count} time(s))"
        )

    def to_have_written(self, data: bytes, times: int | None = None) -> None:
        """A serial port was sent ``data`` in one write (``times``: exactly that many)."""
        port = self._serial_port()
        count = port.written.count(data)
        match times:
            case None:
                assert count > 0, f"expected {data!r} written to {port.name}, got {port.written!r}"
            case int():
                assert count == times, (
                    f"expected {data!r} written to {port.name} {times} time(s), got {count}"
                )

    def not_to_have_written(self, data: bytes) -> None:
        port = self._serial_port()
        count = port.written.count(data)
        assert count == 0, (
            f"expected {data!r} not written to {port.name}, but it was ({count} time(s))"
        )

    def _mode(self) -> Mode:
        match self.value:
            case Mode() as mode:
                return mode
            case _:
                raise TypeError(f"expected a mode, got {self.value!r}")

    def _light(self) -> Light:
        match self.value:
            case Light() as light:
                return light
            case _:
                raise TypeError(f"expected a light, got {self.value!r}")

    def _switch(self) -> Switch:
        match self.value:
            case Switch() as switch:
                return switch
            case _:
                raise TypeError(f"expected a switch, got {self.value!r}")

    def _serial_port(self) -> GameSerialPort:
        match self.value:
            case GameSerialPort() as port:
                return port
            case _:
                raise TypeError(f"expected a serial port, got {self.value!r}")

    def _rig(self) -> GameRig:
        match self.value:
            case GameRig() as rig:
                return rig
            case _:
                raise TypeError(f"expected the game rig, got {self.value!r}")


def expect(value: Any) -> Expectation:
    """``expect(game.player.score).to_equal(1000)``,
    ``expect(game.mode("base")).to_be_running()``…"""
    return Expectation(value)
