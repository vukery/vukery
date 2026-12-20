"""Scoring tables: what a mode scores, written as data on the mode class.

The Python equivalent of MPF's ``variable_player``::

    class Base(Mode):
        scoring = {
            "s_target": 1000,                                   # a switch
            "sw_pops": 100,                                      # a switch tag event
            "ramp_made": 2500,                                   # any event
            "s_spinner": lambda mode: 50 * mode.player.spins_lit,
            "s_hole": Score(5000, does_block=True),                   # MPF's |block
            "s_lane": Award(lanes=1),                            # another player variable
            "s_bumper": (Score(1000, does_block=True), Award(mb_score=1000)),   # several at once
        }

A value is points (an ``int``), a function of the mode that returns points,
a ``Score`` or an ``Award``, or a tuple of them (MPF's several variables for
one event). Points pass through every running mode's
``adjust_score()`` (multipliers and the like). ``Award`` variables don't.

Blocking is per variable, as in MPF: ``Score(..., does_block=True)`` stops
lower-priority modes from scoring that switch or event, but their other
handlers (sounds, lights) still run, and their ``Award`` entries for other
variables still count.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from vukery.core.modes import Mode

Amount = int | Callable[["Mode"], int]
Condition = bool | Callable[["Mode"], bool]


def facility(variable: str) -> str:
    """The blocking facility for scoring one player variable."""
    return f"score:{variable}"


@dataclass(frozen=True)
class Score:
    """Points for the player's ``score``. ``does_block``: stop lower-priority modes scoring this
    too."""

    points: Amount
    does_block: Condition = False


class Award:
    """Add to other player variables: ``Award(lanes=1)``, ``Award(ramps=1, does_block=True)``."""

    def __init__(self, does_block: Condition = False, **variables: Amount):
        if not variables:
            raise ValueError("Award needs at least one variable, e.g. Award(lanes=1)")
        if "score" in variables:
            raise ValueError("Use Score(...) (or a plain number) for the score")
        self.variables = variables
        self.does_block = does_block

    def __repr__(self) -> str:
        variables = ", ".join(f"{k}={v!r}" for k, v in self.variables.items())

        return f"Award({variables}, does_block={self.does_block!r})"


Single = int | Callable[["Mode"], int] | Score | Award
Entry = Single | tuple[Single, ...]


def resolve(value: Any, mode: Mode) -> Any:
    """A number or condition from a table entry: call it with the mode if it's a function."""
    return value(mode) if callable(value) else value


def entries(value: Entry) -> list[tuple[str, Amount, Condition]]:
    """(variable, amount, block) for each variable an entry changes."""
    match value:
        case Score(points=points, does_block=block):
            return [("score", points, block)]
        case Award():
            return [(name, amount, value.does_block) for name, amount in value.variables.items()]
        case tuple():
            return [entry for single in value for entry in entries(single)]
        case bool():
            raise TypeError(f"Not a scoring value: {value!r}")
        case int():
            return [("score", value, False)]
        case _ if callable(value):
            return [("score", value, False)]
        case _:
            raise TypeError(
                f"Not a scoring value: {value!r} "
                "(use points, a function, Score(...), Award(...) or a tuple of them)"
            )
