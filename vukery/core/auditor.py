"""The auditor (MPF: ``auditor:``): what a machine on location has been doing, kept in
``data/audits.yaml``.

Every machine keeps its **totals** (vukery's): games played, balls played, and
how long its games took (``seconds``), counted when each game ends. Audits MPF
kept start the games from MPF's ``game_ended`` count; those games weren't timed
(``untimed``), so the average game leaves them out.

As in MPF, the auditor is on for every machine, with MPF's defaults (every
switch, the ``game_started`` and ``game_ended`` events, the top 10 scores);
an ``auditor:`` section changes them, and ``is_enabled: false`` turns it off
(the totals stay). It counts during games (between its ``enable_events``
and ``disable_events``, by default ``game_starting`` and ``game_ended``):

- **switches:** how many times each switch went active, and how many games
  each has gone without going active (``missing_switches``: what's broken shows up
  there). Switches tagged ``no_audit`` aren't counted, nor ``no_audit_free``
  ones on free play (the ``free_play`` setting; a machine without one is on
  free play);
- **events:** how many times each event in ``events:`` was posted;
- **player:** for each player variable in ``player:`` (``score``…), at the
  end of every game: the ``top`` values (``num_player_top_records`` of
  them), the ``average``, and the ``total`` number of players counted.

``audit:`` picks which of those it keeps (all three when it's left out).
``reset_audit_events`` start them over. ``vuk what audits`` prints them.

Reference: MPF's auditor plugin,
https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/plugins/auditor.py
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from vukery.core.errors import ConfigError, unknown_settings
from vukery.core.log import get_logger
from vukery.core.variables import Saver, read_yaml
from vukery.core.yaml_values import mapping, names

if TYPE_CHECKING:
    from vukery.core.events import Handler
    from vukery.core.machine import Machine

log = get_logger("auditor")

SETTINGS = frozenset(
    {
        "enable_events",
        "disable_events",
        "save_events",
        "audit",
        "will_autosave",
        "autosave_events",
        "events",
        "player",
        "missing_switch_min_games",
        "num_player_top_records",
        "reset_audit_events",
        "is_enabled",
    }
)
LATER = {"audit_shots": "vukery has no shots yet"}
CATEGORIES = ("switches", "events", "player")


def missing_switches(audits: dict[str, Any], least: int) -> list[tuple[str, int]]:
    """From saved audits: the switches that haven't gone active in ``least`` games or more, most
    first."""
    games: dict[str, Any] = mapping(audits.get("missing_switches"), "missing_switches")
    found = [(str(name), int(count)) for name, count in games.items() if int(count) >= least]
    return sorted(found, key=lambda item: (-item[1], item[0]))


TOTALS = ("games", "balls", "seconds")


def _names(data: dict[str, Any], key: str, default: str) -> list[str]:
    return list(names(data.get(key, default), f"auditor: {key}"))


class _Totals:
    """The games played, their balls and their time: kept even with the auditor off."""

    machine: Machine
    audits: dict[str, dict[str, Any]]
    _saver: Saver
    _game_started: float | None
    _balls: int

    def _count_totals(self) -> None:
        events = self.machine.events
        events.add_handler("game_started", self._game_start)
        events.add_handler("ball_started", self._ball_start)
        events.add_handler("game_ended", self._game_end)

    def _totals_from_before(self) -> None:
        if "totals" not in self.audits:
            # MPF's audits: its finished games, without their balls or time
            ended = int(self.audits.get("events", {}).get("game_ended", 0))
            self.audits["totals"] = {"games": ended, "untimed": ended} if ended else {}
        totals = self.audits["totals"]
        for name in TOTALS:
            totals.setdefault(name, 0)

    def _game_start(self, **_: Any) -> None:
        self._game_started, self._balls = self.machine.clock.now(), 0

    def _ball_start(self, **_: Any) -> None:
        self._balls += 1

    def _game_end(self, **_: Any) -> None:
        """A game played: counted once it's over (a game cut short by a restart isn't)."""
        if self._game_started is None:
            return

        totals = self.audits["totals"]
        seconds = self.machine.clock.now() - self._game_started
        totals["games"] = int(totals.get("games", 0)) + 1
        totals["balls"] = int(totals.get("balls", 0)) + self._balls
        totals["seconds"] = round(float(totals.get("seconds", 0)) + seconds, 1)
        self._game_started = None
        self._saver.soon()


@dataclass(frozen=True)
class AuditorSettings:
    """``auditor:`` in the config, as MPF's auditor plugin reads it."""

    on: bool                    # unless the game turns it off (MPF: it drops the plugin)
    audit_kinds: list[str]
    enable_events: list[str]
    disable_events: list[str]
    save_events: list[str]
    reset_events: list[str]
    events: list[str]
    player_vars: list[str]
    will_autosave: bool
    autosave_events: bool
    missing_switch_min_games: int
    top_records: int

    @classmethod
    def from_config(cls, config: dict[str, Any]) -> AuditorSettings:
        data = _checked(config)
        return cls(
            on=bool(data.get("is_enabled", True)),
            audit_kinds=_kinds(data),
            enable_events=_names(data, "enable_events", "game_starting"),
            disable_events=_names(data, "disable_events", "game_ended"),
            save_events=_names(data, "save_events", "ball_ended"),
            reset_events=_names(data, "reset_audit_events", "auditor_reset, factory_reset"),
            events=_names(data, "events", "game_started, game_ended"),
            player_vars=_names(data, "player", "score"),
            will_autosave=bool(data.get("will_autosave", True)),
            autosave_events=bool(data.get("autosave_events", True)),
            missing_switch_min_games=int(data.get("missing_switch_min_games", 10)),
            top_records=int(data.get("num_player_top_records", 10)),
        )


def _checked(config: dict[str, Any]) -> dict[str, Any]:
    data = mapping(config, "auditor")
    for key, why in LATER.items():
        if key in data:
            raise ConfigError(f"auditor: {key} isn't supported yet ({why})")
    if unknown := sorted(set(data) - SETTINGS):
        raise unknown_settings("auditor", unknown)
    return data


def _kinds(data: dict[str, Any]) -> list[str]:
    kinds = list(names(data.get("audit"), "auditor: audit")) or list(CATEGORIES)
    if wrong := [kind for kind in kinds if kind not in CATEGORIES]:
        raise ConfigError(
            f"auditor: audit: {', '.join(wrong)}: it keeps {', '.join(CATEGORIES)}"
            + (" (vukery has no shots yet)" if "shots" in wrong else "")
        )
    return kinds


class _Counting(_Totals):
    """Counting switches, events and player variables, while it's enabled."""

    settings: AuditorSettings
    on: bool
    is_enabled: bool
    _handlers: list[Handler]
    _switches: set[str]

    def enable(self, **_: Any) -> None:
        if self.is_enabled:
            return
        self.is_enabled = True
        if "switches" in self.settings.audit_kinds:
            self._count_switches()
        events = self.machine.events
        self._handlers += [
            events.add_handler(event, callback, **kwargs)
            for event, callback, kwargs in self._counted()
        ]
        self._changed()

    def _counted(self) -> list[tuple[str, Callable[..., Any], dict[str, Any]]]:
        """The events it counts, and when it saves: (event, its handler, the handler's own)."""
        kinds = self.settings.audit_kinds
        counted: list[tuple[str, Callable[..., Any], dict[str, Any]]] = []
        if "events" in kinds:
            counted += [
                (event, self._event, {"priority": 2, "audited": event})
                for event in self.settings.events
            ]
        if "player" in kinds:
            counted.append(("game_ending", self._players, {}))
        counted += [(event, self._saver.now, {}) for event in self.settings.save_events]
        return counted

    def _count_switches(self) -> None:
        missing = self.audits["missing_switches"]
        for name in self._switches:   # one more game each has gone without going active
            missing[name] = int(missing.get(name, 0)) + 1
        self.machine.switches.monitors.append(self._switch)

    def disable(self, **_: Any) -> None:
        if not self.is_enabled:
            return
        self.is_enabled = False
        self.machine.events.remove_handlers(self._handlers)
        self._handlers = []
        if self._switch in self.machine.switches.monitors:
            self.machine.switches.monitors.remove(self._switch)
        self._changed(force=True)

    def audit(self, category: str, name: str, value: Any = None) -> None:
        """Count ``name`` in ``category`` once more (or set it to ``value``), while the auditor
        is on."""
        if not (self.on and self.is_enabled):
            return
        entries = self.audits.setdefault(category, {})
        entries[name] = int(entries.get(name, 0)) + 1 if value is None else value
        self._changed()

    def _switch(self, name: str, state: int) -> None:
        if state and name in self._switches:
            self.audits["missing_switches"].pop(name, None)
            self.audit("switches", name)

    def _event(self, audited: str, **_: Any) -> None:
        events = self.audits["events"]
        events[audited] = int(events.get(audited, 0)) + 1
        self._changed(force=self.settings.autosave_events)

    def _players(self, **_: Any) -> None:
        game = self.machine.game
        if game is None:
            return
        for name in self.settings.player_vars:
            entry = self.audits["player"].setdefault(name, {"top": [], "average": 0, "total": 0})
            for player in game.players:
                if name in player.vars:
                    _record(entry, player.vars[name], self.settings.top_records)
        self._changed()

    def _changed(self, force: bool = False) -> None:
        if self.settings.will_autosave or force:
            self._saver.soon()


class Auditor(_Counting):
    """``machine.auditor``. With ``is_enabled: false`` it keeps only the totals, and ``audit()``
    does nothing."""

    def __init__(self, machine: Machine, config: dict[str, Any]) -> None:
        self.machine = machine
        self.settings = AuditorSettings.from_config(config)
        self.on = self.settings.on
        self.is_enabled = False
        self.audits: dict[str, dict[str, Any]] = {}
        self._game_started: float | None = None   # when the game being played started
        self._balls = 0                           # balls the game being played has started
        self._handlers: list[Handler] = []
        self._switches: set[str] = set()
        self._saver = Saver(
            machine.clock,
            lambda: self.file,
            "vukery's audits (vuk what audits prints them)",
            lambda: self.audits,
        )

    @property
    def file(self) -> Path:
        return self.machine.data_dir / "audits.yaml"

    def start(self) -> None:
        """Load what was kept, and listen for its events (after the switches and settings exist)."""
        self.audits = {
            category: dict(mapping(entries, f"{self.file}: {category}"))
            for category, entries in read_yaml(self.file).items()
        }
        self._defaults()
        for event in self.settings.reset_events:
            self.machine.events.add_handler(event, self.reset)
        self._count_totals()
        if self.on:
            self._listen()

    def _listen(self) -> None:
        events = self.machine.events
        for event in self.settings.enable_events:
            events.add_handler(event, self.enable)
        for event in self.settings.disable_events:
            events.add_handler(event, self.disable)

    def _defaults(self) -> None:
        self._totals_from_before()
        if not self.on:
            return

        for category in (*CATEGORIES, "missing_switches"):
            self.audits.setdefault(category, {})
        self._switches = _audited_switches(self.machine)
        self._default_entries()

    def _default_entries(self) -> None:
        """Every audited switch, event and player variable, at none so far."""
        kinds = self.settings.audit_kinds
        if "switches" in kinds:
            for name in sorted(self._switches):
                self.audits["switches"].setdefault(name, 0)
        if "events" in kinds:
            for event in self.settings.events:
                self.audits["events"].setdefault(event, 0)
        if "player" in kinds:
            for name in self.settings.player_vars:
                self.audits["player"].setdefault(name, {"top": [], "average": 0, "total": 0})

    def get(self, category: str, name: str) -> Any:
        return self.audits.get(category, {}).get(name, 0)

    def reset(self, **_: Any) -> None:
        """Start the audits over."""
        log.info("Resetting audits")
        self.audits = {}
        self._defaults()
        self._saver.now()

    def missing_switches(self, min_games: int | None = None) -> list[tuple[str, int]]:
        """Switches that haven't gone active in ``min_games`` games or more
        (``missing_switch_min_games``)."""
        return missing_switches(
            self.audits,
            self.settings.missing_switch_min_games if min_games is None else min_games,
        )

    def save(self) -> None:
        """Write what's waiting to be written (when the machine stops)."""
        if self._saver.is_pending:
            self._saver.now()


def _audited_switches(machine: Machine) -> set[str]:
    """The wired switches, but for those tagged ``no_audit`` (or ``no_audit_free``, on free
    play)."""
    settings = machine.settings
    free_play = settings.get("free_play") if "free_play" in settings else True
    return {
        switch.name
        for switch in machine.switches.switches.values()
        if switch.config.is_wired
        and "no_audit" not in switch.config.tags
        and not ("no_audit_free" in switch.config.tags and free_play)
    }


def _record(entry: dict[str, Any], value: Any, top: int) -> None:
    """A player's value, in its variable's top ``top``, average and count."""
    entry["top"] = sorted([*entry["top"], value], reverse=True)[:top]
    entry["average"] = int((entry["total"] * entry["average"] + value) / (entry["total"] + 1))
    entry["total"] += 1
