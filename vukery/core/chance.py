"""``machine.random``: the machine's one source of chance, so a spec can say what it picks.

Game code picks with it instead of Python's ``random`` module (mystery awards,
a randomly lit lane, the match number)::

    award = self.machine.random.choice(["points", "extra_ball", "light_lock"])
    if self.machine.random.chance(25):      # a 25% chance
        ...

It's a ``random.Random``, so everything ``random`` has is there. A spec fixes
what comes next with ``game.random(...)`` (see ``vukery.testing``): the next
``chance``, ``choice``, ``randint`` and ``random`` calls return those values, in
order (``sample`` and ``shuffle`` are one ``choice`` an item), and a value a call
couldn't return (a choice that isn't offered) fails the spec at that call.

Specs record the picks they leave to chance (``LEFT_TO_CHANCE``), and ``vuk you`` can make
every pick at one line give one outcome (``OUTCOMES``), to find the one a flaky spec fails on.

A machine records each pick of a game it plays (``recorder``), and ``vuk over`` makes the
same picks again (``replaying``): at the same place in the code, or, once a fix has moved that
line, at the next pick of its kind in the same file. A place is written relative to the game's
folder (``modes/pit/mode.py:42``) or to vukery's (``vukery/modes/match.py:108``).
"""

import inspect
import random
from collections import deque
from collections.abc import Callable, Iterable, MutableSequence, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, TypeVar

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
VUKERY = Path(__file__).resolve().parents[1]     # vukery's package: its places start vukery/


class PickRecorder(Protocol):
    def __call__(self, where: str, call: str, outcomes: tuple[Any, ...], got: Any) -> None: ...


def place(where: str, home: Path | None) -> str:
    """``/home/vukery/game/modes/pit/mode.py:42`` as ``modes/pit/mode.py:42``: the same on the
    machine and on a laptop."""
    path, _, line = where.rpartition(":")
    file = Path(path)
    if home is not None and file.is_relative_to(home):
        return f"{file.relative_to(home)}:{line}"
    if file.is_relative_to(VUKERY):
        return f"vukery/{file.relative_to(VUKERY)}:{line}"
    return where


def _kind(call: str) -> str:
    """``choice of 3`` and ``choice(['a', 'b'])`` are both a ``choice``."""
    return call.split("(")[0].split(" ")[0]


class ReplayedPicks:
    """A recording's picks, to make again in a replay."""

    def __init__(self, picks: list[dict[str, Any]]):
        self._at: dict[str, deque[dict[str, Any]]] = {}
        for pick in picks:
            self._at.setdefault(pick["where"], deque()).append(pick)
        self.unrecorded: list[str] = []    # picks the replay made that the recording hasn't

    def take(self, where: str, call: str, outcomes: tuple[Any, ...]) -> tuple[bool, Any]:
        """The recorded pick for this one: (True, what it got), or (False, None) if there's
        none, or it can't be made here (a choice of fewer things)."""
        kind = _kind(call)
        queue = self._queue(where, kind)
        if queue is None:
            self.unrecorded.append(where)
            return False, None

        made = _made(kind, queue.popleft(), outcomes)
        if not made[0]:
            self.unrecorded.append(where)
        return made

    def _queue(self, where: str, kind: str) -> deque[dict[str, Any]] | None:
        """The picks recorded here, of this kind: or where the code that made them has moved."""
        queue = self._at.get(where)
        if not queue or _kind(queue[0]["pick"]) != kind:
            return self._moved(where, kind)
        return queue

    @property
    def left(self) -> list[str]:
        """Recorded picks the replay didn't make."""
        return [where for where, queue in self._at.items() for _ in queue]

    def _moved(self, where: str, kind: str) -> deque[dict[str, Any]] | None:
        """The next pick of this kind in the same file: a fix moved the line."""
        file = where.rpartition(":")[0]
        for other, queue in self._at.items():
            if queue and other.rpartition(":")[0] == file and _kind(queue[0]["pick"]) == kind:
                return queue
        return None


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


def _counted[U](population: Sequence[U], counts: Iterable[int]) -> list[U]:
    """Each one as many times as its count, as ``random.sample``'s ``counts`` says."""
    return [item for item, count in zip(population, counts, strict=True) for _ in range(count)]


class _Several(random.Random):
    """Picks of several: each item a ``choice``, as the machine makes it (fixed, recorded,
    replayed)."""

    def sample(
        self,
        population: Sequence[T],
        k: int,
        *,
        counts: Iterable[int] | None = None,
    ) -> list[T]:
        """``k`` of them, each a ``choice`` of what's left: a spec fixes them as it fixes choices
        (``game.random("b", "a")``), and a recording replays them."""
        left = list(population) if counts is None else _counted(population, counts)
        if not 0 <= k <= len(left):
            raise ValueError(f"sample: {k} of {len(left)}")
        picked: list[T] = []
        for _ in range(k):
            picked.append(one := self.choice(left))
            left.remove(one)
        return picked

    def shuffle(self, x: MutableSequence[Any]) -> None:
        """Put them in a new order, in place: one ``choice`` after another, as ``sample`` does."""
        x[:] = self.sample(x, len(x))


class MachineRandom(_Several):
    def __init__(self, seed: int | None = None) -> None:
        super().__init__(seed)
        self._forced: deque[Any] = deque()
        self._picking = False         # inside a pick: Python's choice calls random() itself
        self.home: Path | None = None                 # the game's folder: places start there
        self.recorder: PickRecorder | None = None     # told of each pick (a game being recorded)
        self.replaying: ReplayedPicks | None = None   # a recording's picks, made again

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
        if self._picking or not self._is_watched():
            return pick()

        where = _caller()
        if (hunted := _hunted(where, call, outcomes)) is not None:
            return hunted[0]

        here = place(where, self.home)
        got = self._replayed_or_picked(here, call, outcomes, pick)
        if self.recorder is not None:
            self.recorder(here, call, outcomes, got)
        return got

    def _is_watched(self) -> bool:
        """Whether anything wants to know where picks are made: a hunt, a recording, a replay."""
        is_hunted = LEFT_TO_CHANCE is not None or bool(OUTCOMES)
        return is_hunted or self.recorder is not None or self.replaying is not None

    def _replayed_or_picked(
        self,
        here: str,
        call: str,
        outcomes: tuple[Any, ...],
        pick: Callable[[], Any],
    ) -> Any:
        """What the replay recorded here, or a pick made now."""
        if self.replaying is not None:
            replayed, got = self.replaying.take(here, call, outcomes)
            if replayed:
                return got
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


def _made(kind: str, recorded: dict[str, Any], outcomes: tuple[Any, ...]) -> tuple[bool, Any]:
    """A recorded pick, made again: (True, what it got), or (False, None) if it can't be here."""
    match kind, recorded:
        case "choice", {"index": int() as index} if index < len(outcomes):
            return True, outcomes[index]
        case ("chance", {"got": bool() as got}) | ("random", {"got": float() as got}):
            return True, got
        case "randint", {"got": int() as got} if min(outcomes) <= got <= max(outcomes):
            return True, got
        case _:
            return False, None


def _hunted(where: str, call: str, outcomes: tuple[Any, ...]) -> tuple[Any] | None:
    """For ``vuk you``'s hunt: the pick noted, and (in a tuple) the outcome it says, if any."""
    if LEFT_TO_CHANCE is not None and len(outcomes) > 1:     # a choice of one isn't chance
        LEFT_TO_CHANCE.append(Pick(where, call, outcomes))
    if where in OUTCOMES:
        return (OUTCOMES[where],)
    return None
