"""A mystery: one of its prizes, by chance, each with its event and what it plays and shows.

Declared on a mode, like a bank or its music::

    from vukery import Award, Mode, Mystery, Prize, Score, on

    class MysteryHole(Mode):
        mystery = Mystery(
            Prize(Award(extra_balls=1), "mystery_extra_ball", show=sound("extra_ball")),
            Prize(Score(50_000), "mystery_big_points", scene=big_points),
            Prize(None, "mystery_light_lock", weight=2),
        )

        @on.switch("s_mystery_hole")
        def collect(self):
            self.mystery.spin()

**A prize** is what it adds to the player (``Score``, ``Award``, points, a function of the mode, a
tuple of them, as in a mode's ``scoring``; ``None``: nothing), its event, and what plays and shows
when it's the one: a ``show`` (``sound("ding")``, say) and a ``scene`` (shown for
``PRIZE_SECONDS``). A plain tuple works too: ``(Score(5000), "mystery_small_points",
sound("ding"))``. Its ``weight`` is how many tickets it has in the draw (1 each by default).
``can_award``, a function of the mode, says when it can't be given (an extra ball when one's already
lit): landing on it gives the next prize that can, in the order they're listed. Its event does the
rest: the lock mode lights the lock on ``mystery_light_lock``.

**``spin()``** spins for ``spins_for`` seconds (5), then lands: nothing's awarded until then. It
spins like a slot machine's reel, fast at first and slowing to a stop: the prizes' scenes turn past,
each sliding in from the right and pushing out the one before (the word MYSTERY, in the game's font,
for those with none), and ``show`` plays as each arrives: by default ``sound("mystery_tick")``,
vukery's own tick unless the game has a sound by that name. ``slows`` is how: ``"late"`` (fast for a
couple of seconds, then it brakes), ``"evenly"``, ``"early"``, or a function of how far through its
spin it is (0 to 1) giving how far it has slowed (0 to 1). A ``scene`` of its own shows instead;
``None`` for either leaves it out. When it lands, the prize's scene (or MYSTERY) slides in and stays
up for ``PRIZE_SECONDS``, the prize is paid, its show plays as its scene arrives, and its event is
posted. ``spins_for=0`` lands at once, with nothing to spin. ``is_repeatable=False``: never the same
prize twice in a row (landing on the last one gives the next), unless it's the only one it can give.

Events: ``<name>_spinning`` as it starts spinning, the prize's own, then ``<name>_awarded``
(``prize``: its event). A spec fixes the prize by its event: ``game.random("mystery_big_points")``.
"""

from collections.abc import Callable
from dataclasses import KW_ONLY, dataclass
from typing import TYPE_CHECKING, Any

from vukery import shows
from vukery.core.groups import Part
from vukery.core.scoring import Entry, entries, resolve
from vukery.media.scenes import Scene, SceneFunction, Text, scene_name

if TYPE_CHECKING:
    from vukery.core.modes import Mode

TICK = "mystery_tick"         # vukery's own (vukery/assets/sounds/); the game's, if it has one
PRIZE_SECONDS = 3.0           # how long a prize's scene stays up
SPINS_FOR = 5.0
# seconds between ticks, at first and by the end: the wheel slows evenly, as it spins. Each
# tick is a scene arriving, after sliding in for half its turn
TURNS = (0.03, 1.0)            # as fast as a scene can slide in, at 60 frames a second
# how far it has slowed (0 to 1), for how far through its spin it is (0 to 1)
SLOWS: dict[str, Callable[[float], float]] = {
    "late": lambda done: done**3,               # fast for a couple of seconds, then it brakes
    "evenly": lambda done: done,
    "early": lambda done: 1 - (1 - done) ** 3,  # it brakes at once, then crawls to a stop
}
SLIDE = 0.3                   # seconds the prize's scene takes to slide in
DEFAULT = object()            # the prizes' scenes, in a reel (or the word MYSTERY)
TICKING = object()            # vukery's tick, or the game's sound by its name


@dataclass(frozen=True)
class Prize:
    """One prize of a ``Mystery``: what it awards, the event it posts, its show and scene, its
    weight, and whether it can be awarded now (``can_award(mode)``)."""
    award: Entry | None
    event: str
    show: Any = None                   # a sound's name, as in 0.3.1, is that sound
    scene: SceneFunction | str | None = None
    weight: int = 1
    can_award: Callable[[Any], bool] | None = None
    _: KW_ONLY
    sound: str | None = None           # 0.3.1's name, which 0.4 drops: show=sound(...)

    def __post_init__(self) -> None:
        played = self.sound or self.show
        if isinstance(played, str):
            object.__setattr__(self, "show", shows.sound(played))


def _ticking(sound: Any) -> Any:
    """0.3.1's ``sound``: vukery's tick by its name, another sound, or none."""
    match sound:
        case str() if sound != TICK:
            return shows.sound(sound)
        case str():
            return TICKING
        case _:
            return None


class Mystery(Part["SpinningMystery"]):
    """Prizes by chance, with weights: ``self.<name>.spin()`` picks one, spinning a reel of their
    scenes first (``spins_for`` seconds)."""
    def __init__(  # smells fine: a game's words for a mystery, each by name
        self,
        *prizes: Prize | tuple[Any, ...],
        spins_for: float = SPINS_FOR,
        show: Any = TICKING,
        scene: SceneFunction | str | None | object = DEFAULT,
        is_repeatable: bool = True,
        slows: str | Callable[[float], float] = "late",
        name: str = "",
        sound: str | None | object = TICKING,  # 0.3.1's name, which 0.4 drops: show=sound(...)
    ):
        if not prizes:
            raise ValueError("A mystery needs at least one prize: Mystery(Prize(...), ...)")
        self.slows = _slowing(slows)
        self.prizes = tuple(p if isinstance(p, Prize) else Prize(*p) for p in prizes)
        self.spins_for, self.is_repeatable = spins_for, is_repeatable
        show = _ticking(sound) if sound is not TICKING else show
        self.show = shows.sound(TICK) if show is TICKING else show
        self.is_ticking = show is TICKING
        self.scene, self.name = scene, name
        self._spinning_scene: SceneFunction | None = None

    def bind(self, mode: Mode) -> SpinningMystery:
        return SpinningMystery(self, mode)

    def scenes(self) -> tuple[SceneFunction, ...]:
        """The scene functions it shows, for its mode to define."""
        spinning = self.spinning_scenes() if self.spins_for > 0 else []
        shown = [*spinning, *(self.landing_scene(prize) for prize in self.prizes)]
        return tuple(dict.fromkeys(function for function in shown if callable(function)))

    def sounds(self) -> tuple[str, ...]:
        return (TICK,) if self.is_ticking and self.spins_for > 0 else ()

    def spinning_scenes(self) -> list[SceneFunction | str]:
        """What turns as it spins: its scene, or by default its prizes' (the word MYSTERY for
        those with none)."""
        if self.scene is None:
            return []
        if self.scene is not DEFAULT:
            return [self.scene]  # type: ignore[list-item]
        return list(dict.fromkeys(self._shown_for(prize) for prize in self.prizes))

    def landing_scene(self, prize: Prize) -> SceneFunction | str | None:
        """What it lands on for ``prize``: its scene, or, spun by default, the word MYSTERY."""
        if self.scene is DEFAULT and self.spins_for > 0:
            return self._shown_for(prize)
        return prize.scene

    def _shown_for(self, prize: Prize) -> SceneFunction | str:
        return prize.scene if prize.scene is not None else self._word()

    def _word(self) -> SceneFunction:
        if self._spinning_scene is None:
            self._spinning_scene = _word(f"{self.name}_mystery", "MYSTERY")
        return self._spinning_scene


def _word(name: str, word: str) -> SceneFunction:
    """A scene of one word, big, in the game's font."""

    def spinning() -> Scene:
        return Scene(Text(word, size=0.3))

    setattr(spinning, "scene_name", name)  # noqa: B010
    return spinning


class SpinningMystery:
    """A mystery, on its running mode."""

    def __init__(self, mystery: Mystery, mode: Mode):
        self.mystery, self.mode, self.name = mystery, mode, mystery.name
        self.is_spinning = False
        self.last: str | None = None
        turns = _Slowing(mode, f"{mystery.name}_turns", TURNS, mystery.slows)
        self.reel = _Reel(turns, self._tick)

    def __repr__(self) -> str:
        return f"<Mystery {self.name}{' (spinning)' if self.is_spinning else ''}>"

    def start(self) -> None:
        self.is_spinning = False

    def stop(self) -> None:
        self.is_spinning = False       # the mode's delays, scenes and sounds end with it

    def spin(self) -> None:
        """Spin, then land on a prize; a spin already going goes on as it was."""
        if self.is_spinning:
            return
        if self.mystery.spins_for <= 0:
            self._land()
            return

        self.is_spinning = True
        self._show_spinning()
        self.mode.post(f"{self.name}_spinning")
        self.mode.delay(f"{self.name}_spin", self.mystery.spins_for, self._land)

    def draw(self) -> list[Prize]:
        """Its tickets: each prize, once for each of its weight."""
        return [prize for prize in self.mystery.prizes for _ in range(prize.weight)]

    def given_for(self, prize: Prize) -> Prize | None:
        """What it gives when it lands on ``prize``: that one, or the next it can give, in the
        order they're listed (and round again). The last one again only if it's all it can."""
        return self._next(prize, self._can_give) or self._next(prize, self._can_award)

    def _next(self, prize: Prize, can: Callable[[Prize], bool]) -> Prize | None:
        prizes = self.mystery.prizes
        start = prizes.index(prize)
        after = [prizes[(start + offset) % len(prizes)] for offset in range(len(prizes))]
        return next((each for each in after if can(each)), None)

    def _can_give(self, prize: Prize) -> bool:
        return self._can_award(prize) and (self.mystery.is_repeatable or prize.event != self.last)

    def _can_award(self, prize: Prize) -> bool:
        return prize.can_award is None or bool(prize.can_award(self.mode))

    def _show_spinning(self) -> None:
        self.reel.turn(self.mystery.spinning_scenes(), self.mystery.spins_for)

    def _tick(self) -> None:
        if self.mystery.show is not None:
            self.mode.play_show(self.mystery.show, key=f"{self.name}_tick")

    def _land(self) -> None:
        prize = self.given_for(self._pick())
        arrives_in = self._end_spin(self.mystery.landing_scene(prize) if prize else None)
        if prize is None:
            self.mode.warning_log("%s: no prize can be awarded now", self.name)
            return

        self.last = prize.event
        _pay(self.mode, prize, arrives_in, self.name)
        self.mode.post(prize.event)
        self.mode.post(f"{self.name}_awarded", prize=prize.event)

    def _pick(self) -> Prize:
        tickets = self.draw()
        event = self.mode.machine.random.choice([prize.event for prize in tickets])
        return next(prize for prize in tickets if prize.event == event)

    def _end_spin(self, scene: SceneFunction | str | None) -> float:
        """The prize's scene slides in, in place of the reel (with no spin, it's shown): the
        seconds until it's there."""
        if self.is_spinning:
            self.is_spinning = False
            return self.reel.stop(scene)

        if scene is not None:
            self.mode.show_scene(scene, seconds=PRIZE_SECONDS)
        return 0.0


def _slowing(slows: str | Callable[[float], float]) -> Callable[[float], float]:
    if callable(slows):
        return slows
    if slows not in SLOWS:
        raise ValueError(f"A mystery slows {', '.join(map(repr, SLOWS))}, or as a function does")
    return SLOWS[slows]


class _Slowing:
    """A step, again and again until it's stopped: the fastest apart at first, slowing (as
    ``slows`` says) to the slowest apart over the seconds it's given."""

    def __init__(
        self,
        mode: Mode,
        name: str,
        gaps: tuple[float, float],
        slows: Callable[[float], float],
    ):
        self.mode, self.name, self.gaps, self.slows = mode, name, gaps, slows
        self.started, self.seconds = 0.0, 1.0
        self.step: Callable[[], Any] = lambda: None

    def start(self, seconds: float, step: Callable[[], Any]) -> None:
        self.started, self.seconds, self.step = self.mode.machine.clock.now(), seconds, step
        self._fire()

    def stop(self) -> None:
        self.mode.cancel_delay(self.name)

    def gap(self) -> float:
        """How far apart the steps are now."""
        done = min(1.0, (self.mode.machine.clock.now() - self.started) / self.seconds)
        fastest, slowest = self.gaps
        return fastest + (slowest - fastest) * self.slows(done)

    def _fire(self) -> None:
        self.step()
        self.mode.delay(self.name, self.gap(), self._fire)


class _Reel:
    """Scenes sliding in from the right in turn, each pushing out the one before and ticking as
    it arrives, slowing as it goes, until it stops on the prize's (or the last slides out)."""

    def __init__(self, turns: _Slowing, tick: Callable[[], Any]):
        self.turns, self.mode, self.tick = turns, turns.mode, tick
        self.scenes: list[SceneFunction | str] = []
        self.shown: SceneFunction | str | None = None
        self.count = 0

    def turn(self, scenes: list[SceneFunction | str], seconds: float) -> None:
        self.scenes, self.count, self.shown = scenes, 0, None
        self.turns.start(seconds, self._next)

    def stop(self, scene: SceneFunction | str | None) -> float:
        """Stop on ``scene``, sliding in; the seconds until it's there."""
        self.turns.stop()
        self.mode.cancel_delay(self._ticking)
        arrives_in = 0.0
        if scene is not None:
            self._slide_in(scene, SLIDE, PRIZE_SECONDS)
            arrives_in = SLIDE
        elif self.shown is not None:
            self.mode.remove_scene(self.shown, exits="left")
        self.shown = None
        return arrives_in

    @property
    def _ticking(self) -> str:
        return f"{self.turns.name}_tick"

    def _next(self) -> None:
        """The next scene slides in for half the turn, and ticks as it arrives."""
        self.count += 1
        slide = self.turns.gap() / 2 if self._moves() else 0.0
        if slide:
            self._slide_in(self.scenes[(self.count - 1) % len(self.scenes)], slide)
        self.mode.delay(self._ticking, slide, self.tick)

    def _moves(self) -> bool:
        """Whether a scene slides in this turn: every turn, or only the first with one scene."""
        return len(self.scenes) > 1 or (len(self.scenes) == 1 and self.count == 1)

    def _slide_in(
        self,
        scene: SceneFunction | str,
        slide: float,
        seconds: float | None = None,
    ) -> None:
        """In from the right, pushing out what's there; the one before goes, underneath."""
        before, self.shown = self.shown, scene
        self.mode.show_scene(scene, seconds=seconds, enters="right", enter_seconds=slide)
        if before is not None and scene_name(before) != scene_name(scene):
            self.mode.remove_scene(before)


def _pay(mode: Mode, prize: Prize, arrives_in: float, name: str) -> None:
    """What the prize adds, then its show, as its scene arrives."""
    if prize.award is not None:
        _add(mode, prize.award, prize.event)

    if prize.show is not None:
        key = f"{name}_prize"
        mode.delay(key, arrives_in, lambda: mode.play_show(prize.show, key=key))


def _add(mode: Mode, award: Entry, source: str) -> None:
    """As a scoring table does: points through the score's adjusters, the rest added."""
    player = mode.player
    for variable, amount, _ in entries(award):
        points = resolve(amount, mode)
        if variable == "score":
            mode.score(points, source)
        elif player is not None:
            player.put(variable, player.get(variable, 0) + points)
