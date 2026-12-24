"""Ball search: when the playfield goes quiet with a ball on it, fire the coils that might free it.

As MPF's (``mpf/core/ball_search.py``), configured on the playfield
(``playfields: playfield:``)::

    playfields:
      playfield:
        is_ball_search_enabled: true
        ball_search_timeout: 15s              # quiet this long, with a ball out: search
        ball_search_interval: 250ms           # between coils
        ball_search_wait_after_iteration: 10s # between rounds

- **Armed** while a ball is on the playfield (in play, and not waiting in a
  plunger lane). Every playfield switch (tagged ``playfield_active``, or an
  autofire coil's switch) starts the ``ball_search_timeout`` over, and stops
  a search that's running.
- **Searching** calls each device that takes part, in ``ball_search_order``:
  ball devices pulse their eject coil (in phase 1 only if they're empty;
  never the trough after that) and autofire coils pulse theirs. After a
  device fires, it waits ``ball_search_interval``; after a whole round,
  ``ball_search_wait_after_iteration``. Three phases of rounds
  (``ball_search_phase_1_searches``…).
- **Giving up** posts ``ball_search_failed``, counts the ball as lost, and
  does ``ball_search_failed_action``: ``new_ball`` (the default), ``end_ball``
  or ``end_game``.
- A game's code can take part: ``machine.ball_search.register(order,
  callback, name)``; the callback gets ``(phase, iteration)`` and returns
  whether it fired something.

Events, MPF's: ``ball_search_started``, ``ball_search_phase_<n>``
(``iteration``), ``ball_search_stopped``, ``ball_search_failed``,
``ball_search_prevents_game_start``; ``cancel_ball_search`` gives up now.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from vukery.core.errors import ConfigError, RenamedState
from vukery.core.log import Logs
from vukery.core.shows import seconds
from vukery.core.yaml_values import names

if TYPE_CHECKING:
    from vukery.core.machine import Machine
    from vukery.modes.game import Game

FAILED_ACTIONS = ("new_ball", "end_ball", "end_game")
SETTINGS = {
    "is_ball_search_enabled",
    "ball_search_timeout",
    "ball_search_interval",
    "ball_search_wait_after_iteration",
    "ball_search_phase_1_searches",
    "ball_search_phase_2_searches",
    "ball_search_phase_3_searches",
    "ball_search_failed_action",
    "ball_search_block_events",
    "ball_search_unblock_events",
    "ball_search_enable_events",
    "ball_search_disable_events",
    "default_source_device",
    "tags",
}  # tags: MPF's, not needed (there's one playfield)


def _ms(value: Any, where: str) -> float:
    """MPF's ms settings: a bare number is milliseconds; ``"15s"`` and ``"250ms"`` say which."""
    if isinstance(value, int | float) and not isinstance(value, bool):
        return float(value) / 1000
    return seconds(value, where)


@dataclass(frozen=True)
class PlayfieldConfig:
    """``playfields: playfield:``, MPF's settings and defaults."""

    is_ball_search_enabled: bool = False
    ball_search_timeout: float = 15.0
    ball_search_interval: float = 0.15
    ball_search_wait_after_iteration: float = 5.0
    phase_searches: tuple[int, int, int] = (3, 3, 4)
    ball_search_failed_action: str = "new_ball"
    ball_search_block_events: tuple[str, ...] = ("flipper_cradle",)
    ball_search_unblock_events: tuple[str, ...] = ("flipper_cradle_release",)
    ball_search_enable_events: tuple[str, ...] = ()
    ball_search_disable_events: tuple[str, ...] = ()
    # the device that serves balls (default: on the trough's way)
    default_source_device: str | None = None

    @classmethod
    def from_yaml(cls, section: dict[str, Any]) -> PlayfieldConfig:
        data = _playfield(section)
        where = "playfields: playfield"
        action = str(data.get("ball_search_failed_action", "new_ball"))
        if action not in FAILED_ACTIONS:
            raise ConfigError(
                f"{where}: ball_search_failed_action is {', '.join(FAILED_ACTIONS)}, not {action!r}"
            )
        defaults = cls()
        return cls(
            is_ball_search_enabled=bool(data.get("is_ball_search_enabled", False)),
            ball_search_timeout=_ms(
                data.get("ball_search_timeout", "15s"),
                f"{where}: ball_search_timeout",
            ),
            ball_search_interval=_ms(
                data.get("ball_search_interval", "150ms"),
                f"{where}: ball_search_interval",
            ),
            ball_search_wait_after_iteration=_ms(
                data.get("ball_search_wait_after_iteration", "5s"),
                f"{where}: ball_search_wait_after_iteration",
            ),
            phase_searches=(
                int(data.get("ball_search_phase_1_searches", 3)),
                int(data.get("ball_search_phase_2_searches", 3)),
                int(data.get("ball_search_phase_3_searches", 4)),
            ),
            ball_search_failed_action=action,
            ball_search_block_events=_events(
                data,
                "ball_search_block_events",
                defaults.ball_search_block_events,
            ),
            ball_search_unblock_events=_events(
                data,
                "ball_search_unblock_events",
                defaults.ball_search_unblock_events,
            ),
            ball_search_enable_events=_events(data, "ball_search_enable_events", ()),
            ball_search_disable_events=_events(data, "ball_search_disable_events", ()),
            default_source_device=None
            if data.get("default_source_device") is None
            else str(data["default_source_device"]),
        )


def _playfield(section: dict[str, Any]) -> dict[str, Any]:
    """The one playfield's settings."""
    if extra := sorted(set(section) - {"playfield"}):
        raise ConfigError(
            "playfields: only one playfield, named playfield, is supported "
            f"(not {', '.join(extra)})"
        )
    data: dict[str, Any] = section.get("playfield") or {}
    if unknown := sorted(set(data) - SETTINGS):
        raise ConfigError(f"playfields: playfield: not supported: {', '.join(unknown)}")
    return data


def _events(data: dict[str, Any], key: str, default: tuple[str, ...]) -> tuple[str, ...]:
    return names(data[key], f"playfields: playfield: {key}") if key in data else default


def _ignoring_arguments(method: Callable[[], None]) -> Callable[..., None]:
    def handler(**_: Any) -> None:
        method()

    return handler


@dataclass(frozen=True)
class Searcher:
    """One device's part in ball search: called with (phase, iteration), it returns whether it
    fired."""

    order: int
    callback: Callable[[int, int], bool]
    name: str
    restore: Callable[[], None] | None = None


class _Failing(RenamedState, Logs):
    """A ball it gave up on: counted lost, the failed action done, and found if it drains."""

    renamed_state: ClassVar[dict[str, str]] = {
        "enabled": "is_enabled",
        "started": "is_searching",
        "blocked": "is_blocked",
    }
    config: PlayfieldConfig
    machine: Machine
    is_searching: bool
    lost_balls: int
    _balls_out: int

    def disable(self) -> None:
        raise NotImplementedError     # ball search's

    def cancel(self, **_: Any) -> None:
        """Give up now (MPF: ``cancel_ball_search``)."""
        if self.is_searching:
            self.give_up()

    def give_up(self) -> None:
        """The ball's lost: count it, and do ``ball_search_failed_action``."""
        self.info_log("Ball search failed to find the ball. Giving up")
        self.disable()
        self.machine.events.post("ball_search_failed")
        lost, self._balls_out = self._balls_out, 0
        self.lost_balls += lost
        self.machine.playfield.lost(lost)
        if (game := self.machine.game) is not None:
            self._failed(game, lost)

    def _failed(self, game: Game, lost: int) -> None:
        """``ball_search_failed_action``: a new ball, the game's end, or the ball's."""
        match self.config.ball_search_failed_action:
            case "new_ball":
                self._new_ball(game, lost)
            case "end_game":
                game.end()
            case _:
                game.end_ball()

    def _new_ball(self, game: Game, lost: int) -> None:
        trough = self.machine.trough()
        if trough is not None and trough.available >= lost > 0:
            self.machine.playfield.add_ball(lost)
        else:
            self.info_log("No more balls left. Ending the game")
            game.end()

    def _lost_ball_found(self, balls: int = 0, **_: Any) -> dict[str, Any]:
        """A ball we gave up on rolled into the drain: it's found, not a drain of the ball in
        play."""
        found = min(balls, self.lost_balls)
        if found <= 0:
            return {}
        self.lost_balls -= found
        self.info_log("A lost ball turned up (%s still lost)", self.lost_balls)
        return {"balls": balls - found}


class _Searching(_Failing):
    """A search, phase by phase and device by device, and what happens when it fails."""

    config: PlayfieldConfig
    machine: Machine
    searchers: list[Searcher]
    is_enabled: bool
    is_searching: bool
    phase: int
    iteration: int
    lost_balls: int
    _iterator: Iterator[Searcher]
    _timer: Any
    _balls_out: int

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def start(self) -> None:
        if not self.is_enabled or self.is_searching or not self.searchers:
            return
        self.is_searching = True
        self.phase = self.iteration = 1
        self._iterator = iter(list(self.searchers))
        self.info_log("Starting ball search")
        self.machine.events.post("ball_search_started")
        self.machine.events.post("ball_search_phase_1", iteration=1)
        self._run()

    def stop(self) -> None:
        if not self.is_searching:
            return
        self.info_log("Stopping ball search")
        self.is_searching = False
        self._cancel_timer()
        for searcher in self.searchers:
            if searcher.restore:
                searcher.restore()
        self.machine.events.post("ball_search_stopped")

    def _run(self) -> None:
        """One step: call devices in turn until one fires, then wait; between rounds, wait
        longer."""
        self._timer = None
        if not self.config.phase_searches[self.phase - 1]:
            self._skip_phase()
            return
        wait = self.config.ball_search_interval
        while (found := self._next_searcher(wait)) is not None:
            searcher, wait = found
            if searcher.callback(self.phase, self.iteration):
                self._timer = self.machine.clock.call_later(wait, self._run)
                return

    def _skip_phase(self) -> None:
        """A phase of no searches: the next, or giving up after the last."""
        self.phase += 1
        if self.phase > 3:
            self.give_up()
        else:
            self._run()

    def _next_searcher(self, wait: float) -> tuple[Searcher, float] | None:
        """The next device to call, and how long to wait after it fires: longer once a round is
        over. None: it's given up."""
        searcher = next(self._iterator, None)
        if searcher is None:
            if not self._next_round():
                return None
            searcher, wait = next(self._iterator), self.config.ball_search_wait_after_iteration
        self.debug_log(
            "Ball search: %s (phase %s, iteration %s)",
            searcher.name,
            self.phase,
            self.iteration,
        )
        return searcher, wait

    def _next_round(self) -> bool:
        """Every device again: the next iteration, or the next phase. False: it's given up."""
        self.iteration += 1
        if self.iteration > self.config.phase_searches[self.phase - 1]:
            self.phase, self.iteration = self.phase + 1, 1
            if self.phase > 3:
                self.give_up()
                return False
        self.machine.events.post(f"ball_search_phase_{self.phase}", iteration=self.iteration)
        self._iterator = iter(list(self.searchers))
        return True

class BallSearch(_Searching):

    def __init__(self, config: PlayfieldConfig, machine: Machine):
        self.config, self.machine = config, machine
        self.configure_logging("ball_search")
        self.searchers: list[Searcher] = []
        # armed (the timer runs), searching now, and blocked
        self.is_enabled = self.is_searching = self.is_blocked = False
        self.phase = self.iteration = 0
        self.lost_balls = 0         # given up on: the machine knows that many fewer balls
        self._iterator: Iterator[Searcher] = iter(())
        self._timer: Any = None     # the quiet timer, or the next step of a search
        self._balls_out = 0
        self._listen()

    def _listen(self) -> None:
        events, config = self.machine.events, self.config
        events.add_handler("request_to_start_game", self._request_to_start_game, priority=99)
        events.add_handler("ball_drain", self._lost_ball_found, priority=2000)   # before ball saves
        events.add_handler("cancel_ball_search", self.cancel)
        for handled, method in (
            (config.ball_search_block_events, self.block),
            (config.ball_search_unblock_events, self.unblock),
            (config.ball_search_enable_events, self.enable),
            (config.ball_search_disable_events, self.disable),
        ):
            for event in handled:
                events.add_handler(event, _ignoring_arguments(method))

    def register(
        self,
        order: int,
        callback: Callable[[int, int], bool],
        name: str,
        restore: Callable[[], None] | None = None,
    ) -> None:
        """Take part in ball search, called in ``order`` (lowest first) with (phase, iteration)."""
        self.searchers.append(Searcher(order, callback, name, restore))
        self.searchers.sort(key=lambda searcher: searcher.order)

    # --- arming

    def enable(self) -> None:
        if self.is_blocked or not self.config.is_ball_search_enabled or not self.searchers:
            return
        self.is_enabled = True
        self.reset_timer()

    def disable(self) -> None:
        self.stop()
        self.is_enabled = False
        self._cancel_timer()

    def block(self) -> None:
        self.disable()
        self.is_blocked = True

    def unblock(self) -> None:
        self.is_blocked = False
        if self._balls_out > 0:
            self.enable()

    def balls_on_playfield(self, count: int) -> None:
        """The playfield's ball count changed (the machine keeps it): armed while there's one."""
        was, self._balls_out = self._balls_out, count
        if count <= 0:
            self.disable()
        elif was <= 0:
            self.enable()

    def playfield_active(self) -> None:
        """A playfield switch was hit: the ball's moving."""
        self.reset_timer()

    def reset_timer(self) -> None:
        if self.is_searching:
            self.stop()
        if self.is_enabled:
            self._cancel_timer()
            self._timer = self.machine.clock.call_later(self.config.ball_search_timeout, self.start)

    # --- searching

    def _request_to_start_game(self, **_: Any) -> bool:
        if self.is_searching:
            self.machine.events.post("ball_search_prevents_game_start")
            return False
        return True
