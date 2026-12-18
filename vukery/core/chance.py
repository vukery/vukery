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

Specs record the picks they leave to chance (``LEFT_TO_CHANCE``), and ``vuk you`` can make
every pick at one line give one outcome (``OUTCOMES``), to find the one a flaky spec fails on.
"""

import inspect
import random
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar

if TYPE_CHECKING:
    from _typeshed import SupportsLenAndGetItem

T = TypeVar("T")


@dataclass(frozen=True)
class Pick:
    """A pick nothing fixed: where it was made (``/…/mode.py:55``), the call, and the outcomes
    worth trying (every option of a choice; a range's ends and middle)."""

    where: str
    call: str
    outcomes: tuple[Any, ...]


# set by the specs' plugin: the picks a spec leaves to chance are added here (None: not recorded)
LEFT_TO_CHANCE: list[Pick] | None = None
# set by vuk you's hunt for a flaky spec: every pick at this place gives this outcome
OUTCOMES: dict[str, Any] = {}
# where the game's pick is made from: neither here nor in Python's random (uniform, shuffle…)
INSIDE = {Path(__file__).resolve(), Path(random.__file__).resolve()}


def _caller() -> str:
    """Where the game asked for the pick: the first frame outside this file and ``random``."""
    frame = inspect.currentframe()
    while frame is not None and Path(frame.f_code.co_filename).resolve() in INSIDE:
        frame = frame.f_back
    if frame is None:
        return "?"
    return f"{Path(frame.f_code.co_filename).resolve()}:{frame.f_lineno}"


class ForcedPickError(AssertionError):
    """A spec fixed a value that the next pick can't return."""


class MachineRandom(random.Random):
    def __init__(self, seed: int | None = None) -> None:
        super().__init__(seed)
        self._forced: deque[Any] = deque()
        self._picking = False         # inside a pick: Python's choice calls random() itself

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
        return self._left(
            f"chance({percent})",
            (True, False),
            lambda: random.Random.random(self) * 100 < percent,
        )

    def choice(self, seq: SupportsLenAndGetItem[T]) -> T:
        if self._forced:
            offered = [seq[i] for i in range(len(seq))]
            return self._take(f"choice({offered!r})", lambda value: value in offered)
        offered = tuple(seq[i] for i in range(len(seq)))
        return self._left(
            f"choice of {len(offered)}",
            offered,
            lambda: random.Random.choice(self, seq),
        )

    def randint(self, a: int, b: int) -> int:
        if self._forced:
            return self._take(
                f"randint({a}, {b})",
                lambda value: (
                    isinstance(value, int) and not isinstance(value, bool) and a <= value <= b
                ),
            )
        ends = tuple(dict.fromkeys((a, (a + b) // 2, b)))
        return self._left(f"randint({a}, {b})", ends, lambda: random.Random.randint(self, a, b))

    def random(self) -> float:
        if self._forced:
            return self._take("random()", lambda value: isinstance(value, float) and 0 <= value < 1)
        return self._left("random()", (0.0, 0.5, 0.999), lambda: random.Random.random(self))

    def _left(self, call: str, outcomes: tuple[Any, ...], pick: Callable[[], Any]) -> Any:
        """A pick nothing fixed: recorded for the specs, and made as ``vuk you``'s hunt says."""
        if self._picking or (LEFT_TO_CHANCE is None and not OUTCOMES):
            return pick()

        where = _caller()
        if LEFT_TO_CHANCE is not None and len(outcomes) > 1:     # a choice of one isn't chance
            LEFT_TO_CHANCE.append(Pick(where, call, outcomes))
        if where in OUTCOMES:
            return OUTCOMES[where]

        self._picking = True
        try:
            return pick()
        finally:
            self._picking = False

    def _take(self, call: str, fits: Callable[[Any], bool]) -> Any:
        value = self._forced.popleft()
        if not fits(value):
            self._forced.clear()
            raise ForcedPickError(
                f"game.random fixed {value!r} as the next pick, but the next pick is {call}, "
                "which can't return it"
            )
        return value
