"""The show engine: lights, coils and events over time.

A game writes its shows in Python (``vukery.shows``). This plays them, and
also reads MPF's YAML shows from the folder of the mode they belong to.

``modes/flash_score/bumper_flash.yaml`` is the show ``flash_score.bumper_flash``.
Its own mode plays it as ``bumper_flash``; any other mode by the full name.

A show file is one of two things:

**Frames** over lights or light groups (one row a frame, one column a light)::

    every: 0.1s
    lights: bumper1_ring          # a group, a light, or a list of them: the columns, in order
    colors: {X: (color)}          # a letter's color; (color) is a token, filled in when played
    frames: |
      X.X.X.X.X.X.X.X.X.X.X.X.
      .X.X.X.X.X.X.X.X.X.X.X.X

  ``.`` is off, ``-`` leaves the light alone, and spaces are ignored (use
  them to line columns up).

**Steps**, MPF's own show format (a list), for coils, events and anything
timed by hand::

    - time: 0
      coils: c_chime1
    - time: +0.25s
      coils: c_chime3
      events: match_chimed

  A step has ``time`` (absolute, or ``+`` relative to the step before) or
  ``duration`` (``-1`` holds until the show is stopped), and any of
  ``lights``, ``coils`` and ``events``. Lights take a color (``ff8800``),
  ``on``, ``off``, or ``{color: ..., fade: 200ms}``.

Tokens: ``(name)`` anywhere in the file is replaced by ``tokens`` when
the show plays, in names (``(lights): on``) and in values (``(color)``).

Playing follows MPF's ``show_player``: priority (added to the mode's),
speed, loops (``-1`` forever), start step, pause, resume, advance, and
``events_when_played/stopped/looped/completed``. A show keeps its lights on
each light's stack under its own key, so stopping it shows what was
underneath. A mode's shows stop when the mode stops.
"""

import inspect
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from itertools import count
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, cast

import yaml

from vukery.core.errors import ConfigError, RenamedState
from vukery.core.log import Logs
from vukery.core.yaml_values import mapping, names, parse_yaml
from vukery.devices.light import SHOW_KEY
from vukery.media.scenes import scene_name

if TYPE_CHECKING:
    from vukery.core.machine import Machine
    from vukery.core.modes import Mode

TOKEN = re.compile(r"\(([A-Za-z_][A-Za-z0-9_]*)\)")
STEP_KEYS = {"time", "duration", "lights", "coils", "events"}
FRAME_KEYS = {"every", "lights", "colors", "frames"}
LATER = {"sounds", "slides", "widgets", "shows", "show_tokens", "light_player", "leds"}
OFF = "off"
# MPF's: let the light go, so what's under the show shows again
STOP = "stop"
UNCHANGED = "-"


def seconds(value: Any, where: str) -> float:
    """``0.5``, ``"500ms"``, ``"0.5s"`` or ``"+0.5s"`` (the ``+`` is for relative times) as
    seconds."""
    match value:
        case bool():
            raise ConfigError(f"{where}: expected a time, got {value!r}")
        case int() | float():
            return float(value)
        case str() as text:
            return _text_seconds(text, where)
        case _:
            raise ConfigError(f"{where}: expected a time, got {value!r}")


def _text_seconds(value: str, where: str) -> float:
    text = value.strip().lstrip("+")
    try:
        if text.endswith("ms"):
            return float(text[:-2]) / 1000
        return float(text.removesuffix("s"))
    except ValueError:
        raise ConfigError(f"{where}: {value!r} isn't a time (e.g. 0.5, 500ms or 0.5s)") from None


@dataclass(frozen=True)
class LightChange:
    target: str | int  # a light or a light group; in a frame, the column's number
    color: Any         # "on", "off", "stop" (let it go), a color, or (r, g, b)
    fade_ms: int | None = None


@dataclass(frozen=True)
class Step:
    duration: float   # seconds; -1 holds until the show is stopped or advanced
    lights: tuple[LightChange, ...] = ()
    # (coil, "pulse" / "enable" / "disable", or how many ms to pulse it)
    coils: tuple[tuple[str, str | int], ...] = ()
    events: tuple[str, ...] = ()
    sounds: tuple[str, ...] = ()    # played out, whatever the show does next
    scenes: tuple[Any, ...] = ()    # its mode's: shown until the show stops
    shows: tuple[Any, ...] = ()     # played until the show stops
    columns: tuple[str, ...] = ()   # a frame: the lights and groups its columns are, in order
    width: int = 0                  # a frame: how many columns its row has


def _replace(data: Any, tokens: Mapping[str, Any]) -> Any:
    """``data`` with every ``(token)`` replaced, in keys and values."""
    match data:
        case str() as text:
            return _replace_text(text, tokens)
        case dict():
            return {
                _replace(k, tokens): _replace(v, tokens)
                for k, v in cast(dict[Any, Any], data).items()
            }
        case list():
            return [_replace(v, tokens) for v in cast(list[Any], data)]
        case _:
            return data


def _replace_text(text: str, tokens: Mapping[str, Any]) -> Any:
    whole = TOKEN.fullmatch(text)
    if whole and whole.group(1) in tokens:
        return tokens[whole.group(1)]  # a whole-value token keeps its type (e.g. a list)
    return TOKEN.sub(lambda m: str(tokens.get(m.group(1), m.group(0))), text)


def _tokens_in(data: Any) -> set[str]:
    match data:
        case str():
            return set(TOKEN.findall(data))
        case dict():
            pairs = cast(dict[Any, Any], data).items()
            return set[str]().union(*(_tokens_in(k) | _tokens_in(v) for k, v in pairs))
        case list():
            return set[str]().union(*(_tokens_in(v) for v in cast(list[Any], data)))
        case _:
            return set()


class Show:
    """A show loaded from a file; ``steps()`` makes the steps for a set of token values."""

    def __init__(self, name: str, data: Any):
        self.name = name
        self.data = data
        self.tokens = _tokens_in(data)
        self.made: tuple[Step, ...] | None = None     # a Python show's steps
        self._cache: dict[str, tuple[Step, ...]] = {}
        if not isinstance(data, (list, dict)) or not data:
            raise ConfigError(
                f"show {name}: expected frames (every, lights, colors, frames) or a list of steps"
            )

    @classmethod
    def of(cls, name: str, steps: tuple[Step, ...]) -> Show:
        """A show from its steps (what ``@show`` makes)."""
        if not steps:
            raise ConfigError(f"show {name}: it has no steps")
        show = cls(name, [{}])
        show.made = steps
        return show

    @classmethod
    def load(cls, name: str, path: Path) -> Show:
        try:
            return cls(name, parse_yaml(path.read_text()))
        except yaml.YAMLError as e:
            raise ConfigError(f"{path}: {e}") from e

    def steps(self, tokens: Mapping[str, Any] | None = None) -> tuple[Step, ...]:
        tokens = dict(tokens or {})
        if unknown := sorted(set(tokens) - self.tokens):
            raise ConfigError(
                f"show {self.name}: no token named {', '.join(unknown)} "
                f"(its tokens: {', '.join(sorted(self.tokens)) or 'none'})"
            )
        if self.made is not None:
            return self.made
        cache_key = repr(sorted(tokens.items()))
        if cache_key not in self._cache:
            data = _replace(self.data, tokens)
            self._cache[cache_key] = (
                _frames(self.name, mapping(data))
                if isinstance(data, dict)
                else _steps(self.name, cast(list[Any], data))
            )
        return self._cache[cache_key]


# --- the frames form


def _frames(name: str, data: dict[str, Any]) -> tuple[Step, ...]:
    where = f"show {name}"
    if unknown := sorted(set(data) - FRAME_KEYS):
        raise ConfigError(
            f"{where}: frames take every, lights, colors and frames, not {', '.join(unknown)}"
        )
    every = seconds(data.get("every", 0.1), f"{where}: every")
    columns = tuple(names(data.get("lights"), f"{where}: lights"))
    if not columns:
        raise ConfigError(f"{where}: lights: give the lights or light groups the columns are")
    colors = mapping(data.get("colors"), f"{where}: colors")
    return tuple(
        Step(every, _row(row, f"{where}: frame {n}", colors), columns=columns, width=len(row))
        for n, row in enumerate(_frame_rows(data, where), start=1)
    )


def _frame_rows(data: dict[str, Any], where: str) -> list[str]:
    rows = [
        line.replace(" ", "")
        for line in str(data.get("frames") or "").splitlines()
        if line.strip()
    ]
    if not rows:
        raise ConfigError(f"{where}: frames: give at least one row")
    return rows


def _row(row: str, where: str, colors: dict[str, Any]) -> tuple[LightChange, ...]:
    """One frame. Columns are numbered here; a group stands for its lights, so the
    real lights (and the row's width) are matched up once groups are known."""
    changes = (_mark(column, mark, where, colors) for column, mark in enumerate(row))
    return tuple(change for change in changes if change is not None)


def _mark(column: int, mark: str, where: str, colors: dict[str, Any]) -> LightChange | None:
    """A column's mark: ``.`` off, ``-`` as it was (None), or a letter in ``colors``."""
    match mark:
        case ".":
            return LightChange(column, OFF)
        case "-":
            return None
        case letter if letter in colors:
            return LightChange(column, colors[letter])
        case letter:
            raise ConfigError(f"{where}: {letter!r} has no color in colors:")


# --- MPF's steps form


def _steps(name: str, data: list[Any]) -> tuple[Step, ...]:
    steps, total = _first_wait(name, data)
    for i, raw in enumerate(data):
        where = f"show {name}: step {i + 1}"
        step = _checked_step(raw, where)
        duration = _duration(data, i, total, where)
        if duration is None:
            break  # an empty last step only marks where the show ends (MPF)
        total = -1 if duration < 0 or total < 0 else total + duration
        steps.append(
            Step(
                duration,
                _lights(step.get("lights"), where),
                _coils(step.get("coils"), where),
                names(step.get("events"), f"{where}: events"),
            )
        )
    return tuple(steps)


def _first_wait(name: str, data: list[Any]) -> tuple[list[Step], float]:
    """A show whose first step has a ``time`` waits that long first: a step of nothing."""
    if isinstance(data[0], dict) and "time" in data[0] and seconds(data[0]["time"], "") != 0:
        first = seconds(data[0]["time"], f"show {name}: step 1")
        return [Step(first)], first
    return [], 0.0


def _checked_step(raw: Any, where: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ConfigError(f"{where}: a step is a mapping (time or duration, lights, coils, events)")
    step = cast(dict[str, Any], raw)
    if later := sorted(set(step) & LATER):
        raise ConfigError(f"{where}: {', '.join(later)} in shows isn't supported yet")
    if unknown := sorted(set(step) - STEP_KEYS):
        raise ConfigError(f"{where}: unknown section(s): {', '.join(unknown)}")
    return step


def _duration(data: list[Any], i: int, total: float, where: str) -> float | None:
    """MPF's rules: a step lasts its ``duration``, or until the next step's ``time``, or 1
    second."""
    step = data[i]
    following = data[i + 1] if i + 1 < len(data) and isinstance(data[i + 1], dict) else None
    is_timed = following is not None and "time" in following
    if "duration" in step:
        return _own_duration(step["duration"], is_timed, where)
    if following is not None and is_timed:
        return _until(following["time"], total, where)
    if following is None and set(step) == {"time"} and i > 0:
        return None
    return 1.0


def _own_duration(duration: Any, is_timed: bool, where: str) -> float:
    if is_timed:
        raise ConfigError(
            f"{where}: has a duration, and the next step a time: use one or the other"
        )
    return seconds(duration, f"{where}: duration")


def _until(next_time: Any, total: float, where: str) -> float:
    """How long until the next step's ``time``: relative (``+0.5s``) or from the show's start."""
    if str(next_time).startswith("+"):
        return seconds(next_time, where)
    if total < 0:
        raise ConfigError(f"{where}: an absolute time can't follow a step that holds (duration -1)")
    duration = seconds(next_time, where) - total
    if duration < 0:
        raise ConfigError(
            f"{where}: the next step's time ({next_time}) is before this one's: "
            "times only go forward"
        )
    return duration


def _lights(value: Any, where: str) -> tuple[LightChange, ...]:
    return tuple(
        _light(target, setting, where)
        for target, setting in mapping(value, f"{where}: lights").items()
    )


def _light(target: str, setting: Any, where: str) -> LightChange:
    match setting:
        case {"color": color, **rest}:
            return LightChange(target, color, _fade_ms(rest.get("fade"), f"{where}: {target}"))
        case True:
            return LightChange(target, "on")
        case False | 0:
            return LightChange(target, OFF)
        case _:
            return LightChange(target, setting)


def _fade_ms(fade: Any, where: str) -> int | None:
    return None if fade is None else round(seconds(fade, f"{where}: fade") * 1000)


def _coils(value: Any, where: str) -> tuple[tuple[str, str], ...]:
    match value:
        case None:
            return ()
        case dict():
            pairs = cast(dict[str, Any], value).items()
            return tuple((str(coil), _coil_action(coil, setting, where)) for coil, setting in pairs)
        case _:
            return tuple((coil, "pulse") for coil in names(value, f"{where}: coils"))


def _coil_action(coil: str, setting: Any, where: str) -> str:
    action = str(mapping(setting).get("action", "pulse"))
    action = {"on": "enable", "off": "disable"}.get(action, action)
    if action not in ("pulse", "enable", "disable"):
        raise ConfigError(f"{where}: coils: {coil}: action is pulse, enable or disable")
    return action


# MPF's built-in shows, by the same names. Tokens: ``lights`` (a light or a group), ``color``.
BUILT_IN: dict[str, list[dict[str, Any]]] = {
    "on": [{"duration": -1, "lights": {"(lights)": "on"}}],
    "off": [{"duration": -1, "lights": {"(lights)": "off"}}],
    "led_color": [{"duration": -1, "lights": {"(lights)": "(color)"}}],
    "flash": [
        {"duration": 1, "lights": {"(lights)": "on"}},
        {"duration": 1, "lights": {"(lights)": "off"}},
    ],
    "flash_color": [
        {"duration": 1, "lights": {"(lights)": "(color)"}},
        {"duration": 1, "lights": {"(lights)": "off"}},
    ],
}


# --- playing


@dataclass(frozen=True)
class ShowPlay:
    """How a show plays: under ``key``, its steps (tokens filled in), at ``priority`` (its mode's
    added), ``speed`` times as fast, ``loops`` more times (-1: forever), from ``start_step``. Its
    ``events`` are posted as it's played, stopped, looped and completed."""

    key: str
    steps: tuple[Step, ...]
    priority: int
    speed: float = 1.0
    loops: int = -1
    start_step: int = 1
    events: Mapping[str, tuple[str, ...]] = field(default_factory=dict[str, tuple[str, ...]])
    will_outlast_mode: bool = False   # it plays to its end, whenever its mode stops
    mode: Mode | None = None          # what plays its sounds and shows its scenes


class Inside:
    """What a show has started from its steps: the lights it lit, its mode's scenes (each until a
    later step shows its own) and other shows, which last as long as it does. Its sounds play out
    on their own, as a coil's pulse does."""

    def __init__(self, shows: Shows, play: ShowPlay, context: str):
        self.shows, self.mode, self.key, self.context = shows, play.mode, play.key, context
        self.priority = play.priority - (play.mode.priority if play.mode else 0)
        self.lit: set[str] = set()
        self.scenes: dict[str, Any] = {}
        self.running: dict[str, RunningShow] = {}

    def start(self, step: Step) -> None:
        mode = self.mode
        if mode is None:
            return
        for sound in step.sounds:
            mode.play_sound(sound)
        self._scenes(mode, step.scenes)
        for show in step.shows:
            self._play(mode, show)

    def _scenes(self, mode: Mode, scenes: tuple[Any, ...]) -> None:
        """A step's scenes, in place of the ones before (MPF: a slide over the last one). A step
        with none leaves them up."""
        if not scenes:
            return
        names = {scene_name(scene) for scene in scenes}
        for name in [name for name in self.scenes if name not in names]:
            mode.remove_scene(self.scenes.pop(name))
        for scene in scenes:
            self._show(mode, scene)

    def _show(self, mode: Mode, scene: Any) -> None:
        name = scene_name(scene)
        if name not in {scene_name(function) for function in mode.scenes_to_define()}:
            raise ConfigError(
                f"show {self.key} shows scene {name!r}: add it to {type(mode).__name__}'s scenes"
            )
        mode.show_scene(scene, priority=self.priority)
        self.scenes[name] = scene

    def _play(self, mode: Mode, show: Any) -> None:
        inner = show if isinstance(show, str) else self.shows.make(show)
        key = f"{self.key}/{inner if isinstance(inner, str) else inner.name}"
        self.running[key] = self.shows.play(inner, mode, priority=self.priority, key=key)

    def stop(self) -> None:
        for light in self.lit:
            self.shows.machine.lights[light].remove(self.context)
        for show in self.running.values():
            show.stop()
        for scene in self.scenes.values():
            cast("Mode", self.mode).remove_scene(scene)     # only a mode's show shows scenes
        self.lit.clear()
        self.running.clear()
        self.scenes.clear()


class RunningShow(RenamedState):
    """A show that's playing (MPF: RunningShow)."""

    renamed_state: ClassVar[dict[str, str]] = {"stopped": "is_stopped", "paused": "is_paused"}
    current_index: int | None       # the step it's on

    def __init__(
        self,
        shows: Shows,
        show: Show,
        play: ShowPlay,
        on_stop: Callable[[RunningShow], None],
    ):
        self.shows, self.machine, self.show = shows, shows.machine, show
        self.steps, self.key, self.events = play.steps, play.key, play.events
        self.priority, self.speed, self.loops = play.priority, play.speed, play.loops
        self.will_outlast_mode, self.on_stop = play.will_outlast_mode, on_stop
        # the key its lights use on the stack
        self.context = f"{SHOW_KEY}{show.name}:{next(shows.ids)}"
        self.is_stopped = self.is_paused = False
        self._timer: Any = None
        self.inside = Inside(shows, play, self.context)
        self.next_index, self.current_index = _first_index(play.start_step, len(self.steps)), None
        self._run_next(self.events.get("played", ()))

    def __repr__(self) -> str:
        return (
            f"<RunningShow {self.show.name} step {(self.current_index or 0) + 1}/{len(self.steps)}>"
        )

    def stop(self) -> None:
        if self.is_stopped:
            return
        self.is_stopped = True
        self.shows.debug_log("Stopped %s (%s)", self.show.name, self.key)
        self._cancel()
        self.inside.stop()
        self.on_stop(self)
        self._post(self.events.get("stopped", ()))

    def pause(self) -> None:
        self.is_paused = True
        self._cancel()

    def resume(self) -> None:
        if self.is_paused and not self.is_stopped:
            self.is_paused = False
            self._run_next()

    def advance(self, steps: int = 1) -> None:
        """Go to the next step now (MPF: advance); with ``steps``, skip ahead."""
        if self.is_stopped:
            return
        self._cancel()
        self.next_index += steps - 1
        self._run_next()

    def _cancel(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _post(self, events: tuple[str, ...]) -> None:
        for event in events:
            self.machine.events.post(event)

    def _run_next(self, events: tuple[str, ...] = ()) -> None:
        self._timer = None
        pending = list(events)
        if self.next_index >= len(self.steps):
            if self.loops == 0:
                self.stop()
                self._post((*pending, *self.events.get("completed", ())))
                return
            pending += self._loop()
        self._play_step(tuple(pending))

    def _play_step(self, events: tuple[str, ...]) -> None:
        """The next step: its lights, coils and events, then the time it lasts."""
        self.current_index = self.next_index
        step = self.steps[self.current_index]
        self._apply(step)
        self._post(events)
        self.next_index += 1
        if step.duration >= 0 and not self.is_paused and not self.is_stopped:
            self._timer = self.machine.clock.call_later(step.duration / self.speed, self._run_next)

    def _loop(self) -> tuple[str, ...]:
        """Back to the first step, one loop fewer to go: its ``looped`` events."""
        self.loops -= 1 if self.loops > 0 else 0
        self.next_index = 0
        return self.events.get("looped", ())

    def _apply(self, step: Step) -> None:
        for change in step.lights:
            for light in self.shows.lights_for(str(change.target)):
                self._light(light, change)
        for coil, action in step.coils:
            if isinstance(action, int):
                self.machine.coils[coil].pulse(action)
            else:
                getattr(self.machine.coils[coil], action)()
        self.inside.start(step)
        self._post(step.events)

    def _light(self, light: Any, change: LightChange) -> None:
        if change.color == STOP:
            light.remove(self.context)
            self.inside.lit.discard(light.name)
            return
        if change.color == OFF:
            light.color((0, 0, 0), change.fade_ms, self.priority, self.context)
        elif change.color == "on":
            light.on(change.fade_ms, self.priority, self.context)
        else:
            light.color(change.color, change.fade_ms, self.priority, self.context)
        self.inside.lit.add(light.name)


def _first_index(start_step: int, steps: int) -> int:
    """``start_step`` counts from 1; 0 and below count back from the end, as MPF's do."""
    return (start_step - 1) if start_step > 0 else start_step % steps


def _has_required(function: Callable[..., Any]) -> bool:
    parameters = inspect.signature(function).parameters.values()
    return any(parameter.default is parameter.empty for parameter in parameters)


class _Finding(Logs):
    """Finding shows, and the lights and coils they name, and checking them."""

    machine: Machine
    shows: dict[str, Show]

    def check_functions(self, module: Any) -> None:
        """Check the ``@show`` functions a mode's file uses, as it loads. One that needs arguments
        is checked when it's played."""
        used = cast(dict[str, Any], vars(module))
        for value in list(used.values()):
            if getattr(value, "_vukery_show", False) and not _has_required(value):
                self.check(value())

    def check(self, show: Show) -> None:
        """Check everything that doesn't depend on tokens: lights, coils, frame widths."""
        steps = show.steps({token: f"({token})" for token in show.tokens})
        for step in steps:
            for change in step.lights:
                if isinstance(change.target, str) and "(" not in change.target:
                    self.lights_for(change.target)
            if step.columns and not any("(" in column for column in step.columns):
                self._columns(show, step, 1)
            for coil, _ in step.coils:
                if "(" not in coil and coil not in self.machine.coils:
                    raise ConfigError(f"show {show.name}: no coil named {coil!r}")

    def find(self, name: str, mode: str | None = None) -> Show:
        for candidate in ((f"{mode}.{name}",) if mode and "." not in name else ()) + (name,):
            if candidate in self.shows:
                return self.shows[candidate]
        raise ConfigError(
            f"No show named {name!r}"
            + (f" in mode {mode} or anywhere else" if mode else "")
            + f" (shows: {', '.join(sorted(self.shows)) or 'none'})"
        )

    def lights_for(self, target: str) -> list[Any]:
        if target in self.machine.lights:
            return [self.machine.lights[target]]
        if target in self.machine.light_groups:
            return list(self.machine.light_groups[target])
        raise ConfigError(f"No light or light group named {target!r}")

    def _expanded(self, show: Show, steps: tuple[Step, ...]) -> tuple[Step, ...]:
        """Frames number their columns: turn the numbers into the lights of the show's columns."""
        result: list[Step] = []
        for n, step in enumerate(steps, start=1):
            if not step.columns:
                result.append(step)
                continue
            lights = self._columns(show, step, n)
            result.append(
                Step(
                    step.duration,
                    tuple(
                        LightChange(lights[int(c.target)], c.color, c.fade_ms) for c in step.lights
                    ),
                    step.coils,
                    step.events,
                )
            )
        return tuple(result)

    def _columns(self, show: Show, step: Step, n: int) -> list[str]:
        lights = [light.name for column in step.columns for light in self.lights_for(column)]
        if step.width != len(lights):
            raise ConfigError(
                f"show {show.name}: frame {n} has {step.width} columns, but its lights are "
                f"{len(lights)} ({', '.join(lights)})"
            )
        return lights


class Shows(_Finding):
    """The machine's shows, from every mode's folder, and the ones playing. Each one played and
    stopped is logged (debug), as ``shows``."""

    def __init__(self, machine: Machine):
        self.machine = machine
        self.configure_logging("shows")
        self.shows: dict[str, Show] = {name: Show(name, data) for name, data in BUILT_IN.items()}
        self.playing: dict[tuple[str, str], RunningShow] = {}   # (mode, key) -> show
        self.ids = count(1)

    def load(self, game_dir: Path, modes: list[str]) -> None:
        """Every ``.yaml`` file in a mode's folder is a show, named ``<mode>.<file name>``."""
        for mode in modes:
            folder = game_dir / "modes" / mode
            for path in sorted(folder.glob("*.yaml")):
                show = Show.load(f"{mode}.{path.stem}", path)
                self.check(show)
                self.shows[show.name] = show

    def play(  # smells fine: a game's words for playing a show, each by name (play_show's)
        self,
        name: str | Show | Callable[..., Show],
        mode: Mode,
        *,
        priority: int = 0,
        speed: float = 1.0,
        loops: int = -1,
        start_step: int = 1,
        tokens: Mapping[str, Any] | None = None,
        key: str | None = None,
        will_outlast_mode: bool = False,
        events_when_played: tuple[str, ...] = (),
        events_when_stopped: tuple[str, ...] = (),
        events_when_looped: tuple[str, ...] = (),
        events_when_completed: tuple[str, ...] = (),
    ) -> RunningShow:
        show = self._show(name, mode)
        play = ShowPlay(
            key=key or show.name,
            steps=self._expanded(show, show.steps(tokens)),
            priority=mode.priority + priority,
            speed=speed,
            loops=loops,
            start_step=start_step,
            events={
                "played": events_when_played,
                "stopped": events_when_stopped,
                "looped": events_when_looped,
                "completed": events_when_completed,
            },
            will_outlast_mode=will_outlast_mode,
            mode=mode,
        )
        _check_play(show, play)
        return self._start(show, play, mode.name)

    def _show(self, name: str | Show | Callable[..., Show], mode: Mode) -> Show:
        """The show named (the mode's own first), or one a Python show function makes."""
        if isinstance(name, str):
            return self.find(name, mode.name)
        return self.make(name)

    def make(self, show: Show | Callable[..., Show]) -> Show:
        """A show, or the one a show function makes when it takes nothing."""
        made = show if isinstance(show, Show) else show()
        self.check(made)
        return made

    def _start(self, show: Show, play: ShowPlay, mode: str) -> RunningShow:
        self.stop(mode, play.key)  # the same key replaces what's playing under it (MPF)
        self.debug_log(
            "Playing %s (%s) for %s, priority %s, %s",
            show.name,
            play.key,
            mode,
            play.priority,
            "looping" if play.loops < 0 else f"{play.loops + 1} time(s)",
        )
        running = RunningShow(self, show, play, on_stop=lambda r: self._forget(mode, r))
        if not running.is_stopped:
            self.playing[(mode, play.key)] = running
        return running

    def _forget(self, mode: str, running: RunningShow) -> None:
        if self.playing.get((mode, running.key)) is running:
            del self.playing[(mode, running.key)]

    def stop(self, mode: str, key: str | None = None) -> None:
        """Stop one of a mode's shows (by key), or all of them."""
        for (owner, running_key), running in list(self.playing.items()):
            if owner == mode and key in (None, running_key):
                running.stop()

    def stop_with(self, mode: str) -> None:
        """A mode has stopped, so its shows do, but for the ones that outlast it."""
        for (owner, _), running in list(self.playing.items()):
            if owner == mode and not running.will_outlast_mode:
                running.stop()


def _check_play(show: Show, play: ShowPlay) -> None:
    holds = any(step.duration < 0 for step in play.steps)
    if play.will_outlast_mode and (play.loops < 0 or holds):
        raise ValueError(
            f"show {show.name} outlasts its mode, so it needs an end: loops=0 (once), say, and "
            "no step that holds"
        )
    if play.speed <= 0:
        raise ValueError(f"show {show.name}: speed must be above 0, got {play.speed}")
