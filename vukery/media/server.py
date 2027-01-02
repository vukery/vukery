"""The engine's side of the media protocol: decides what each display shows.

Modes show scenes with a priority (the mode's priority plus their own, as in
MPF's ``slide_player``). Each display shows its highest-priority scene, and a
mode's scenes go away when it stops. Media controllers are told only what
changed.
"""

import asyncio
import contextlib
import errno
import json
import random
from collections.abc import Callable, Collection
from dataclasses import asdict, dataclass, field, replace
from itertools import count
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, cast

from vukery.core.cue import Cue
from vukery.core.errors import ConfigError
from vukery.core.log import Logs
from vukery.core.yaml_values import mapping
from vukery.media import dashboard, fonts, images, ports, protocol, shaders, videos
from vukery.media.scenes import Move, Scene, images_in, shaders_in, videos_in
from vukery.media.sounds import MODE_END_ACTIONS, Sound

if TYPE_CHECKING:
    from vukery.core.machine import Machine
    from vukery.core.modes import Mode


@dataclass(frozen=True)
class DisplayConfig:
    """One entry of the ``displays:`` section (MPF's name)."""

    name: str
    width: int = 800
    height: int = 480
    # which monitor vuk us puts it on, full screen (default: the next one)
    screen: int | None = None
    # twice as many pixels along each side as its size says (Apple's Retina): its pictures want
    # to be that big too (vuk what weighs)
    is_hidpi: bool = False
    # a window of its own size at this place on its screen, in pixels from the screen's top left,
    # instead of full screen: two displays on one monitor (MPF's one window of both)
    at: tuple[int, int] | None = None
    # full screen on a monitor of another shape, it keeps its own, with black bars, instead of
    # being stretched to fill the monitor
    is_letterboxed: bool = False

    SETTINGS: ClassVar[frozenset[str]] = frozenset(
        {"width", "height", "screen", "is_hidpi", "at", "is_letterboxed"},
    )

    @classmethod
    def from_yaml(cls, name: str, data: dict[str, Any]) -> DisplayConfig:
        unknown = sorted(set(data) - cls.SETTINGS)
        if unknown:
            raise ConfigError(f"displays: {name}: not supported yet: {', '.join(unknown)}")
        screen = data.get("screen")
        return cls(
            name=name,
            width=int(data.get("width", 800)),
            height=int(data.get("height", 480)),
            screen=None if screen is None else int(screen),
            is_hidpi=bool(data.get("is_hidpi", False)),
            at=_at(name, data.get("at")),
            is_letterboxed=bool(data.get("is_letterboxed", False)),
        )


def _at(name: str, value: Any) -> tuple[int, int] | None:
    match value:
        case None:
            return None
        case [int() as x, int() as y] if x >= 0 and y >= 0:
            return x, y
        case other:
            raise ConfigError(
                f"displays: {name}: at is where its window goes on its screen, [x, y] in "
                f"pixels from the top left, not {other!r}"
            )


@dataclass
class _Shown:
    scene: str
    display: str
    priority: int
    mode: str
    order: int
    overlay: bool = False     # drawn over whatever the display shows


def _is_jsonable(value: Any) -> bool:
    try:
        json.dumps(value)
    except TypeError:
        return False
    return True


# for the displays to load: longer than they give themselves (vukery.mc.app's WAITING_AT_MOST)
LOADED_WITHIN = 45.0
SOUND_ONLY = ""         # in place of a display's name: a media controller that only plays sound
STATE_SECONDS = 1 / 20  # how often dashboards are told what changed
SCREENSHOT_SECONDS = 3.0  # how long screenshots() waits for every window's
MAX_REMEMBERED = 200    # sounds remembered per mode, for media controllers that connect late
OPPOSITE = {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}
_UNSET = object()


@dataclass(eq=False)
class _Played:
    id: int
    name: str        # what the mode asked for: a sound or a pool
    sound: Sound     # what played
    message: dict[str, Any]
    at: float        # when, on the machine's clock
    heard: bool = False        # it has started (only for a sound that reports back)
    markers: list[Any] = field(default_factory=list[Any])     # their timers, once it's heard

    def __post_init__(self) -> None:
        self.message = {**self.message, "id": self.id}


@dataclass(eq=False)
class _Waiting:
    """A sound waiting on its ``delay``."""

    name: str        # what the mode asked for: a sound or a pool
    sound: str       # what will play
    track: str = ""  # where
    timer: Any = None


class _Loading(Logs):
    """Waiting for the displays to load the machine's sounds and pictures, as the machine starts."""

    machine: Machine
    displays: dict[str, DisplayConfig]
    # the displays still loading as the machine starts, and what to do once they have
    _loading: set[str]
    _when_loaded: Callable[[], None] | None = None
    _given_up: Any = None

    def wait_until_loaded(self, then: Callable[[], None]) -> bool:
        """Call ``then`` once every display has the machine's sounds and pictures, or after
        ``LOADED_WITHIN`` seconds. False: there's none to wait for."""
        self._loading = set(self.displays)
        if not self._loading and self.machine.will_play_sound():
            self._loading = {SOUND_ONLY}
        if not self._loading:
            return False

        self._when_loaded = then
        self._given_up = self.machine.clock.call_later(LOADED_WITHIN, self._give_up)
        return True

    @property
    def has_started(self) -> bool:
        return self._when_loaded is None

    def _loaded(self, displays: set[str]) -> None:
        self._loading -= displays
        if not self._loading:
            self._begin()

    def _give_up(self) -> None:
        names = ", ".join(sorted(name or "the sound" for name in self._loading))
        self.warning_log("Starting without waiting any longer for %s to load", names)
        self._begin()

    def _begin(self) -> None:
        then, self._when_loaded = self._when_loaded, None
        if then is None:
            return          # it has already: this is a display that was restarted
        self._given_up.cancel()
        self.info_log("Everything's loaded: starting")
        self._send({"type": "started"})
        then()

    def _send(self, message: dict[str, Any]) -> None:
        raise NotImplementedError     # the media server's


class _Showing(_Loading):
    """Which scene each display shows, and its overlays: the highest priority's, of the modes'."""

    images: dict[str, Any]
    videos: dict[str, Any]
    shaders: dict[str, Any]

    def _new_screens(self) -> None:
        self.scenes: dict[str, dict[str, Any]] = {}   # name -> the scene, as data
        self.showing: dict[str, str | None] = {name: None for name in self.displays}
        # display -> the overlays on it, lowest first
        self.overlaying: dict[str, list[str]] = {name: [] for name in self.displays}
        self._stack: list[_Shown] = []
        self._order = count()
        # mode -> what it published for scenes: {mode.key}
        self.values: dict[str, dict[str, Any]] = {}

    @property
    def default_display(self) -> str:
        return next(iter(self.displays))

    def show(  # smells fine: a game's words for showing a scene (show_scene's), each by name
        self,
        mode: Mode,
        scene: str,
        display: str | None = None,
        priority: int = 0,
        enter: Move | None = None,
        overlay: bool = False,
    ) -> None:
        if not self.displays:
            return  # running for the dashboard only, with no displays to show scenes on
        display = self._display_for(mode, scene, display)
        self._stack = [s for s in self._stack if not (s.scene == scene and s.display == display)]
        shown = _Shown(
            scene,
            display,
            mode.priority + priority,
            mode.name,
            next(self._order),
            overlay,
        )
        self._stack.append(shown)
        self._update(display, scene, enter)

    def _display_for(self, mode: Mode, scene: str, display: str | None) -> str:
        """The display a mode shows a scene on, once it's sure there's both."""
        if scene not in self.scenes:
            raise ConfigError(
                f"Mode {mode.name} shows scene {scene!r}, which isn't defined "
                "(list its function in the mode's scenes)"
            )
        display = display or self.default_display
        if display not in self.displays:
            raise ConfigError(
                f"Mode {mode.name} shows scene {scene!r} on display {display!r}, "
                f"which isn't in displays: ({', '.join(self.displays)})"
            )
        return display

    def remove(
        self,
        mode: Mode,
        scene: str | None = None,
        leave: Move | None = None,
        keep: Collection[str] = (),
    ) -> None:
        """Remove one of a mode's scenes, or all of them but the ones to ``keep``. ``leave``: how it
        goes, if it's the one on top: what's under it comes in from the other side."""
        def is_going(shown: _Shown) -> bool:
            wanted = scene is None or shown.scene == scene
            return shown.mode == mode.name and wanted and shown.scene not in keep

        touched = {shown.display for shown in self._stack if is_going(shown)}
        self._stack = [shown for shown in self._stack if not is_going(shown)]
        for display in touched:
            if leave is not None and self.showing.get(display) == scene:
                below = self._top(display)
                self._update(display, below, Move(OPPOSITE[leave.side], leave.seconds))
            else:
                self._update(display)

    def _top(self, display: str) -> str | None:
        candidates = [s for s in self._stack if s.display == display and not s.overlay]
        return max(candidates, key=lambda s: (s.priority, s.order)).scene if candidates else None

    def _overlays(self, display: str) -> list[str]:
        overlays = [s for s in self._stack if s.display == display and s.overlay]
        return [s.scene for s in sorted(overlays, key=lambda s: (s.priority, s.order))]

    def _update(self, display: str, scene: str | None = None, enter: Move | None = None) -> None:
        """Tell media controllers if the display's scene changed. ``enter``: how ``scene`` comes in,
        if it's the one on top (then it comes in again, even if it was there already)."""
        self._update_overlays(display)
        top = self._top(display)
        pushes = enter is not None and scene == top
        if self.showing.get(display) == top and not pushes:
            return

        self.showing[display] = top
        self.debug_log("%s shows %s", display, top or "nothing")
        entering = {"enter": asdict(enter)} if enter is not None and pushes else {}
        self._send({"type": "show", "display": display, "scene": top, **entering})

    def _update_overlays(self, display: str) -> None:
        overlays = self._overlays(display)
        if self.overlaying.get(display, []) == overlays:
            return

        self.overlaying[display] = overlays
        self.debug_log("%s overlays %s", display, ", ".join(overlays) or "nothing")
        self._send({"type": "overlays", "display": display, "scenes": overlays})

class _Publishing(_Showing):
    """The scenes modes define, and the values they publish for them."""

    def define(self, name: str, scene: Scene, mode: str, font: str | None = None) -> None:
        """Add a mode's scene. ``font``: the mode's, for its texts that don't name one."""
        if name in self.scenes:
            raise ConfigError(f"Scene {name!r} is defined twice (again in mode {mode})")
        data = scene.to_data()
        self._check_assets(data, f"Scene {name} (mode {mode})")
        if font and "font" not in data:
            data["font"] = font
        self.scenes[name] = data

    def _check_assets(self, data: dict[str, Any], where: str) -> None:
        """Refuse a scene's images, videos and shaders that aren't there, or can't be used."""
        game_dir, will_stand_in = self.machine.config.game_dir, not self.machine.production
        if (wanted := images_in(data)) - set(self.images):
            images.check(game_dir, wanted, where, will_stand_in)
        if (wanted := videos_in(data)) - set(self.videos):
            videos.check(game_dir, wanted, where, will_stand_in)
        if wanted := shaders_in(data):
            shaders.check(game_dir, wanted, where)

    def publish(self, mode: Mode, values: dict[str, Any]) -> None:
        """Values a mode publishes for scenes, as ``{<mode name>.<key>}``. They stay until
        changed."""
        mine = self.values.setdefault(mode.name, {})
        changed = {k: v for k, v in values.items() if _is_jsonable(v) and mine.get(k, _UNSET) != v}
        if changed:
            mine.update(changed)
            self._send({"type": "values", "mode": mode.name, "values": changed})


class _Reporting(_Publishing):
    """What the sounds post as they're heard: starting, at their markers, about to finish and
    over, as a media controller reports them."""

    _reporting: dict[int, _Played]

    def _report(self, played: _Played) -> None:
        self._reporting[played.id] = played
        while len(self._reporting) > MAX_REMEMBERED:     # nobody's reporting: no sound
            self._reporting.pop(next(iter(self._reporting)))

    def _heard(self, sound_id: int, action: str, ends_in: float | None = None) -> None:
        """A media controller says a sound started (``ends_in``: how long until it ends by
        itself, if it knows), or that it's over (or won't play at all)."""
        played = self._reporting.get(sound_id)
        match action, played:
            case "played", _Played(heard=False):
                events = self._started(played, ends_in)
            case "stopped", _Played(heard=heard):
                events = self._over(played, heard)
            case _:
                return
        for event in events:
            self.machine.events.post(event)

    def _started(self, played: _Played, ends_in: float | None) -> tuple[str, ...]:
        played.heard = True
        self._finishing(played, ends_in)
        start_at = float(played.message.get("start_at") or 0.0)
        for marker in played.sound.markers:
            if marker.time >= start_at:
                self._mark(played, marker.time - start_at, marker)
        return played.sound.events_when_played

    def _mark(self, played: _Played, later: float, marker: Any) -> None:
        """Post a marker's events so many seconds from now, unless the sound's over first."""
        post = self.machine.events.post
        played.markers.append(self.machine.clock.call_later(later, _post_all, post, marker))

    def _finishing(self, played: _Played, ends_in: float | None) -> None:
        """Its ``events_when_about_to_finish``, timed from how long it has left."""
        marker = played.sound.about_to_finish
        if marker is None or ends_in is None:
            return
        self._mark(played, max(ends_in - marker.time, 0.0), marker)

    def _over(self, played: _Played, heard: bool) -> tuple[str, ...]:
        """A sound's over: what it posts, if it was heard at all."""
        del self._reporting[played.id]
        for timer in played.markers:
            timer.cancel()
        events = played.sound.events_when_stopped if heard else ()
        recorder = self.machine.recorder
        if recorder is not None and events:
            recorder.sound_finished(played.name)
        return events


class _Playing(_Reporting):
    """The sounds modes play: now or after a delay, remembered while they may still be going."""

    def _new_sounds(self) -> None:
        self.random = random.Random()   # picks from sound pools
        self._picked: dict[str, list[str]] = {}      # what each sound pool has played
        self._sound_ids = count(1)
        # mode -> what it played that may still be going
        self._sounds: dict[str, list[_Played]] = {}
        # the ones with events to post as they're heard, by id, even once their mode has stopped
        self._reporting: dict[int, _Played] = {}
        # mode -> its sounds still waiting on a delay
        self._delayed: dict[str, list[_Waiting]] = {}

    def play_sound(  # smells fine: a game's words for a sound (play_sound's), each by name
        self,
        mode: Mode,
        name: str,
        *,
        volume: float | None = None,
        loops: int | None = None,
        priority: int = 0,
        start_at: float = 0.0,
        delay: float = 0.0,
        max_queue_time: float | None = None,
        fade_in: float | None = None,
        fade_out: float | None = None,
        events_when_played: tuple[str, ...] | None = None,
        events_when_stopped: tuple[str, ...] | None = None,
        mode_end_action: str | None = None,
    ) -> None:
        if mode_end_action not in (None, *MODE_END_ACTIONS):
            actions = " or ".join(MODE_END_ACTIONS)
            raise ConfigError(f"play_sound: mode_end_action is {actions}, not {mode_end_action!r}")
        own = {
            "fade_out": fade_out,
            "events_when_played": events_when_played,
            "events_when_stopped": events_when_stopped,
            "mode_end_action": mode_end_action,
        }
        # explains a missing name now
        sound = self.machine.sounds.resolve(name, self.random, self._picked)
        sound = replace(sound, **{key: value for key, value in own.items() if value is not None})
        asked = {
            "volume": None if volume is None else _times(sound, volume),
            "loops": loops,
            "fade_in": fade_in,
            "max_queue_time": max_queue_time,
        }
        message = _sound_message(sound, name) | {
            **{key: value for key, value in asked.items() if value is not None},
            "priority": sound.priority + priority,
            "start_at": start_at,
        }
        if delay > 0:
            self._play_later(mode, delay, sound, message)
        else:
            self._play(mode, name, sound, message)

    def _play_later(self, mode: Mode, delay: float, sound: Sound, message: dict[str, Any]) -> None:
        waiting = _Waiting(message["name"], sound.name, sound.track)
        waiting.timer = self.machine.clock.call_later(
            delay,
            self._play_delayed,
            mode,
            waiting,
            sound,
            message,
        )
        self._delayed.setdefault(mode.name, []).append(waiting)

    def _play_delayed(
        self,
        mode: Mode,
        waiting: _Waiting,
        sound: Sound,
        message: dict[str, Any],
    ) -> None:
        self._delayed.get(mode.name, []).remove(waiting)
        self._play(mode, waiting.name, sound, message)

    def _play(self, mode: Mode, name: str, sound: Sound, message: dict[str, Any]) -> None:
        played = _Played(next(self._sound_ids), name, sound, message, self.machine.clock.now())
        self.debug_log("Sound %s, for %s", name, mode.name)
        mine = self._sounds.setdefault(mode.name, [])
        mine.append(played)
        # a mode that runs for hours plays thousands; the old ones are long over, but for the ones
        # that loop until they're stopped
        mine[:-MAX_REMEMBERED] = [p for p in mine[:-MAX_REMEMBERED] if p.message["loops"] < 0]
        if "report" in message:
            self._report(played)
        self._send(played.message)

class _Sounding(_Playing):
    """Sounds stopped and turned up or down, and how loud everything plays."""

    # a volume being tried out (maintenance), in place of the setting's
    _trying: float | None = None
    _sent_volume: float | None = None

    def stop_sound(self, mode: Mode, name: str, fade_out: float | None = None) -> None:
        """Stop what a mode played under ``name`` (a sound, or a pool), over ``fade_out`` seconds
        (its own, by default). One that's still waiting on its ``delay`` won't play."""
        delayed = self._delayed.get(mode.name, [])
        for waiting in [w for w in delayed if name in (w.name, w.sound)]:
            delayed.remove(waiting)
            waiting.timer.cancel()

        mine = self._sounds.get(mode.name, [])
        for played in [p for p in mine if name in (p.name, p.sound.name)]:
            mine.remove(played)
            self._stop(played, fade_out)

    def stop_track(self, track: str, fade_out: float | None = None) -> None:
        """Stop every sound on a track, whichever mode played it, over ``fade_out`` seconds (each
        sound's own, by default); and those waiting on their ``delay`` won't play. ``"__all__"``:
        every track (MPF's)."""
        tracks = self._tracks(track)
        for delayed in self._delayed.values():
            self._unwait([w for w in delayed if w.track in tracks], delayed)
        for mine in self._sounds.values():
            for played in [p for p in mine if p.sound.track in tracks]:
                mine.remove(played)
                self._stop(played, fade_out)

    def _tracks(self, track: str) -> set[str]:
        """The track named, or every one for ``"__all__"``."""
        tracks = set(self.machine.sounds.tracks)
        if track == "__all__":
            return tracks
        if track not in tracks:
            names = ", ".join(self.machine.sounds.tracks)
            raise ConfigError(f"There's no sound track named {track!r} ({names})")
        return {track}

    @staticmethod
    def _unwait(waiting: list[_Waiting], delayed: list[_Waiting]) -> None:
        """Sounds waiting on their delay that won't play."""
        for each in waiting:
            delayed.remove(each)
            each.timer.cancel()

    def _stop(self, played: _Played, fade_out: float | None = None) -> None:
        fade = played.sound.fade_out if fade_out is None else fade_out
        self._send({"type": "sound", "action": "stop", "id": played.id, "fade_out": fade})

    def set_sound_volume(self, mode: Mode, name: str, volume: float) -> None:
        """Change how loud what a mode played under ``name`` (a sound, or a pool) is: ``volume``
        times its own."""
        for played in self._sounds.get(mode.name, []):
            if name in (played.name, played.sound.name):
                loud = _times(played.sound, volume)
                played.message["volume"] = loud     # for one that connects late
                self._send(
                    {"type": "sound", "action": "set_volume", "id": played.id, "volume": loud}
                )

    def stop_sounds(self, mode: Mode) -> None:
        """A mode stopped: its sounds stop, or finish the loop they're on (``mode_end_action``)."""
        for waiting in self._delayed.pop(mode.name, []):
            waiting.timer.cancel()
        for played in self._sounds.pop(mode.name, []):
            match played.sound.mode_end_action:
                case "stop":
                    self._stop(played)
                case action:
                    self._send({"type": "sound", "action": action, "id": played.id})

    def volume(self) -> float:
        """How loud everything plays, from 0.0 to 1.0: the ``volume`` setting (MPF's
        ``master_volume``), or the volume being tried out."""
        if self._trying is not None:
            return self._trying
        return float(self.machine.settings.get("volume"))

    def try_volume(self, volume: float | None) -> None:
        """Play everything at this volume for now, without changing the setting (``None``: back to
        the setting's)."""
        self._trying = volume
        self._send_volume()

    def _send_volume(self) -> None:
        volume = self.volume()
        if volume != self._sent_volume:
            self._sent_volume = volume
            self._send({"type": "volume", "volume": volume})

    def playing(self) -> list[dict[str, Any]]:
        """What modes played that may still be going, with how long ago (for a media controller that
        connects late: it starts them partway, and drops the ones that are over)."""
        now = self.machine.clock.now()
        return [
            {**p.message, "elapsed": now - p.at} for mine in self._sounds.values() for p in mine
        ]


class _Telling(_Sounding):
    """What media controllers and dashboards are told: the welcome, the game's state as it
    changes, and everything else as it happens."""

    font: str | None
    fonts: dict[str, Any]
    _clients: list[Callable[[dict[str, Any]], None]]
    _dashboards: list[Callable[[dict[str, Any]], None]]
    _last_state: dict[str, Any] | None = None
    _poller: Any = None

    def _event_posted(self, event: str, kwargs: dict[str, Any]) -> None:
        match event, kwargs:
            case "player_turn_started", {"number": int() as number}:
                self._send({"type": "turn", "number": number})
            case "game_ended", _:
                self._send({"type": "turn", "number": None})
            case str() as name, _ if name.startswith("machine_var_"):
                # the volume setting may have changed
                self._send_volume()
            case _:
                self._player_changed(event, kwargs)

    def _player_changed(self, event: str, kwargs: dict[str, Any]) -> None:
        match event, kwargs:
            case "player_added", {"player": player, "number": int() as number}:
                # a new player's starting values (score 0...) never "change", so send them all
                self._send(
                    {
                        "type": "player",
                        "number": number,
                        "vars": {k: v for k, v in player.vars.items() if _is_jsonable(v)},
                    }
                )
            case str() as name, {"player_num": int() as number, "value": value} if (
                name.startswith("player_") and _is_jsonable(value)
            ):
                self._send(
                    {
                        "type": "player",
                        "number": number,
                        "vars": {name[len("player_") :]: value},
                    }
                )
            case _:
                pass

    def welcome(self) -> dict[str, Any]:
        game = self.machine.game
        players = {
            str(p.number): {k: v for k, v in p.vars.items() if _is_jsonable(v)}
            for p in (game.players if game else [])
        }
        return {
            "type": "welcome",
            "version": protocol.VERSION,
            "displays": {
                name: {"width": d.width, "height": d.height, "is_letterboxed": d.is_letterboxed}
                for name, d in self.displays.items()
            },
            "scenes": dict(self.scenes),
            "font": self.font,
            "fonts": dict(self.fonts),
            "images": dict(self.images),
            "videos": dict(self.videos),
            "shaders": dict(self.shaders),
            "showing": dict(self.showing),
            "overlays": {display: list(names) for display, names in self.overlaying.items()},
            "player": game.player.number if game and game.player else None,
            "players": players,
            **self.machine.sounds.to_data(),
            "playing": self.playing(),
            "values": {name: dict(values) for name, values in self.values.items()},
            "volume": self.volume(),
            "started": self.has_started,
            # its asset files are named under it: a dashboard watching from another computer
            # finds them in its own copy of the game
            "game_dir": str(self.machine.config.game_dir.resolve()),
        }

    def attach(self, receive: Callable[[dict[str, Any]], None], dashboard: bool = False) -> None:
        """Connect an in-process media controller or dashboard (tests). It gets the welcome right
        away."""
        self._add_client(receive, dashboard)

    def _add_client(self, receive: Callable[[dict[str, Any]], None], is_dashboard: bool) -> None:
        self._clients.append(receive)
        welcome = self.welcome()
        if is_dashboard:
            self._dashboards.append(receive)
            state = dashboard.snapshot(self.machine)
            self._last_state = state
            welcome |= {"dashboard": dashboard.layout(self.machine), "state": state}
            if self._poller is None:
                self._poller = self.machine.schedule_interval(self.send_state, STATE_SECONDS)
        receive(welcome)

    def _remove_client(self, receive: Callable[[dict[str, Any]], None]) -> None:
        for clients in (self._clients, self._dashboards):
            if receive in clients:
                clients.remove(receive)

    def send_state(self) -> None:
        """Tell dashboards the machine's state, if it changed since last time."""
        if not self._dashboards:
            return
        state = dashboard.snapshot(self.machine)
        if state != self._last_state:
            self._last_state = state
            for receive in list(self._dashboards):
                receive({"type": "state", **state})

    def _send(self, message: dict[str, Any]) -> None:
        for receive in list(self._clients):
            receive(message)


class _Hearing(_Telling):
    """What media controllers and dashboards say: what's loaded, sounds heard, and (only on the
    simulated platforms) a dashboard's switches, keys and cues."""

    _cueing: Cue | None = None     # a mode's cue, from vuk me's mode list

    def handle(
        self,
        message: dict[str, Any],
        from_dashboard: bool,
        displays: list[str] | None = None,
    ) -> None:
        """A message from a media controller (for ``displays``) or dashboard.

        A media controller says when it has loaded everything, and when a sound with events starts
        and ends. A dashboard's others are acted on
        only on the simulated platforms: a switch change (a click, or a key), an event (a key
        from ``keyboard:``), or a mode's cue (a click in its mode list). Nothing a client sends
        can fire a coil on real hardware.
        """
        match message:
            case {"type": "loaded"}:
                everything = set(self._loading)
                self._loaded(everything if from_dashboard else set(displays or [SOUND_ONLY]))
            case {"type": "sound", "action": str() as action, "id": int() as sound_id}:
                self._heard(sound_id, action, _seconds(message.get("ends_in")))
            case _ if from_dashboard:
                self._dashboard_says(message)
            case _:
                self.debug_log("Ignoring a message from a media controller: %s", message)

    def _dashboard_says(self, message: dict[str, Any]) -> None:
        match message:
            case {"type": "event", "name": str() as name}:
                self._post(name, message.get("params"))
            case {"type": "switch", "name": str() as name, "state": 0 | 1 as state}:
                self._set_switch(name, state)
            case {"type": "cue", "mode": str() as name}:
                self._cue(name)
            case _:
                self.debug_log("Ignoring a message from a media controller: %s", message)

    def _post(self, name: str, params: Any) -> None:
        """A key from ``keyboard:`` posts an event."""
        if not self.machine.is_platform_simulated():
            self.warning_log("Ignoring event %s from the dashboard on real hardware", name)
            return

        self.info_log("Posting %s from the dashboard's keyboard", name)
        posted = mapping(params)
        if self.machine.recorder is not None:
            self.machine.recorder.event(name, posted)
        self.machine.events.post(name, **posted)

    def _set_switch(self, name: str, state: int) -> None:
        if not self.machine.is_platform_simulated():
            self.warning_log(
                "Ignoring switch %s from the dashboard: switches come from the hardware",
                name,
            )
        elif name not in self.machine.switches.switches:
            self.warning_log("Ignoring switch %s from the dashboard: no such switch", name)
        else:
            self.machine.set_switch(name, state)

    def _cue(self, name: str) -> None:
        """Run a mode's cue (a click in vuk me's mode list), one at a time."""
        if not self.machine.is_platform_simulated():
            self.warning_log("Ignoring a cue for %s: switches come from the hardware", name)
        elif name not in self.machine.modes.modes:
            self.warning_log("Ignoring a cue for %s: no such mode", name)
        elif self._cueing is not None and self._cueing.is_running:
            self.warning_log("Ignoring a cue for %s: still cueing %s", name, self._cueing.target)
        else:
            self._cueing = Cue(self.machine)
            self._cueing.run(name)


class _Screenshotting(_Hearing):
    """Screenshots of the windows the media controllers and dashboard draw, for whoever can't see
    them: a coding agent, through ``vuk with``."""

    _taken: list[str]
    _expected = 0                           # windows' replies still to come
    _waiting: asyncio.Future[None] | None = None

    async def screenshots(self, folder: str | Path | None = None) -> list[Path]:
        """Every window, as it's next drawn, saved as a PNG in ``folder`` (default:
        ``data/screenshots/``, in the game's folder): each display's as ``<display>.png``, the
        dashboard's as ``dashboard.png``. Their paths, once each has said, or after
        ``SCREENSHOT_SECONDS``: none, with nothing connected to draw."""
        if not self._clients:
            return []

        self._taken, self._expected = [], len(self._clients)
        self._waiting = asyncio.get_running_loop().create_future()
        self._send({"type": "screenshot", "folder": str(self._screenshots_folder(folder))})
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._waiting, SCREENSHOT_SECONDS)
        self._waiting = None
        return sorted(Path(path) for path in self._taken)

    def _screenshots_folder(self, folder: str | Path | None) -> Path:
        if folder is None:
            return self.machine.config.game_dir.resolve() / "data" / "screenshots"
        return Path(folder).resolve()

    def handle(
        self,
        message: dict[str, Any],
        from_dashboard: bool,
        displays: list[str] | None = None,
    ) -> None:
        match message:
            case {"type": "screenshots", "paths": list()}:
                self._screenshots_taken(cast(list[Any], message["paths"]))
            case _:
                super().handle(message, from_dashboard, displays)

    def _screenshots_taken(self, paths: list[Any]) -> None:
        self._taken += [str(path) for path in paths]
        self._expected -= 1
        if self._expected <= 0 and self._waiting is not None and not self._waiting.done():
            self._waiting.set_result(None)


class MediaServer(_Screenshotting):
    """Tracks what each display shows and keeps media controllers up to date."""

    _server: asyncio.Server | None = None

    def __init__(
        self,
        machine: Machine,
        displays: dict[str, DisplayConfig],
        port: int,
        font: str | None = None,
    ):
        self.machine, self.displays, self.port = machine, displays, port
        self.font = font   # media: font: the default for every text
        self._find_assets(machine.config.game_dir)
        self._new_screens()
        self._new_sounds()
        self._clients, self._dashboards, self._loading = [], [], set()
        self.configure_logging("media")
        machine.events.monitors.append(self._event_posted)

    def _find_assets(self, game_dir: Path) -> None:
        """assets/fonts/: name -> file and family; assets/images/: name -> file and size;
        assets/videos/: the same; assets/shaders/: name -> file."""
        self.fonts = fonts.to_data(game_dir)
        self.images, self.videos = images.to_data(game_dir), videos.to_data(game_dir)
        self.shaders = shaders.to_data(game_dir)

    async def serve(self) -> None:
        """Listen for media controllers. A port that's taken ends the run with one line, saying
        what holds it."""
        try:
            self._server = await asyncio.start_server(
                self._connection,
                "127.0.0.1",
                self.port,
                limit=protocol.LINE_LIMIT,
            )
        except OSError as e:
            if e.errno != errno.EADDRINUSE:
                raise
            raise ports.taken(self.port) from None
        self.info_log("Media controllers can connect on 127.0.0.1:%s", self.port)

    async def _connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        def receive(message: dict[str, Any]) -> None:
            writer.write(protocol.encode(message))

        try:
            if (hello := await self._hello(reader, writer)) is not None:
                await self._listen(reader, hello, receive)
        except (ConnectionError, ValueError) as e:
            self.warning_log("Media controller connection failed: %s", e)
        finally:
            self._remove_client(receive)
            writer.close()
            self.info_log("Media controller disconnected")

    async def _hello(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> dict[str, Any] | None:
        """A media controller's hello, or None if it closed first or isn't one this speaks to."""
        first = await reader.readline()
        if not first:
            writer.close()     # closed before a hello: vuk me --from seeing its tunnel's up
            return None
        hello = protocol.decode(first)
        if hello.get("type") != "hello" or hello.get("version") != protocol.VERSION:
            self.warning_log("Refusing a media controller: %s", hello)
            writer.close()
            return None
        return hello

    async def _listen(
        self,
        reader: asyncio.StreamReader,
        hello: dict[str, Any],
        receive: Callable[[dict[str, Any]], None],
    ) -> None:
        is_dashboard = hello.get("dashboard") is True
        # vuk me --from: it only watches, so nothing it sends counts (sounds it heard
        # included: the machine's own media controller says when a sound ends)
        is_watching = is_dashboard and hello.get("watch") is True
        names: list[Any] = hello.get("displays") or []
        displays = [str(name) for name in names]
        self.info_log(_greeting(hello, is_dashboard, is_watching))
        self._add_client(receive, is_dashboard)
        while line := await reader.readline():
            if not is_watching:
                self.handle(protocol.decode(line), is_dashboard, displays)

    def stop(self) -> None:
        self._send({"type": "bye"})
        if self._server:
            self._server.close()


def _greeting(hello: dict[str, Any], is_dashboard: bool, is_watching: bool) -> str:
    if is_watching:
        return "A dashboard is watching"
    who = "Dashboard" if is_dashboard else "Media controller"
    return f"{who} connected: displays {hello.get('displays')}"


def _times(sound: Sound, volume: float) -> float:
    """The sound's own volume times ``volume`` (mpf-mc #333), and never past full."""
    return min(sound.volume * volume, 1.0)


def _sound_message(sound: Sound, name: str) -> dict[str, Any]:
    """What a media controller is told to play: ``name`` is what the mode asked for (a sound, or a
    pool)."""
    message: dict[str, Any] = {
        "type": "sound",
        "action": "play",
        "sound": sound.name,
        "name": name,
        "track": sound.track,
        "volume": sound.volume,
        "loops": sound.loops,
        "priority": sound.priority,
        "start_at": 0.0,
        "loop_start_at": sound.loop_start_at,
        "fade_in": sound.fade_in,
        "max_queue_time": sound.max_queue_time,
        "ducking": None if sound.ducking is None else asdict(sound.ducking),
    }
    if sound.simultaneous_limit is not None:
        message |= {
            "simultaneous_limit": sound.simultaneous_limit,
            "stealing_method": sound.stealing_method,
        }
    if sound.events_when_played or sound.events_when_stopped or sound.markers or (
        sound.about_to_finish
    ):
        message["report"] = True
    return message


def _post_all(post: Callable[..., Any], marker: Any) -> None:
    """A marker's events, as the sound gets to it."""
    for event in marker.events:
        post(event)


def _seconds(value: Any) -> float | None:
    """A number of seconds from a media controller, if it sent one."""
    match value:
        case int() | float() if not isinstance(value, bool):
            return float(value)
        case _:
            return None
