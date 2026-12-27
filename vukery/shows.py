"""Shows: lights, coils, events, sounds, scenes and other shows over time, written in Python.

A show is a function marked ``@show``, in ``shows.py`` next to its mode (the
twin of ``@scene`` in ``scenes.py``). It yields the steps, or returns them::

    from vukery.shows import HOLD, show, step

    LETTERS = ("l_grand1", "l_grand2", "l_grand3")

    @show
    def spell_grand(color):
        yield step(1, lights={"tag_lights_grand": "off"})
        for letter in LETTERS:
            yield step(0.2, lights={letter: color}, coils="c_chime1")
        yield step(HOLD)

The mode plays it, with what it takes, and stops it by the function::

    self.play_show(spell_grand("00e9ff"), speed=2)
    self.stop_show(spell_grand)

A picture is often clearer than a loop: ``frames`` makes the steps from a
grid, a row a moment and a column a light.

``lit``, ``unlit``, ``flash`` and ``sound`` are here for everyday use.
"""

import functools
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any, cast

from vukery.core.errors import ConfigError
from vukery.core.shows import OFF, LightChange, Show, Step

__all__ = ["HOLD", "flash", "frames", "lit", "show", "sound", "step", "unlit"]

HOLD = -1
"""A step's seconds that last until the show is stopped: ``step(HOLD)``."""

Coils = str | Sequence[str] | Mapping[str, str | int]


def step(  # smells fine: a show's steps, written by keyword in every game
    seconds: float = 1.0,
    lights: Mapping[str, str] | None = None,
    coils: Coils = (),
    events: str | Sequence[str] = (),
    fade: float = 0.0,
    sounds: str | Sequence[str] = (),
    scenes: Any = (),
    shows: Any = (),
) -> Step:
    """A moment: what it sets off, and how long until the next one.

    ``lights``: each light's (or light group's) color, ``"on"`` or ``"off"``. ``fade``: seconds
    they take to get there. ``coils``: one to pulse, several, or each with how many ms, or
    ``"enable"`` or ``"disable"``. ``sounds``: one to play, or several; each plays out, as a
    coil's pulse does. ``scenes``: one of the mode's scenes, or several, shown until the show
    stops. ``shows``: another show (a ``@show`` function, called if it takes something), or
    several, played until this one stops.
    """
    fade_ms = round(fade * 1000) if fade else None
    changes = [LightChange(name, color, fade_ms) for name, color in (lights or {}).items()]
    return Step(
        seconds,
        tuple(changes),
        _coils(coils),
        _several(events),
        sounds=_several(sounds),
        scenes=_several(scenes),
        shows=_several(shows),
    )


def _several(value: Any) -> tuple[Any, ...]:
    """One thing, or a list or tuple of them."""
    if isinstance(value, list | tuple):
        return tuple(cast(Sequence[Any], value))
    return (value,)


def _coils(coils: Coils) -> tuple[tuple[str, str | int], ...]:
    match coils:
        case str():
            return ((coils, "pulse"),)
        case Mapping():
            for coil, action in coils.items():
                if not isinstance(action, int) and action not in ("pulse", "enable", "disable"):
                    raise ConfigError(
                        f"A step's coil takes ms, pulse, enable or disable, not {action!r} ({coil})"
                    )
            return tuple(coils.items())
        case _:
            return tuple((coil, "pulse") for coil in coils)


def frames(
    rows: str,
    lights: str | Sequence[str],
    every: float = 0.1,
    colors: Mapping[str, str] | None = None,
) -> tuple[Step, ...]:
    """The steps in a grid: a row lasts ``every`` seconds, and has a column for each light.

    A letter is its color in ``colors``, ``.`` is off and ``-`` leaves the light alone. Spaces are
    ignored. ``lights`` is a light group, a light, or a list of them.
    """
    grid = {"every": every, "lights": lights, "colors": dict(colors or {}), "frames": rows}
    if not isinstance(lights, str):
        grid["lights"] = list(lights)
    return Show("frames", grid).steps()


def show[**P](function: Callable[P, Iterable[Step]]) -> Callable[P, Show]:
    """Mark a function as a show. Calling it makes the show, ready to play."""

    @functools.wraps(function)
    def make(*args: P.args, **kwargs: P.kwargs) -> Show:
        return Show.of(function.__name__, tuple(function(*args, **kwargs)))

    make._vukery_show = True  # type: ignore[attr-defined]
    return make


@show
def lit(lights: str, color: str = "on") -> Iterable[Step]:
    """A light or a group on, for as long as it plays (MPF: the ``on`` and ``led_color`` shows)."""
    yield step(HOLD, lights={lights: color})


@show
def unlit(lights: str) -> Iterable[Step]:
    """Off, over whatever's below it (MPF: the ``off`` show)."""
    yield step(HOLD, lights={lights: OFF})


@show
def flash(lights: str, color: str = "on", every: float = 0.25) -> Iterable[Step]:
    """On for ``every`` seconds, then off for as long (MPF: ``flash`` and ``flash_color``)."""
    yield step(every, lights={lights: color})
    yield step(every, lights={lights: OFF})


@show
def sound(name: str) -> Iterable[Step]:
    """A sound, once, as it starts: for a part's ``show`` that's only a sound."""
    yield step(HOLD, sounds=name)
