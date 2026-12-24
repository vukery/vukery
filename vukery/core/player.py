"""Players and their variables.

Setting a player variable posts ``player_<name>`` with ``value``,
``prev_value``, ``change`` and ``player_num``, as in MPF, so scenes, sounds
and other modes can react to it.

A variable is declared in the ``player_vars`` of the mode it belongs to, with
its starting value. Any other name is refused, so a misspelled one is an error
and not a new variable.
"""

from difflib import get_close_matches
from typing import Any

from vukery.core.events import EventManager

STANDARD_VARS = {"score": 0, "ball": 0, "extra_balls": 0}


class Player:
    """One player in a game. Variables are plain attributes: ``player.score += 100``."""

    def __init__(self, events: EventManager, number: int, initial: dict[str, Any] | None = None):
        object.__setattr__(self, "_events", events)
        object.__setattr__(self, "number", number)
        object.__setattr__(self, "_vars", {**STANDARD_VARS, **(initial or {})})

    def __getattr__(self, name: str) -> Any:
        vars_: dict[str, Any] = object.__getattribute__(self, "_vars")
        if name in vars_:
            return vars_[name]
        raise AttributeError(self._unknown(name))

    def __setattr__(self, name: str, value: Any) -> None:
        if name not in self._vars:
            raise AttributeError(self._unknown(name))
        self.put(name, value)

    def _unknown(self, name: str) -> str:
        close = get_close_matches(name, list(self.vars), n=1)
        hint = f"did you mean {close[0]!r}?" if close else "is it misspelled?"
        return (
            f"There's no player variable {name!r}: {hint} A new one goes in its mode's "
            f"player_vars, with its starting value: player_vars = {{{name!r}: 0}}"
        )

    def put(self, name: str, value: Any) -> None:
        """Set a variable by name, declared or not: for what vukery keeps itself (a bank's lit
        switches, a ladder's step, the variables an ``Award`` names)."""
        vars_: dict[str, Any] = self._vars
        previous = vars_.get(name)
        vars_[name] = value
        if previous == value:
            return
        self._events.post(
            f"player_{name}",
            value=value,
            prev_value=previous,
            change=_change(previous, value),
            player_num=self.number,
        )

    def get(self, name: str, default: Any = None) -> Any:
        return self._vars.get(name, default)

    @property
    def vars(self) -> dict[str, Any]:
        """A copy of every variable."""
        return dict(self._vars)

    def __repr__(self) -> str:
        return f"<Player {self.number} score={self._vars.get('score')}>"


def _change(previous: Any, value: Any) -> Any:
    """How much a number changed by, as MPF posts it; True for anything else."""
    match previous, value:
        case int() | float(), int() | float() if not isinstance(value, bool):
            return value - previous
        case _:
            return True
