"""Ball saves (MPF: ``ball_saves:``): give a drained ball back for a while.

A device, as MPF's: enabled by its ``enable_events`` (or ``enable()`` from a
mode), its timer runs ``active_time`` (from enabling, or from one of its
``timer_start_events``), with a hurry-up ``hurry_up_time`` before the end and
a ``grace_period`` after it. While it's enabled, a ball that drains is
claimed from ``ball_drain`` (so the game doesn't count it) and a new one is
served, up to ``balls`` (``-1``: any number), or only the last ball
in play (``is_last_ball_only``). It's disabled by its ``disable_events``
(``ball_will_end`` and ``service_mode_entered`` by default).

An ``early_save_events`` event (MPF's ``early_ball_save_events``: an outlane) serves the new ball
at once, while the ball is still on its way down; the next ball to drain is the one it saved.

With ``delayed_eject_events``, a saved ball waits in the trough until one of them (a callout that
ends), or until its mode stops, instead of ``eject_delay``'s fixed wait.

Events, MPF's: ``ball_save_<name>_enabled``, ``_timer_start``, ``_hurry_up``,
``_grace_period``, ``_saving_ball`` (``balls``, ``early_save``), ``_disabled``.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from vukery.core.errors import ConfigError, RenamedState, unknown_settings
from vukery.core.log import Logs
from vukery.core.shows import seconds
from vukery.core.yaml_values import names

if TYPE_CHECKING:
    from vukery.core.machine import Machine

SETTINGS = {
    "active_time",
    "hurry_up_time",
    "grace_period",
    "is_auto_launch",
    "balls",
    "is_last_ball_only",
    "eject_delay",
    "enable_events",
    "disable_events",
    "timer_start_events",
    "early_save_events",
    "delayed_eject_events",
    "is_debugging",
}
LATER = {"source_playfield", "ball_locks"}


def _ms_or_seconds(value: Any, where: str) -> float:
    """MPF's ms settings: a bare number is milliseconds; ``"2s"`` and ``"500ms"`` say which."""
    if isinstance(value, int | float) and not isinstance(value, bool):
        return float(value) / 1000
    return seconds(value, where)


@dataclass(frozen=True)
class BallSaveConfig:
    name: str
    active_time: float = 0.0     # seconds; 0: until disabled
    hurry_up_time: float = 0.0
    grace_period: float = 0.0
    is_auto_launch: bool = True     # false: the new ball waits in the plunger lane for the player
    balls: int = 1       # -1: any number
    is_last_ball_only: bool = False
    eject_delay: float = 0.0
    enable_events: tuple[str, ...] = ()
    disable_events: tuple[str, ...] = ("ball_will_end", "service_mode_entered")
    timer_start_events: tuple[str, ...] = ()
    early_save_events: tuple[str, ...] = ()
    delayed_eject_events: tuple[str, ...] = ()   # saved balls wait for one of these

    @classmethod
    def from_yaml(cls, name: str, data: dict[str, Any]) -> BallSaveConfig:
        where = f"ball_saves: {name}"
        if later := sorted(set(data) & LATER):
            raise ConfigError(f"{where}: not supported yet: {', '.join(later)}")
        if unknown := sorted(set(data) - SETTINGS):
            raise unknown_settings(f"{where}", unknown)
        config = cls(
            name=name,
            # MPF's active_time is in seconds (template_secs); "+15s" reads as 15 s
            active_time=seconds(data.get("active_time", 0), f"{where}: active_time"),
            hurry_up_time=_ms_or_seconds(data.get("hurry_up_time", 0), f"{where}: hurry_up_time"),
            grace_period=_ms_or_seconds(data.get("grace_period", 0), f"{where}: grace_period"),
            is_auto_launch=bool(data.get("is_auto_launch", True)),
            balls=int(data.get("balls", 1)),
            is_last_ball_only=bool(data.get("is_last_ball_only", False)),
            eject_delay=_ms_or_seconds(data.get("eject_delay", 0), f"{where}: eject_delay"),
            enable_events=names(data.get("enable_events"), f"{where}: enable_events"),
            disable_events=(
                names(data.get("disable_events"), f"{where}: disable_events")
                if "disable_events" in data
                else cls.disable_events
            ),
            timer_start_events=names(
                data.get("timer_start_events"),
                f"{where}: timer_start_events",
            ),
            early_save_events=names(
                data.get("early_save_events"),
                f"{where}: early_save_events",
            ),
            delayed_eject_events=names(
                data.get("delayed_eject_events"),
                f"{where}: delayed_eject_events",
            ),
        )
        return _checked(config, where)


def _checked(config: BallSaveConfig, where: str) -> BallSaveConfig:
    """A ball save's settings that can't go together."""
    if config.delayed_eject_events and config.eject_delay:
        raise ConfigError(f"{where}: eject_delay or delayed_eject_events, not both")
    if both := sorted(set(config.timer_start_events) & set(config.enable_events)):
        raise ConfigError(
            f"{where}: {', '.join(both)} is in both enable_events and timer_start_events; "
            "the timer can't start on the event that enables it: "
            "leave it out of timer_start_events"
        )
    return config


class _Saving(RenamedState, Logs):
    """Which drained balls it saves, and serving them again."""

    renamed_state: ClassVar[dict[str, str]] = {
        "enabled": "is_enabled",
        "timer_started": "has_timer_started",
    }
    config: BallSaveConfig
    name: str
    machine: Machine
    saves_remaining: int
    held: int = 0       # saved balls waiting for one of its delayed_eject_events

    def disable(self) -> None:
        raise NotImplementedError     # the ball save's

    @property
    def is_unlimited(self) -> bool:
        """It saves any number of balls (``balls=-1``)."""
        return self.config.balls == -1

    def _to_save(self, drained: int) -> int:
        game = self.machine.game
        if not game or game.balls_in_play <= 0:
            return 0
        if self.config.is_last_ball_only and game.balls_in_play > 1:
            return 0
        count = min(drained, game.balls_in_play, 1 if self.config.is_last_ball_only else drained)
        return count if self.is_unlimited else min(count, self.saves_remaining)

    def _ball_drained(self, balls: int = 0, **_: Any) -> dict[str, Any]:
        if balls <= 0:
            return {}
        saving = self._to_save(balls)
        if saving > 0:
            self._save(saving)
        return {"balls": balls - saving} if saving > 0 else {}

    def _save(self, saving: int) -> None:
        self.info_log("Saving %s ball(s)", saving)
        self.machine.events.post(
            f"ball_save_{self.name}_saving_ball",
            balls=saving,
            early_save=False,
        )
        self._serve_after_delay(saving)
        if not self.is_unlimited:
            self._used(saving)

    def _serve_after_delay(self, balls: int) -> None:
        if self.config.delayed_eject_events:
            self.held += balls
        elif self.config.eject_delay > 0:
            self.machine.clock.call_later(self.config.eject_delay, self._serve, balls)
        else:
            self._serve(balls)

    def _used(self, saves: int) -> None:
        self.saves_remaining -= saves
        if self.saves_remaining <= 0:
            self.disable()

    def delayed_eject(self) -> None:
        """Serve the saved balls waiting for one of its ``delayed_eject_events`` (MPF's)."""
        balls, self.held = self.held, 0
        if balls:
            self._serve(balls)

    def _on_delayed_eject_event(self, **_: Any) -> None:
        self.delayed_eject()

    def _serve(self, balls: int) -> None:
        """MPF: a new ball to the playfield, waiting in the plunger lane unless
        ``is_auto_launch``."""
        self.machine.playfield.add_ball(balls, player_controlled=not self.config.is_auto_launch)


class _SavingEarly(_Saving):
    """MPF's early ball save: the new ball now, and the next to drain is the one it saved."""

    is_enabled: bool
    early_saved: int = 0
    _early_handler: Any = None

    def early_save(self) -> None:
        """Serve the saved ball now (an outlane), if it would save one."""
        if not self.is_enabled or self.early_saved or not self._to_save(1):
            return

        self.info_log("Saving a ball early")
        self.machine.events.post(f"ball_save_{self.name}_saving_ball", balls=1, early_save=True)
        self.early_saved += 1
        self._serve_after_delay(1)
        self._early_handler = self.machine.events.add_handler(
            "ball_drain",
            self._early_drained,
            priority=1001,
        )
        if not self.is_unlimited:
            self._used(1)

    def _early_drained(self, balls: int = 0, **_: Any) -> dict[str, Any]:
        """The ball it saved early drains: it's not lost."""
        if not self.early_saved or balls <= 0:
            return {}
        self.early_saved -= 1
        self.machine.events.remove_handler(self._early_handler)
        return {"balls": balls - 1}


class BallSave(_SavingEarly):
    """MPF's ball save: a ball that drains while it's on comes back. On a mode, ``BallSave(...)`` is
    one of these as the mode runs."""

    _drain_handler: Any = None
    # seconds it saves for, worked out as its clock starts (a part's active_time of the mode)
    timing: Callable[[], float] | None = None

    def __init__(self, config: BallSaveConfig, machine: Machine):
        self.config, self.name, self.machine = config, config.name, machine
        self.configure_logging(f"devices.ball_save.{self.name}")
        self.is_enabled = self.has_timer_started = False
        self.saves_remaining = 0
        self.state = "disabled"   # enabled, hurry_up, grace_period
        self._timers: list[Any] = []
        self._listen()

    def _listen(self) -> None:
        config = self.config
        listening = (
            (config.enable_events, self._on_enable_event, 1),
            (config.disable_events, self._on_disable_event, 1),
            (config.timer_start_events, self._on_timer_start_event, 9),
            (config.early_save_events, self._on_early_save_event, 1),
            (config.delayed_eject_events, self._on_delayed_eject_event, 1),
        )
        for events, handler, priority in listening:
            for event in events:
                self.machine.events.add_handler(event, handler, priority=priority)

    def _on_enable_event(self, **_: Any) -> None:
        self.enable()

    def _on_disable_event(self, **_: Any) -> None:
        self.disable()

    def _on_timer_start_event(self, **_: Any) -> None:
        self.timer_start()

    def _on_early_save_event(self, **_: Any) -> None:
        self.early_save()

    @property
    def active_time(self) -> float:
        """Seconds it saves for: its ``active_time``, or, for a part's function of the mode, what
        that gives now."""
        return self.config.active_time if self.timing is None else float(self.timing())

    def enable(self) -> None:
        """Turn it on, with its saves (``balls``), and its clock unless ``timer_start_events``
        start it."""
        if self.is_enabled:
            return
        self.is_enabled = True
        self.state = "enabled"
        self.saves_remaining = self.config.balls
        self.debug_log("Enabling: %s ball(s)", self.config.balls)
        self._drain_handler = self.machine.events.add_handler(
            "ball_drain",
            self._ball_drained,
            priority=1000,
        )
        if self.active_time > 0 and not self.config.timer_start_events:
            self.timer_start()
        self.machine.events.post(f"ball_save_{self.name}_enabled")

    def disable(self) -> None:
        """Turn it off: a ball that drains now is gone."""
        if not self.is_enabled:
            return
        self.is_enabled = False
        self.has_timer_started = False
        self.state = "disabled"
        if self._drain_handler is not None:
            self.machine.events.remove_handler(self._drain_handler)
            self._drain_handler = None
        self._cancel_timers()
        self.machine.events.post(f"ball_save_{self.name}_disabled")

    def timer_start(self) -> None:
        if self.has_timer_started or not self.is_enabled:
            return
        self.has_timer_started = True
        self.machine.events.post(f"ball_save_{self.name}_timer_start")
        active = self.active_time
        if active > 0:
            later = self.machine.clock.call_later
            self._timers = [
                later(active + self.config.grace_period, self.disable),
                later(active, self._grace_period),
                later(max(active - self.config.hurry_up_time, 0), self._hurry_up),
            ]

    def _hurry_up(self) -> None:
        self.state = "hurry_up"
        self.machine.events.post(f"ball_save_{self.name}_hurry_up")

    def _grace_period(self) -> None:
        self.state = "grace_period"
        self.machine.events.post(f"ball_save_{self.name}_grace_period")

    def _cancel_timers(self) -> None:
        for timer in self._timers:
            timer.cancel()
        self._timers = []

