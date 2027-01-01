"""Modes: the one base class for anything that hooks into the machine.

A mode declares when it runs and what it reacts to::

    class HoleScore(Mode):
        priority = 200
        start_on = "ball_started"

        @on.switch("s_hole")
        def hole(self):
            self.score(5000)
            return BLOCK          # lower-priority modes don't score this hit

The lifecycle and its events match MPF's:

- start: ``mode_<name>_will_start`` → ``mode_will_start()`` → ``mode_<name>_starting``
  (a queue event) → active → ``mode_<name>_started`` → ``mode_start()``
- stop: ``mode_<name>_will_stop`` (switch handlers and delays end here) →
  ``mode_<name>_stopping`` (queue) → ``mode_<name>_stopped`` → ``mode_stop()``
  → event handlers removed

A mode's handlers run at the mode's priority plus their own, as in MPF.
"""

import functools
import inspect
import random
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar, cast

from vukery.core.clock import Timer
from vukery.core.counting import Count, Span
from vukery.core.errors import ConfigError, RenamedState, VukeryError
from vukery.core.events import BLOCK, Block, Handler, parameters, told
from vukery.core.groups import Part, lights_named
from vukery.core.log import Logs
from vukery.core.scoring import Entry, entries, facility, resolve
from vukery.core.shows import Show
from vukery.core.soundboard import Sound, soundboard
from vukery.core.switches import Taken
from vukery.media.scenes import Move, SceneFunction, scene_name
from vukery.shows import flash as flashing

if TYPE_CHECKING:
    from vukery.core.cue import Cue
    from vukery.core.machine import Machine
    from vukery.core.player import Player
    from vukery.core.serial_ports import GameSerialPort
    from vukery.devices.light import Light
    from vukery.devices.segment_display import SegmentDisplay


__all__ = ["BLOCK", "Block", "Mode", "on"]


@dataclass(frozen=True)
class _Hook:
    kind: str  # "event" or "switch"
    names: tuple[str, ...]
    priority: int
    state: int = 1
    hold: float = 0.0


SWITCH_STATES = {"active": 1, "inactive": 0}


class _On:
    """Decorators that attach a mode method to an event or a switch."""

    @staticmethod
    def event(
        *names: str,
        priority: int = 0,
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Run the method when any of ``names`` is posted. It gets the event's arguments that it
        names, and which event it was if it takes ``event``."""
        if not names:
            raise ValueError("on.event needs an event's name")

        def decorate(method: Callable[..., Any]) -> Callable[..., Any]:
            hooks = getattr(method, "_vukery_hooks", [])
            method._vukery_hooks = [*hooks, _Hook("event", names, priority)]  # type: ignore[attr-defined]
            return method

        return decorate

    @staticmethod
    def switch(
        *names: str,
        state: str = "active",
        hold: float = 0.0,
        priority: int = 0,
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Run the method when any of these switches, or of a switch group's, changes to ``state``.

        It's told which one if it takes ``switch`` (its name) or ``index`` (its place among them,
        from 0).

        ``hold``: only after it has stayed that way this many seconds.
        Return ``BLOCK`` to stop lower-priority modes handling the same hit.
        """
        if not names:
            raise ValueError("on.switch needs a switch's name")

        if state not in SWITCH_STATES:
            raise ValueError(f"state must be 'active' or 'inactive', got {state!r}")
        value = SWITCH_STATES[state]

        def decorate(method: Callable[..., Any]) -> Callable[..., Any]:
            hooks = getattr(method, "_vukery_hooks", [])
            method._vukery_hooks = [*hooks, _Hook("switch", names, priority, value, hold)]  # type: ignore[attr-defined]
            return method

        return decorate


on = _On()


def _snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


FLASHING = "flashing"   # the key of a light flashed with light(flash=…), before its name

# class settings named again in 0.1, without the words their class already says: a mode still
# setting the old name is refused, as it would do nothing (docs/getting-started/coming-from-mpf.md)
RENAMED = {
    "game_mode": "is_game",
    "end_bonus_event": "end_event",
    "match_seconds": "seconds",
    "non_match_number_step": "non_match_step",
    "max_credits": "maximum",
    "tilt_warning_switch_tag": "warning_switch_tag",
    "tilt_switch_tag": "switch_tag",
    "slam_tilt_switch_tag": "slam_switch_tag",
    "tilt_warnings_player_var": "warnings_player_var",
    # a yes or no reads like a question
    "stop_on_ball_end": "will_stop_on_ball_end",
    "use_wait_queue": "will_use_wait_queue",
    "optional": "is_optional",
    "keep_multiplier": "will_keep_multiplier",
    "skip_if_zero": "is_skipped_if_zero",
    # replay
    "replay_score": "starting_score",
    "replay_at": "current_score",
    "adjust_replay": "readjust",
}

# Mode's names a game's mode may define: the hooks it's meant to; any other of Mode's is refused
HOOKS = frozenset(
    {"mode_will_start", "mode_start", "mode_stop", "cue", "adjust_score", "scene_functions"},
)

STOP_AFTER = "stop after"   # the delay a stop(after=...) waits on: no name of a game's



def _one_of(sound: str | Sequence[str], rng: Any) -> str:
    """The sound to play: the one named, or one of a list, ``"name|3"`` three times as likely."""
    if isinstance(sound, str):
        return sound

    weighted = [name for entry in sound for name in _weighed(entry)]
    if not weighted:
        raise ConfigError("play_sound: an empty list of sounds")
    return rng.choice(weighted)


def _weighed(entry: str) -> list[str]:
    """``"name|3"``: the name three times."""
    name, _, weight = entry.partition("|")
    if weight and not weight.isdigit():
        raise ConfigError(f"play_sound: {entry!r}: a weight is a whole number (\"name|3\")")
    return [name.strip()] * int(weight or 1)


def _check_own_names(cls: type) -> None:
    """A game's mode that defines one of Mode's own methods (``start``, ``light``…) breaks the
    mode: refused, by name. vukery's own modes are left to their specs."""
    if cls.__module__.startswith("vukery."):
        return

    clashes = sorted((set(cls.__dict__) & _mode_names()) - HOOKS - _steps(cls))
    if clashes:
        hooks = ", ".join(sorted(HOOKS - {"scene_functions"}))
        raise ConfigError(
            f"{cls.__name__}: {', '.join(clashes)}: Mode's own, which vukery calls; name yours "
            f"something else. A mode can define {hooks}"
        )


def _steps(cls: type) -> set[str]:
    """The public steps of the built-in mode it changes, which it may override."""
    return {
        name
        for base in cls.__mro__[1:]
        if base.__module__.startswith("vukery.") and base.__module__ != __name__
        for name in vars(base)
        if not name.startswith("_")
    }


@functools.cache
def _mode_names() -> frozenset[str]:
    """What Mode does: its methods and properties, its private ones too."""
    return frozenset(
        name
        for name in dir(Mode)
        if not name.startswith("__") and _is_doing(inspect.getattr_static(Mode, name))
    )


def _is_doing(value: Any) -> bool:
    return callable(value) or isinstance(value, property | staticmethod | classmethod)


@dataclass(frozen=True)
class _Look:
    """How ``light()`` lights a light: a color (None: given back), flashing or not."""

    color: Any = None
    flash: float | None = None
    priority: int = 0


class _State(RenamedState, Logs):
    """What a mode is, its settings, and what it does for game code: scores, events, coils."""

    renamed_state: ClassVar[dict[str, str]] = {
        "active": "is_active",
        "starting": "is_starting",
        "stopping": "is_stopping",
    }

    name: ClassVar[str] = ""
    """Its name, for its events and ``is_running``: from the class's (``HoleScore`` is
    ``hole_score``)."""
    priority: ClassVar[int] = 100
    """Higher runs first, and can block lower."""
    start_on: ClassVar[str | tuple[str, ...]] = ()
    """The event, or events, that start it."""
    stop_on: ClassVar[str | tuple[str, ...]] = ()
    """The event, or events, that stop it."""
    start_priority: ClassVar[int] = 0
    """Added to its priority where it waits in line to start on an event: ``ball_ending`` stops
    the ball's modes at 0, so a mode that starts below that comes after them."""
    is_game: ClassVar[bool] = True
    """It only runs during a game, and stops when the game ends."""
    will_stop_on_ball_end: ClassVar[bool | None] = None
    """It stops at the end of each ball. ``None``, the default: a game mode does, and a mode that
    runs outside games doesn't."""
    will_use_wait_queue: ClassVar[bool] = False
    """Started by a queue event (``game_ending``…), it holds it until it stops: the game ends
    after it."""
    scenes: ClassVar[tuple[SceneFunction, ...]] = ()
    """The ``@scene`` functions it can show."""
    tags: ClassVar[str | tuple[str, ...]] = ()
    """Names it answers to along with other modes: ``is_running("multiballs")``,
    ``mode_multiballs_started``."""
    font: ClassVar[str | None] = None
    """The font of its scenes' texts that don't name one (by default the ``media: font:``)."""
    player_vars: ClassVar[dict[str, Any]] = {}
    """The player variables it keeps, and what each starts a game as: ``{"ramps": 0}``."""
    scoring: ClassVar[dict[str, Entry]] = {}
    """What it scores: a switch or event's name, and its ``Score`` or ``Award``."""
    sounds: ClassVar[dict[str, Sound]] = {}
    """What switches and events sound like while it runs."""
    stop_after: ClassVar[float | None] = None
    """Seconds it runs for, from its start, unless something stops it sooner (a hurry-up):
    ``self.stop(after=…)`` starts the clock over."""

    @property
    def _mode(self) -> Mode:
        """Itself, as the mode its parts are for: a ``_State`` is only ever one."""
        return cast("Mode", self)

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if not cls.__dict__.get("name"):
            cls.name = _snake(cls.__name__)
        if old := sorted(set(cls.__dict__) & set(RENAMED)):
            renames = ", ".join(f"{name} is {RENAMED[name]}" for name in old)
            raise ConfigError(f"{cls.__name__}: renamed in vukery 0.1: {renames}")
        _check_own_names(cls)

    def __init__(self, machine: Machine):
        self.machine = machine
        self._wait_queue: Any = None
        self.is_active = self.is_starting = self.is_stopping = False
        self._no_handlers()
        self._nothing_shown()
        self.configure_logging(f"modes.{self.name}")
        for part in self._parts():
            # banks and ladders check their switches and lights as the mode loads
            getattr(self, part)

    def _no_handlers(self) -> None:
        self._event_handlers: list[Handler] = []
        self._switch_handlers: list[Handler] = []
        self._timed: list[Any] = []
        self._delays: dict[str, Timer] = {}

    def _nothing_shown(self) -> None:
        self._lit: dict[str, Light] = {}   # what light() has lit
        # what it flashes, each with a show of its own
        self._flashing: dict[str, _Look] = {}
        self._written: dict[str, SegmentDisplay] = {}   # what segment_display() has shown on
        self._outlasting: dict[str, Timer] = {}   # scenes shown with will_outlast_mode, by name

    def __repr__(self) -> str:
        state = "running" if self.is_active else "stopped"
        return f"<Mode {self.name} ({state}, priority {self.priority})>"

    @property
    def will_end_with_ball(self) -> bool:
        own = self.will_stop_on_ball_end
        return self.is_game if own is None else own

    @property
    def events(self):
        """The machine's events (``self.events.post(...)``, as ``self.post``)."""
        return self.machine.events

    @property
    def player(self) -> Player | None:
        """The current player, or ``None`` with no game."""
        game = self.machine.game
        return game.player if game else None

    def score(self, points: int, source: str | None = None) -> None:
        """Add points to the current player's score, after every running mode's ``adjust_score``.

        ``source``: what scored (a switch or event name), for adjusters that care.
        """
        if self.player is not None:
            self.player.score += self.machine.adjust_score(points, source)

    def adjust_score(self, points: float, source: str | None) -> float:
        """Override to change every score while this mode runs (multipliers, suppression…).

        Called for each score, on each running mode, highest priority first.
        """
        return points

    def post(self, event: str, **kwargs: Any) -> None:
        """Post an event, with these arguments."""
        self.machine.events.post(event, **kwargs)

    def pulse(
        self,
        coil: str,
        pulse_ms: int | None = None,
        pulse_power: float | None = None,
    ) -> None:
        """Pulse a coil: its own pulse (its ``default_pulse_ms`` and power, and the operator's
        strength) unless this one says. The coil's limits hold either way."""
        self.machine.coils[coil].pulse(pulse_ms, pulse_power)

    def is_running(self, *names: str) -> bool:
        """Is this mode running, or any of these (modes, or a tag they share)? A mode that's
        stopping already isn't."""
        asked = [mode for name in names for mode in self.machine.modes.named(name)]
        return any(mode.is_active and not mode.is_stopping for mode in asked or [self])

    def serial_port(self, name: str) -> GameSerialPort:
        """One of the game's own boards, from ``serial_ports:``: ``write`` bytes to it. Whether
        it really opens follows the environment, never the mode."""
        return self.machine.serial_port(name)

    @classmethod
    def _parts(cls) -> list[str]:
        """The parts declared on the mode, banks and multiballs and such (their attribute names)."""
        return [
            name for name in dir(cls) if isinstance(inspect.getattr_static(cls, name, None), Part)
        ]



class _Showing(_State):
    """Its delays, and its scenes on the displays and what they say."""

    def delay(self, name: str, seconds: float, callback: Callable[[], Any]) -> None:
        """Call ``callback`` after ``seconds``, replacing a pending delay with the same name.

        Delays are cancelled when the mode stops.
        """
        self.cancel_delay(name)

        def fire() -> None:
            self._delays.pop(name, None)
            callback()

        self._delays[name] = self.machine.clock.call_later(seconds, fire)

    def every(self, name: str, seconds: float, callback: Callable[[], Any]) -> None:
        """Call ``callback`` every ``seconds``, the first time after that long, until the mode
        stops or ``cancel_delay(name)``. It's a delay that repeats, so they share their names."""
        if seconds <= 0:
            raise ValueError(f"every {name!r} needs some time in between, not {seconds}")
        self.cancel_delay(name)
        clock = self.machine.clock
        due = clock.now() + seconds

        def fire() -> None:
            nonlocal due
            # from when it was due, so it keeps time; set first, so the callback can cancel it
            due += seconds
            self._delays[name] = clock.call_later(max(0.0, due - clock.now()), fire)
            callback()

        self._delays[name] = clock.call_later(seconds, fire)

    def cancel_delay(self, name: str) -> None:
        """Cancel a delay (or a repeat, ``every``) by its name: nothing if there's none."""
        if timer := self._delays.pop(name, None):
            timer.cancel()

    def show_scene(  # smells fine: a game's words for showing a scene, each by name
        self,
        scene: Any,
        display: str | None = None,
        priority: int = 0,
        *,
        seconds: float | None = None,
        will_outlast_mode: bool = False,
        enters: str | None = None,
        enter_seconds: float = 0.3,
        is_overlay: bool = False,
    ) -> None:
        """Show one of the game's scenes (MPF: ``slide_player``): its function, or its name.

        ``display``: which display (MPF: ``target``); the first one by default.
        ``priority``: added to the mode's priority. The scene goes away when the mode stops, or
        after ``seconds`` (from now: showing it again starts them over). ``will_outlast_mode``: it
        stays for all of its ``seconds``, even if the mode stops first: how the mode ended, say.
        ``enters``: the side it slides in from (``left``, ``right``, ``top`` or ``bottom``), pushing
        out what was there as it looked just then (MPF: a ``push`` transition). The same scene can
        push itself out: show it, then publish its new values.
        ``is_overlay``: draw it over whatever scene the display shows, as it changes (MPF: a widget
        on the display); overlays go over one another by priority. Its background, if it has one,
        is drawn in its place, and only there.
        """
        if enters == "fade":
            raise ValueError(
                f"Scene {scene_name(scene)!r}: a scene slides in; its actors fade in "
                "(.enters(\"fade\"), or a Scene of them that does)"
            )
        if is_overlay and enters:
            raise ValueError(
                f"Scene {scene_name(scene)!r} is an overlay: it can't push the display's scene out "
                "(its actors can enter)"
            )
        self._time_scene(scene, seconds, will_outlast_mode)
        if self.machine.media is not None:
            enter = Move(enters, enter_seconds) if enters else None
            self.machine.media.show(
                self._mode,
                scene_name(scene),
                display,
                priority,
                enter,
                is_overlay,
            )

    def _time_scene(self, scene: Any, seconds: float | None, will_outlast_mode: bool) -> None:
        """Take it away after ``seconds``, from now: with the mode's delays, or past them."""
        if will_outlast_mode and seconds is None:
            raise ValueError(
                f"Scene {scene_name(scene)!r} outlasts its mode, so say for how long: seconds="
            )
        self._cancel_scene_timer(scene)
        if seconds is None:
            return
        if will_outlast_mode:
            timer = self.machine.clock.call_later(seconds, lambda: self.remove_scene(scene))
            self._outlasting[scene_name(scene)] = timer
        else:
            self.delay(_scene_timer(scene), seconds, lambda: self.remove_scene(scene))

    def scene_functions(self) -> tuple[SceneFunction, ...]:
        """The scenes this mode can show (its ``scenes``; a built-in mode may take them from its
        look)."""
        return type(self).scenes

    def publish(self, **values: Any) -> None:
        """Make values available to scenes as ``{<mode name>.<key>}``:
        ``self.publish(initials="AB")`` in the high_score mode is ``{high_score.initials}``. They
        stay until published again."""
        if self.machine.media is not None:
            self.machine.media.publish(self._mode, values)

    def remove_scene(
        self,
        scene: Any,
        *,
        exits: str | None = None,
        exit_seconds: float = 0.3,
    ) -> None:
        """Take a scene off the display.

        ``exits``: the side it slides out to, with what's under it right behind it. So a scene that
        came in from the right goes back with ``exits="right"``.
        """
        self._cancel_scene_timer(scene)
        if self.machine.media is not None:
            leave = Move(exits, exit_seconds) if exits else None
            self.machine.media.remove(self._mode, scene_name(scene), leave)

    def _cancel_scene_timer(self, scene: Any) -> None:
        self.cancel_delay(_scene_timer(scene))
        if timer := self._outlasting.pop(scene_name(scene), None):
            timer.cancel()

    def count_from(  # smells fine: a game's words for a count, each by name
        self,
        name: str,
        start: int,
        *,
        to: int,
        seconds: float,
        every: float = 0.1,
        step: int = 10,
    ) -> Count:
        """Publish ``name`` going from ``start`` to ``to`` over ``seconds``, every ``every``
        seconds, in ``step``s, with commas (``{<mode>.<name>}``): a hurry-up's worth, a bonus
        counting up. The ``Count`` it returns has its ``value`` now; ``finish()`` jumps to the end,
        and ``stop()`` publishes no more. Counting again under the same name starts over; it stops
        with the mode."""
        return Count(self._mode, name, Span(start, to, seconds, step), every)



class _Playing(_Showing):
    """Its sounds and its shows."""

    def play_sound(  # smells fine: a game's words for playing a sound, each by name
        self,
        sound: str | Sequence[str],
        *,
        volume: float | None = None,
        loops: int | None = None,
        priority: int = 0,
        start_at: float = 0.0,
        delay: float = 0.0,
        max_queue_time: float | None = None,
        fade_in: float | None = None,
        fade_out: float | None = None,
        events_when_played: tuple[str, ...] | None = None,
        events_when_stopped: tuple[str, ...] | None = None,
        mode_end_action: str | None = None,
    ) -> None:
        """Play a sound, or one of a sound pool's (MPF: ``sound_player``). A list of them plays
        one at random, ``"name|3"`` three times as likely (a pool's way): the game builds the list
        with ``if``s where MPF's pool had conditions (``sound{current_player.x==4}``).

        ``volume`` multiplies the sound's own (``sounds:``), up to full; ``priority`` is added to
        its own; the others replace its own.
        ``start_at``: seconds into the file. ``delay``: seconds to wait first. ``fade_in``: seconds
        to come up to its volume; ``fade_out``: seconds to go quiet when it's stopped.
        ``events_when_played`` are posted as it's heard starting, and ``events_when_stopped`` once
        it's over. When the mode stops, its sounds stop or finish their loop
        (the sound's ``mode_end_action``, or this play's: ``"stop"`` or ``"stop_looping"``).
        """
        media = self.machine.media
        # sound picks are the media's, as a pool's are: a spec's game.random(...) is for the rules
        sound = _one_of(sound, media.random if media is not None else random.Random())
        if media is not None:
            media.play_sound(
                self._mode,
                sound,
                volume=volume,
                loops=loops,
                priority=priority,
                start_at=start_at,
                delay=delay,
                max_queue_time=max_queue_time,
                fade_in=fade_in,
                fade_out=fade_out,
                events_when_played=events_when_played,
                events_when_stopped=events_when_stopped,
                mode_end_action=mode_end_action,
            )
        else:
            # still explain a name that doesn't exist
            self.machine.sounds.resolve(sound, random.Random(), {})

    def stop_sound(
        self,
        sound: str | None = None,
        *,
        track: str | None = None,
        fade_out: float | None = None,
    ) -> None:
        """Stop a sound (or a pool's) this mode played, over ``fade_out`` seconds (its own, by
        default). ``track=``, instead: every sound on that track, whichever mode played it (MPF's
        ``track_player`` ``stop_all_sounds``); ``track="__all__"``, every sound on every track."""
        media = self.machine.media
        match media, sound, track:
            case None, _, _:
                return
            case _, str(), None:
                media.stop_sound(self._mode, sound, fade_out)
            case _, None, str():
                media.stop_track(track, fade_out)
            case _:
                raise ConfigError("stop_sound takes a sound, or track=, one of them")

    def set_sound_volume(self, sound: str, volume: float) -> None:
        """Change how loud a sound (or a pool's) this mode played is, as it plays: ``volume`` times
        its own, up to full."""
        if self.machine.media is not None:
            self.machine.media.set_sound_volume(self._mode, sound, volume)

    def play_show(  # smells fine: a game's words for playing a show, each by name
        self,
        show: str | Show | Callable[..., Show],
        *,
        priority: int = 0,
        speed: float = 1.0,
        loops: int = -1,
        start_step: int = 1,
        tokens: dict[str, Any] | None = None,
        key: str | None = None,
        will_outlast_mode: bool = False,
        events_when_played: tuple[str, ...] = (),
        events_when_stopped: tuple[str, ...] = (),
        events_when_looped: tuple[str, ...] = (),
        events_when_completed: tuple[str, ...] = (),
    ) -> Any:
        """Play a show (MPF: show_player): a ``@show`` function (``lap_chaser``), called first if it
        takes something (``lap_chaser(LIME)``), or a YAML show by name. Its priority is added to
        the mode's; the same ``key`` (the show's name by default) replaces what's playing under
        it. It stops when this mode stops, unless ``will_outlast_mode``: then it plays to its end,
        so it needs one (``loops=0``, say). Returns the running show (stop, pause, resume,
        advance)."""
        return self.machine.shows.play(
            show,
            self._mode,
            priority=priority,
            speed=speed,
            loops=loops,
            start_step=start_step,
            tokens=tokens,
            key=key,
            will_outlast_mode=will_outlast_mode,
            events_when_played=events_when_played,
            events_when_stopped=events_when_stopped,
            events_when_looped=events_when_looped,
            events_when_completed=events_when_completed,
        )

    def stop_show(self, key: str | Callable[..., Show] | None = None) -> None:
        """Stop one of this mode's shows (its function, or its ``key`` if you gave one), or all."""
        match key:
            case None:
                self.machine.shows.stop(self.name)
            case str():
                self.machine.shows.stop(self.name, self._show_key(key))
            case _:
                self.machine.shows.stop(self.name, key.__name__)

    def _show_key(self, key: str) -> str:
        own = f"{self.name}.{key}"
        return own if own in self.machine.shows.shows else key



class _Lighting(_Playing):
    """Its lights, and what it shows on the segment displays: given back as it stops."""

    def light(  # smells fine: a game's words for lighting lights, each by name
        self,
        lights: str | Iterable[str],
        color: Any = "on",
        *,
        priority: int = 0,
        fade_ms: int | None = None,
        flash: float | None = None,
        first: int | None = None,
        rest: Any = None,
        is_exact: bool = False,
    ) -> None:
        """Light a light, a light group or several, until the mode stops.

        ``color``: a color, or ``"on"`` (the light's own). ``"off"`` keeps it dark, over what's
        under it; None gives it back, showing what's under it. ``priority`` is added to the mode's.

        - ``flash``: on and off, this many seconds each, instead of steady. Lighting it again
          (steady, flashing at another rate, or None) replaces it; lighting it again the same way
          leaves it alone, so it keeps its beat.
        - ``first``: only the first this many, in the group's order (a ladder, a count); the rest
          are ``rest`` (None: given back).
        - ``is_exact``: these are all the lights this mode has on: any other it lit is given back
          (lights worked out from the game: the progress inserts).

        For anything else that moves, play a show.
        """
        named = lights_named(self._mode, lights, f"{type(self).__name__}.light")
        if first is not None:
            if first < 0:
                raise ValueError(f"light: first must be 0 or more, not {first}")
            self._light_each(named[first:], _Look(rest, None, priority), fade_ms)
            named = named[:first]
        self._light_each(named, _Look(color, flash, priority), fade_ms)

        if is_exact:
            self._give_back_all_but(lights, fade_ms)

    def _give_back_all_but(self, lights: str | Iterable[str], fade_ms: int | None) -> None:
        asked = {light.name for light in lights_named(self._mode, lights, "light")}
        others = sorted({*self._lit, *self._flashing} - asked)
        self._light_each([self.machine.lights[name] for name in others], _Look(), fade_ms)

    def _light_each(self, lights: Iterable[Light], look: _Look, fade_ms: int | None) -> None:
        for light in lights:
            if self._flashing.get(light.name) == look:
                continue        # flashing as asked already: starting over would lose its beat
            if self._flashing.pop(light.name, None) is not None:
                self.stop_show(f"{FLASHING} {light.name}")
            self._light_one(light, look, fade_ms)

    def _light_one(self, light: Light, look: _Look, fade_ms: int | None) -> None:
        if look.color is None:
            self._unlight(light, fade_ms)
        elif look.flash is not None:
            self._flash(light, look)
        elif look.color == "on":
            light.on(fade_ms, self.priority + look.priority, self._key)
            self._lit[light.name] = light
        else:
            light.color(look.color, fade_ms, self.priority + look.priority, self._key)
            self._lit[light.name] = light

    def _unlight(self, light: Light, fade_ms: int | None = None) -> None:
        light.remove(self._key, fade_ms)
        self._lit.pop(light.name, None)

    def _flash(self, light: Light, look: _Look) -> None:
        assert look.flash is not None
        if look.flash <= 0:
            raise ValueError(f"light: flash must be more than 0 seconds, not {look.flash}")
        self._unlight(light)
        self._flashing[light.name] = look
        self.play_show(
            flashing(light.name, look.color, every=look.flash),
            priority=look.priority,
            key=f"{FLASHING} {light.name}",
        )

    def _segment_displays(self, displays: str | Iterable[str]) -> list[SegmentDisplay]:
        listed = [displays] if isinstance(displays, str) else list(displays)
        known = self.machine.segment_displays
        if unknown := [name for name in listed if name not in known]:
            where = f"{type(self).__name__}.segment_display"
            raise ConfigError(f"{where}: no segment display named {', '.join(unknown)}")
        return [known[name] for name in listed]

    @property
    def _key(self) -> str:
        return f"mode:{self.name}"

    def _give_back(self) -> None:
        for light in self._lit.values():
            light.remove(self._key)
        self._lit = {}
        self._flashing = {}   # its shows stop with the mode
        for display in self._written.values():
            display.remove_text(self._key)
        self._written = {}

    def segment_display(
        self,
        displays: str | Iterable[str],
        text: Any,
        *,
        priority: int = 0,
        is_flashing: bool = False,
    ) -> None:
        """Show ``text`` on a segment display, or several, until the mode stops (MPF:
        ``segment_display_player``).

        ``text``: digits and spaces, against the right; ``""`` blanks it, over what's under it.
        None gives it back, showing what's under it. ``priority`` is added to the mode's.
        """
        for display in self._segment_displays(displays):
            if text is None:
                display.remove_text(self._key)
                self._written.pop(display.name, None)
                continue

            display.add_text(str(text), self.priority + priority, self._key, is_flashing)
            self._written[display.name] = display



class _Scoring(_Lighting):
    """What its ``scoring`` scores, as handlers that run while it does."""

    def _add_scoring(self) -> None:
        for key, value in type(self).scoring.items():
            if key in self.machine.switch_groups:
                self._add_group_scoring(key, value)
            else:
                self._add_score(key, self._scoring_event(key), value)

    def _add_group_scoring(self, group: str, value: Entry) -> None:
        """Each of the group's switches, unless it has its own entry, by name or by tag."""
        for switch in self.machine.switch_groups[group]:
            own = {switch.name, *(f"sw_{tag}" for tag in switch.config.tags)}
            if not own & type(self).scoring.keys():
                self._add_score(switch.name, f"{switch.name}_active", value)

    def _scoring_event(self, key: str) -> str:
        if key in self.machine.switches.switches:
            return f"{key}_active"
        if key.startswith("s_"):
            self.warning_log("scoring: %r isn't a switch, so it's treated as an event name", key)
        return key

    def _add_score(self, key: str, event: str, value: Entry) -> None:
        """A handler on ``event`` for each variable the entry changes; ``key`` is the source."""
        for variable, amount, block in entries(value):
            handler = self._scoring_handler(key, variable, amount, block)
            self._switch_handlers.append(
                self.events.add_handler(
                    event,
                    handler,
                    priority=self.priority,
                    facility=facility(variable),
                )
            )

    def _scoring_handler(
        self,
        source: str,
        variable: str,
        amount: Any,
        block: Any,
    ) -> Callable[..., Any]:
        def handle(**_: Any) -> Block | None:
            player = self.player
            if player is None:
                return None
            points = resolve(amount, self._mode)
            if variable == "score":
                self.score(points, source)
            else:
                player.put(variable, player.get(variable, 0) + points)
            return Block(facility(variable)) if resolve(block, self._mode) else None

        return handle


    def scenes_to_define(self) -> tuple[SceneFunction, ...]:
        """Its scenes, and the ones its parts show themselves (a mystery's), each once: a built-in
        mode's look's, and its subclass's own ``scenes`` too."""
        shown = [function for part in self._part_objects() for function in part.scenes()]
        return tuple(dict.fromkeys((*self.scene_functions(), *type(self).scenes, *shown)))

    def sounds_of_parts(self) -> tuple[str, ...]:
        """The sounds its parts play themselves (a mystery's spin)."""
        return tuple(sound for part in self._part_objects() for sound in part.sounds())

    def _part_objects(self) -> list[Part[Any]]:
        return [inspect.getattr_static(type(self), name) for name in self._parts()]


class _Hooking(_Scoring):
    """Its methods hooked to their events and switches, as it starts."""

    def _add_hooks(self) -> None:
        self._add_scoring()
        for attribute in dir(type(self)):
            method: Callable[..., Any] | None = getattr(self, attribute, None)
            if method is None or not callable(method):
                continue
            for hook in self._hooks_of(attribute):
                hooked = self._hook_events if hook.kind == "event" else self._hook_switches
                hooked(method, hook)

    @classmethod
    def _hooks_of(cls, attribute: str) -> list[_Hook]:
        """The @on hooks on a method, and on each one it overrides: a step a subclass overrides
        still runs on its events."""
        hooks: list[_Hook] = []
        for parent in cls.__mro__:
            for hook in getattr(vars(parent).get(attribute), "_vukery_hooks", []):
                if hook not in hooks:
                    hooks.append(hook)
        return hooks

    def _hook_events(self, method: Callable[..., Any], hook: _Hook) -> None:
        named = parameters(method)
        wants_event = named is not None and "event" in named

        for event in hook.names:
            which: dict[str, Any] = {"event": event} if wants_event else {}
            self._event_handlers.append(
                self.events.add_handler(
                    event,
                    method,
                    priority=self.priority + hook.priority,
                    facility="handlers",
                    **which,
                )
            )

    def _hook_switches(self, method: Callable[..., Any], hook: _Hook) -> None:
        """The method runs for each of the switches, told which if it asks."""
        for index, switch in enumerate(self._switches_named(hook.names)):
            which: dict[str, Any] = {"index": index, "switch": switch}
            if hook.hold > 0:
                callback = functools.partial(method, **told(method, which))
                self._timed.append(
                    self.machine.switches.add_timed_handler(
                        switch,
                        callback,
                        hook.hold,
                        hook.state,
                    )
                )
                continue

            suffix = "active" if hook.state else "inactive"
            self._switch_handlers.append(
                self.events.add_handler(
                    f"{switch}_{suffix}",
                    method,
                    priority=self.priority + hook.priority,
                    facility="handlers",
                    **which,
                )
            )

    def _switches_named(self, names: tuple[str, ...]) -> list[str]:
        """Each switch, and each of a switch group's, in order."""
        switches: list[str] = []
        for name in names:
            if name in self.machine.switch_groups:
                switches += [switch.name for switch in self.machine.switch_groups[name]]
            else:
                switches.append(self.machine.switches[name].name)   # fails early on a typo
        return switches



class _Handing(_Hooking):
    """A mode that hands the machine to something else for a while: another program playing the
    game, say."""

    def take_switches(
        self,
        handler: Callable[[str, bool], Any],
        sharing: Iterable[str] = (),
    ) -> None:
        """From now on, every switch change goes to ``handler(name, is_active)``, and the machine's
        ball devices, targets and modes (this one's ``@on.switch`` too) don't see it: their
        events aren't posted. Those it's ``sharing`` (start, say) are seen as well. Ball search
        stops: it can't tell a ball has moved. The controller's own rules (flippers, slingshots)
        go on as they are, and coils keep their limits.

        The switches come back when the mode stops, or with ``give_switches_back()``."""
        switches = self.machine.switches
        if switches.taken is not None and switches.taken.by != self.name:
            raise VukeryError(f"{self.name} can't take the switches: {switches.taken.by} has them")
        shared = frozenset(sharing)
        for name in shared:
            switches[name]                     # a switch that isn't there says so now
        switches.taken = Taken(self.name, handler, shared)
        self.machine.ball_search.disable()

    def give_switches_back(self) -> None:
        """The machine's again, as at power-on: its devices read their switches as they are now,
        without events, and a ball left in a hole goes home (``machine.collect_balls()``)."""
        switches = self.machine.switches
        if switches.taken is None or switches.taken.by != self.name:
            return
        switches.taken = None
        self.machine.baseline_devices()
        self.machine.collect_balls()


class Mode(_Handing):
    """Base class for modes. Subclass it and set the class attributes."""

    def mode_will_start(self) -> None:
        """Called as the mode starts, before its handlers are added or anything is sent to it: set
        up here what its handlers need, since other modes' handlers of ``mode_<name>_started`` run
        before ``mode_start()``, and can post events it hears. Like any handler, it can name the
        arguments it wants of the event that started the mode."""

    def mode_start(self) -> None:
        """Called once the mode has started. Like any handler, it can name the arguments it wants
        of the event that started the mode."""

    def mode_stop(self) -> None:
        """Called once the mode has stopped. Its lights, shows, scenes and sounds end with it, so
        there's only the rest to see to."""

    def cue(self, cue: Cue) -> None:
        """How to get the machine to where this mode starts, for ``vuk me``'s mode list and
        ``game.cue(name)`` in specs (see vukery.core.cue). By default: a game with its ball shot,
        for a game mode, then the mode started. Override it when more has to be true first."""
        if self.is_game:
            cue.start_game()
            cue.plunge()
        cue.start(self.name)

    @classmethod
    def has_own_cue(cls) -> bool:
        """Whether it says how to get to it, or has the default (refused for an elevated mode)."""
        return cls.cue is not Mode.cue

    def start(self, **kwargs: Any) -> None:
        """Start it, unless it's running or starting already, or it's a game mode with no game."""
        if self.is_active or self.is_starting:
            return
        if self.is_game and not self.machine.game:
            self.warning_log("Not starting: it's a game mode and no game is running")
            return
        self.is_starting = True
        self._hold(kwargs.get("queue"))
        self.events.post(f"mode_{self.name}_will_start")
        self._call(self.mode_will_start, kwargs)
        self.events.post_queue(f"mode_{self.name}_starting", callback=lambda: self._started(kwargs))

    def _hold(self, queue: Any) -> None:
        """MPF's use_wait_queue: what posted the queue event waits for this mode to finish."""
        if self.will_use_wait_queue and queue is not None:
            queue.wait()
            self._wait_queue = queue

    def _started(self, kwargs: dict[str, Any]) -> None:
        if not self.is_starting:
            return
        self.is_starting, self.is_active = False, True
        self._join()
        self.info_log("Started (priority %s)", self.priority)
        if self.stop_after is not None:
            self.stop(after=self.stop_after)
        self.events.post(
            f"mode_{self.name}_started",
            callback=lambda: self._call(self.mode_start, kwargs),
        )
        self._post_tags("started")

    def _join(self) -> None:
        """Its handlers, its sounds on the soundboard, and its parts (banks, ladders) started."""
        self._add_hooks()
        if self.sounds:
            soundboard(self.machine).join(self)
        for part in self._parts():
            inspect.getattr_static(type(self), part).mode_started(self)

    def _post_tags(self, what: str) -> None:
        """``mode_<tag>_started`` or ``_stopped``, for each of its tags."""
        for tag in tags_of(self):
            self.events.post(f"mode_{tag}_{what}", mode=self.name)

    @staticmethod
    def _call(hook: Callable[..., Any], kwargs: dict[str, Any]) -> None:
        hook(**told(hook, kwargs))

    def stop(self, after: float | None = None, **kwargs: Any) -> None:
        """Stop the mode. ``after``: in this many seconds instead, from now, replacing any stop
        already on its way (a hurry-up that starts its clock over on each hit)."""
        if after is not None:
            self.delay(STOP_AFTER, after, self.stop)
            return
        if not (self.is_active or self.is_starting) or self.is_stopping:
            return
        self.is_starting, self.is_stopping = False, True
        self.events.post(f"mode_{self.name}_will_stop")
        self._leave()
        self.machine.shows.stop_with(self.name)   # they give their lights back too
        self.events.post_queue(f"mode_{self.name}_stopping", callback=lambda: self._stopped(kwargs))

    def _leave(self) -> None:
        """No more switch handlers, sounds on the soundboard or delays, and its parts (banks and
        ladders) and lights give their lights back."""
        self._unhook_switches()
        if self.sounds:
            soundboard(self.machine).leave(self)
        for name in list(self._delays):
            self.cancel_delay(name)
        for part in self._parts():
            inspect.getattr_static(type(self), part).mode_stopped(self)
        self._give_back()
        self.give_switches_back()

    def _unhook_switches(self) -> None:
        self.events.remove_handlers(self._switch_handlers)
        self._switch_handlers = []
        for timed in self._timed:
            self.machine.switches.remove_timed_handler(timed)
        self._timed = []

    def _stopped(self, kwargs: dict[str, Any]) -> None:
        self.events.post(f"mode_{self.name}_stopped", callback=lambda: self._finish(kwargs))
        self._post_tags("stopped")

    def _finish(self, kwargs: dict[str, Any]) -> None:
        self._call(self.mode_stop, kwargs)
        self._give_back()   # lit since, as it stopped
        self.machine.shows.stop_with(self.name)
        self._release()
        self.events.remove_handlers(self._event_handlers)
        self._event_handlers = []
        self.is_active = self.is_stopping = False
        self.info_log("Stopped")

    def _release(self) -> None:
        """What waited on its queue event goes on, and its scenes and sounds end."""
        if self._wait_queue is not None:
            self._wait_queue.clear()
            self._wait_queue = None
        if self.machine.media is not None:
            self.machine.media.remove(self, keep=self._outlasting)
            self.machine.media.stop_sounds(self)



def _scene_timer(scene: Any) -> str:
    """The delay that takes a scene shown for some ``seconds`` away."""
    return f"scene:{scene_name(scene)}"


def _start_events(mode: Mode) -> tuple[str, ...]:
    return (mode.start_on,) if isinstance(mode.start_on, str) else tuple(mode.start_on)


def _stop_events(mode: Mode) -> tuple[str, ...]:
    return (mode.stop_on,) if isinstance(mode.stop_on, str) else tuple(mode.stop_on)


def tags_of(mode: Mode) -> tuple[str, ...]:
    return (mode.tags,) if isinstance(mode.tags, str) else tuple(mode.tags)


class ModeController:
    """Starts and stops modes on their events, at ball end and at game end."""

    def __init__(self, machine: Machine):
        self.machine = machine
        self.modes: dict[str, Mode] = {}
        self._elevated: set[str] | None = None
        # as MPF's: a ball's modes stop inside ball_ending, before lower-priority handlers (tilt)
        # wait on it
        machine.events.add_handler("ball_ending", self._ball_ending, priority=0)

    def add(self, mode: Mode) -> None:
        self.modes[mode.name] = mode
        self._elevated = None
        events = self.machine.events

        def start(**kwargs: Any) -> None:
            mode.start(**kwargs)

        def stop(**kwargs: Any) -> None:
            mode.stop(**kwargs)

        for event in _start_events(mode):
            events.add_handler(event, start, priority=mode.priority + mode.start_priority + 1)
        for event in _stop_events(mode):
            # stop handlers run before start handlers on the same event (MPF: stop_priority + 1)
            events.add_handler(event, stop, priority=mode.priority + 2)

    def __getitem__(self, name: str) -> Mode:
        return self.modes[name]

    def named(self, name: str) -> list[Mode]:
        """The mode of this name, or every mode with this tag."""
        if name in self.modes:
            return [self.modes[name]]
        if tagged := [mode for mode in self.modes.values() if name in tags_of(mode)]:
            return tagged
        raise ConfigError(f"There's no mode named {name}, and none has it in its tags")

    def check_tags(self) -> None:
        """A tag can't be a mode's name too: which one would ``is_running`` mean?"""
        for mode in self.modes.values():
            for tag in tags_of(mode):
                if tag in self.modes:
                    raise ConfigError(f"modes: {mode.name}: the tag {tag!r} is a mode's name")

    def is_elevated(self, name: str) -> bool:
        """Whether the mode starts on the game's own events, not with the machine or a game and
        its ball (see vukery.core.cue). Worked out once, as the modes are all there."""
        if self._elevated is None:
            from vukery.core.cue import elevated

            starts = {mode.name: _start_events(mode) for mode in self.modes.values()}
            tags = {mode.name: tags_of(mode) for mode in self.modes.values()}
            self._elevated = elevated(starts, tags)
        return name in self._elevated

    def running(self) -> list[Mode]:
        return sorted(
            (m for m in self.modes.values() if m.is_active),
            key=lambda m: m.priority,
            reverse=True,
        )

    def stop_for_ball_end(self) -> None:
        for mode in self.modes.values():
            if mode.is_active and mode.will_end_with_ball:
                mode.stop()

    def _ball_ending(self, queue: Any, **_: Any) -> None:
        """Stop the modes that end with the ball, and hold ``ball_ending`` until they have (MPF's
        order)."""
        stopping = [m for m in self.modes.values() if m.is_active and m.will_end_with_ball]
        if not stopping:
            return
        queue.wait()
        self._stop(stopping, then=queue.clear)

    def stop_game_modes(self, then: Callable[[], None] = lambda: None) -> None:
        """Stop the game's modes, and call ``then`` once they all have: until then, what they do
        as they stop (and what others do as they hear it) still has its game."""
        self._stop([m for m in self.modes.values() if m.is_active and m.is_game], then)

    def _stop(self, stopping: list[Mode], then: Callable[[], None]) -> None:
        """Stop each of ``stopping``, and call ``then`` as the last one's ``mode_<name>_stopped`` is
        posted: what it posts comes after they've all stopped."""
        if not stopping:
            then()
            return
        waiting = {m.name for m in stopping}
        events = self.machine.events

        def stopped(name: str, **_: Any) -> None:
            waiting.discard(name)
            if not waiting:
                events.remove_handlers(handlers)
                then()

        handlers = [
            events.add_handler(f"mode_{mode.name}_stopped", functools.partial(stopped, mode.name))
            for mode in stopping
        ]
        for mode in stopping:
            mode.stop()
