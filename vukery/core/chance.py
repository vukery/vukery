"""``machine.random``: the machine's one source of chance, so a spec can say what it picks.

Game code picks with it instead of Python's ``random`` module (mystery awards,
a randomly lit lane, the match number)::

    award = self.machine.random.choice(["points", "extra_ball", "light_lock"])
    if self.machine.random.chance(25):      # a 25% chance
        ...

It's a ``random.Random``, so everything ``random`` has is there. A spec fixes
what comes next with ``game.random(...)`` (see ``vukery.testing``): the next
``chance``, ``choice``, ``randint`` and ``random`` calls return those values, in
order, and a value a call couldn't return (a choice that isn't offered) fails
the spec at that call.
"""

import random
from collections import deque
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, TypeVar

if TYPE_CHECKING:
    from _typeshed import SupportsLenAndGetItem

T = TypeVar("T")


class ForcedPickError(AssertionError):
    """A spec fixed a value that the next pick can't return."""


class MachineRandom(random.Random):
    def __init__(self, seed: int | None = None) -> None:
        super().__init__(seed)
        self._forced: deque[Any] = deque()

    def force(self, *values: Any) -> None:
        """The next picks return these, in order (``game.random(...)`` in specs)."""
        self._forced.extend(values)

    @property
    def forced(self) -> list[Any]:
        """What's still fixed, not yet picked."""
        return list(self._forced)

    def chance(self, percent: float) -> bool:
        """True ``percent`` times in 100."""
        if self._forced:
            return self._take(f"chance({percent})", lambda value: isinstance(value, bool))
        return super().random() * 100 < percent

    def choice(self, seq: SupportsLenAndGetItem[T]) -> T:
        if self._forced:
            offered = [seq[i] for i in range(len(seq))]
            return self._take(f"choice({offered!r})", lambda value: value in offered)
        return super().choice(seq)

    def randint(self, a: int, b: int) -> int:
        if self._forced:
            return self._take(
                f"randint({a}, {b})",
                lambda value: (
                    isinstance(value, int) and not isinstance(value, bool) and a <= value <= b
                ),
            )
        return super().randint(a, b)

    def random(self) -> float:
        if self._forced:
            return self._take("random()", lambda value: isinstance(value, float) and 0 <= value < 1)
        return super().random()

    def _take(self, call: str, fits: Callable[[Any], bool]) -> Any:
        value = self._forced.popleft()
        if not fits(value):
            self._forced.clear()
            raise ForcedPickError(
                f"game.random fixed {value!r} as the next pick, but the next pick is {call}, "
                "which can't return it"
            )
        return value
