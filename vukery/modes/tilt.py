"""Tilt: warnings from the plumb bob, then a tilted ball, as MPF's ``tilt`` mode.

An optional built-in mode: list ``tilt`` in ``modes:``. It runs all the time,
even between games, so a slam tilt is always caught.

- A switch tagged ``tilt_warning`` (the plumb bob) gives the player a warning,
  unless it closes again within ``multiple_hit_window`` (one nudge can close
  it several times). The game posts ``tilt_warning_1``, ``tilt_warning_2``…
- The warning that reaches ``warnings_to_tilt`` (an operator setting the mode
  adds, the class's ``warnings_to_tilt`` by default), or a switch tagged
  ``tilt``, tilts the ball: ``tilt`` is posted, the ball ends (its modes stop,
  the flippers and slingshots go dead), and ``ball_ending`` is held until
  every ball in play has drained and the bob has been still for
  ``settle_time``. Then ``tilt_clear`` is posted and the next ball starts.
- A switch tagged ``slam_tilt`` tilts too, and the game ends after that ball
  (no extra balls).
- Warnings go back to zero on ``reset_warnings_events`` (each ball's end).

A game changes it with a subclass (``modes/tilt/mode.py``): the settings
below, with MPF's names (times in seconds), its ``look``, and its steps
(``warning``, ``tilt``, ``clear``…).
"""

from dataclasses import KW_ONLY, dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from vukery import shows
from vukery.core.variables import Setting
from vukery.media.scenes import Scene, SceneFunction, Text, scene
from vukery.modes.built_in import BuiltIn

if TYPE_CHECKING:
    from vukery.core.player import Player


@scene
def tilt_warning() -> Scene:
    return Scene(Text("WARNING", size=0.25, color="ffcc00"))


@scene
def tilt_danger() -> Scene:
    return Scene(
        Text("WARNING", y=0.65, size=0.2, color="ff6600"),
        Text("WARNING", y=0.35, size=0.2, color="ff6600"),
    )


@scene
def tilted() -> Scene:
    tilt = Text("TILT", size=0.35, color="ff0000")

    return Scene(tilt.blinks(every=0.5, will_fade=True))


@dataclass(frozen=True)
class Moment:
    """What the display (and speakers, and lights) do at a moment: a scene, for some seconds or
    until it's over, and a show (``sound("tilt1")``, say)."""

    scene: SceneFunction | None = None
    # MPF: the slide's expire. None: until the tilt clears (or the next moment)
    seconds: float | None = None
    show: Any = None                   # a sound's name, as in 0.3.1, is that sound
    _: KW_ONLY
    sound: str | None = None           # 0.3.1's name, which 0.4 drops: show=sound(...)

    def __post_init__(self) -> None:
        played = self.sound or self.show
        if isinstance(played, str):
            object.__setattr__(self, "show", shows.sound(played))


class _Tilting(BuiltIn, built_in=True):
    """Tilting a ball, collecting its balls and clearing it once the bob is still, and how a
    warning or the tilt looks."""

    settle_time: ClassVar[float]
    look: ClassVar[Any]
    _while_tilted: list[Any]
    _last_bob: float | None
    _balls_to_collect: int
    _ball_ending: Any
    _showing: SceneFunction | None

    def tilt(self, **_: Any) -> None:
        """Step: tilt the ball: it ends, and the next one waits until the balls are in and the bob
        is still."""
        game = self.machine.game
        if not game or game.is_tilted or game.is_ending:
            return
        game.is_tilted = True
        self._balls_to_collect = game.balls_in_play
        self.info_log("Tilt. Balls to collect: %s", self._balls_to_collect)
        self.post("tilt")
        self.show(self.look.tilt)
        self._collect_balls()
        game.end_ball()

    def _collect_balls(self) -> None:
        """Hold the ball's end, and count the balls into the drains."""
        events = self.machine.events
        self._while_tilted = [
            events.add_handler("ball_ending", self._hold_ball_ending, priority=-2)
        ]
        for device in self.machine.ball_devices.values():
            if "drain" in device.config.tags:
                self._while_tilted.append(
                    events.add_handler(f"balldevice_{device.name}_ball_enter", self._drained)
                )

    def slam_tilt(self, **_: Any) -> None:
        """Step: the slam tilt switch: the game is over."""
        self.post("slam_tilt")
        game = self.machine.game
        if not game:
            return
        game.is_slam_tilted = True
        self.tilt()

    def _drained(self, unclaimed_balls: int = 1, **_: Any) -> None:
        self._balls_to_collect -= unclaimed_balls
        if self._balls_to_collect <= 0:
            self.clear()

    def _hold_ball_ending(self, queue: Any, **_: Any) -> None:
        self._ball_ending = queue
        queue.wait()
        if self._balls_to_collect <= 0:
            self.clear()

    def clear(self) -> None:
        """Step: once the balls are in: wait for the bob to settle, then clear the tilt."""
        remaining = self._settle_remaining()
        if remaining > 0:
            self.delay("settle", remaining, self.clear)
            return
        game = self.machine.game
        if game:
            game.is_tilted = False
        self.post("tilt_clear")
        self.hide()
        self._release()

    def _release(self) -> None:
        """The balls are in: the ball can end."""
        self.machine.events.remove_handlers(self._while_tilted)
        self._while_tilted = []
        if self._ball_ending is not None:
            queue, self._ball_ending = self._ball_ending, None
            queue.clear()

    def _settle_remaining(self) -> float:
        if self._last_bob is None:
            return 0.0
        return max(self._last_bob + self.settle_time - self.machine.clock.now(), 0.0)

    # --- the look

    def show(self, moment: Moment) -> None:
        """Step: a warning's or the tilt's look: its show, and its scene."""
        self.hide()
        if moment.show is not None:
            self.play_show(moment.show, key="moment")
        if moment.scene is not None:
            self.show_scene(moment.scene)
            self._showing = moment.scene
            if moment.seconds is not None:
                self.delay("scene", moment.seconds, self.hide)

    def hide(self) -> None:
        """Step: the scene it's showing goes."""
        self.cancel_delay("scene")
        if self._showing is not None:
            self.remove_scene(self._showing)
            self._showing = None


class Tilt(_Tilting, built_in=True):
    """The plumb bob's warnings, a tilted ball, and a slam tilt (see the module's docstring)."""
    is_optional = True
    priority = 1_000_000               # as MPF's: its scenes cover everything
    start_on = "reset_complete"
    is_game = False

    @dataclass(frozen=True)
    class Look:
        """How it looks: its warnings in turn (the last repeats), and the tilt."""

        # in turn; the last repeats
        warnings: tuple[Moment, ...] = (Moment(tilt_warning, 1.0), Moment(tilt_danger, 2.0))
        tilt: Moment = Moment(tilted)

    warnings_to_tilt: ClassVar[int] = 3
    """The operator setting's default: how many warnings tilt the ball."""
    multiple_hit_window: ClassVar[float] = 0.3
    """Seconds a swinging bob counts as one warning."""
    settle_time: ClassVar[float] = 5.0
    """Seconds the bob has to be still, after a tilt, before ``tilt_clear``."""
    reset_warnings_events: ClassVar[tuple[str, ...]] = ("ball_will_end",)
    """The events that put the warnings back to none."""
    warning_switch_tag: ClassVar[str] = "tilt_warning"
    """The switches tagged with this warn."""
    switch_tag: ClassVar[str] = "tilt"
    """The switches tagged with this tilt the ball at once."""
    slam_switch_tag: ClassVar[str] = "slam_tilt"
    """The switches tagged with this end the game."""
    warnings_player_var: ClassVar[str] = "tilt_warnings"
    """The player variable that counts the warnings."""
    look: ClassVar[Look] = Look()
    """The scenes of its warnings, in turn (the last repeats), and of a tilt."""

    def __init__(self, machine: Any):
        super().__init__(machine)
        # the operator's, starting from the class's warnings_to_tilt
        machine.settings.add(
            Setting(
                "warnings_to_tilt",
                "Warnings to tilt",
                30,
                {n: str(n) for n in sorted({1, 2, 3, 4, 5, self.warnings_to_tilt})},
                self.warnings_to_tilt,
                "warnings_to_tilt",
            )
        )
        self._handlers: list[Any] = []
        self._while_tilted: list[Any] = []
        self._last_warning: float | None = None       # when the last counted warning was
        # when the bob's switch last went active at all (for settling)
        self._last_bob: float | None = None
        self._balls_to_collect = 0
        self._ball_ending: Any = None                 # the held ball_ending queue
        self._showing: SceneFunction | None = None

    def scene_functions(self) -> tuple[SceneFunction, ...]:
        moments = (*self.look.warnings, self.look.tilt)
        return tuple(dict.fromkeys(m.scene for m in moments if m.scene is not None))

    # --- running all the time

    def mode_start(self, **_: Any) -> None:
        events = self.machine.events
        self._handlers = [
            events.add_handler(f"sw_{self.warning_switch_tag}", self.bob),
            events.add_handler(f"sw_{self.switch_tag}", self.tilt),
            events.add_handler(f"sw_{self.slam_switch_tag}", self.slam_tilt),
            *(
                events.add_handler(event, self.reset_warnings)
                for event in self.reset_warnings_events
            ),
        ]

    def mode_stop(self, **_: Any) -> None:
        self.machine.events.remove_handlers([*self._handlers, *self._while_tilted])
        self._handlers, self._while_tilted = [], []

    def warnings(self) -> int:
        """Decision: how many warnings tilt: the operator's ``warnings_to_tilt`` setting (the
        class's ``warnings_to_tilt`` by default)."""
        return int(self.machine.settings.get("warnings_to_tilt"))

    def is_playing(self) -> bool:
        """Decision: whether a warning counts now (a ball in play, not tilted)."""
        game = self.machine.game
        return bool(game and game.player and not game.is_ending and not game.is_tilted)

    def bob(self, **_: Any) -> None:
        """Step: the tilt bob hit: a warning, unless one came just now."""
        now = self.machine.clock.now()
        self._last_bob = now
        if self._last_warning is None or now >= self._last_warning + self.multiple_hit_window:
            self.warning()

    def warning(self, **_: Any) -> None:
        """Step: a tilt warning for the player: the one that reaches ``warnings_to_tilt``
        tilts."""
        self._last_bob = self.machine.clock.now()
        if not self.is_playing():
            return
        assert self.machine.game is not None and self.machine.game.player is not None
        self._last_warning = self.machine.clock.now()
        warnings = self._count_warning(self.machine.game.player)
        if warnings >= self.warnings():
            self.tilt()
            return
        self._warn(warnings)

    def _count_warning(self, player: Player) -> int:
        warnings = int(player.get(self.warnings_player_var, 0) or 0) + 1
        player.put(self.warnings_player_var, warnings)
        return warnings

    def _warn(self, warnings: int) -> None:
        """A warning that doesn't tilt: posted, and its moment shown."""
        self.info_log("Tilt warning %s of %s", warnings, self.warnings())
        self.post(
            "tilt_warning",
            warnings=warnings,
            warnings_remaining=self.warnings() - warnings,
        )
        self.post(f"tilt_warning_{warnings}")
        if self.look.warnings:
            self.show(self.look.warnings[min(warnings, len(self.look.warnings)) - 1])

    def reset_warnings(self, **_: Any) -> None:
        """Step: the player's warnings go back to 0."""
        game = self.machine.game
        if game and game.player and not game.is_ending:
            game.player.put(self.warnings_player_var, 0)

