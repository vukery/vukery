"""Sounds: what the machine can play, from ``assets/sounds/`` and MPF's sound sections.

- **Every file in ``assets/sounds/``** is a sound, named by its file name
  without the extension (``assets/sounds/explosion.ogg`` is ``explosion``). In
  a folder named for a track, it plays on that track
  (``assets/sounds/music/theme.ogg``).
- **vukery's own sounds** (``mystery_tick``) are there for a game that plays them (a mystery that
  spins), unless it has a file by the same name.
- **Numbered files are a pool:** ``rev1.ogg`` and ``rev2.ogg`` are the pool
  ``rev``, which plays one of them at random.
- **``sounds:``** gives a sound settings, or a name of its own for a file
  (MPF's section: ``file``, ``track``, ``volume``, ``priority``, ``loops``,
  ``loop_start_at``, ``fade_in``, ``fade_out``, ``max_queue_time``, ``simultaneous_limit``,
  ``stealing_method``, ``mode_end_action``, ``ducking``, ``events_when_played``,
  ``events_when_stopped``).
- **``sound_pools:``** groups sounds; playing a pool plays one of them
  (``type: random``, ``random_force_next``, ``random_force_all`` or ``sequence``; ``name|3``
  weighs a random pick).
- **``sound_system: tracks:``** are the channels sounds play on, each with a
  volume and how many sounds it plays at once (``simultaneous_sounds``).

The engine decides what to play (a pool's pick, delays, what stops when a
mode stops) and tells the media controller, which mixes: track limits,
priorities, queueing, loops and ducking, since those depend on how long each
sound is.
"""

import random
import re
from collections.abc import Collection
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from vukery.core.assets import missing
from vukery.core.errors import ConfigError
from vukery.core.shows import seconds
from vukery.core.yaml_values import mapping, names

if TYPE_CHECKING:
    from vukery.core.config import GameConfig

NUMBERED = re.compile(r"(.*[^-_\d])[-_]?\d+")      # rev1, rev-1 or rev_1: one of the pool rev
# without sound_system: tracks:, these. A sound plays on effects unless it says otherwise
DEFAULT_TRACKS = ("music", "effects")
# vukery's own sounds (a mystery's spin): a game has them too, unless it has its own by the name
OWN_SOUNDS = Path(__file__).parents[1] / "assets" / "sounds"
AUDIO_FILES = (".ogg", ".wav", ".mp3", ".flac", ".m4a", ".aac")
MODE_END_ACTIONS = ("stop", "stop_looping")
POOL_TYPES = ("random", "random_force_next", "random_force_all", "sequence")
SOUND_SETTINGS = {
    "file",
    "track",
    "volume",
    "priority",
    "loops",
    "loop_start_at",
    "fade_in",
    "fade_out",
    "max_queue_time",
    "simultaneous_limit",
    "stealing_method",
    "mode_end_action",
    "ducking",
    "events_when_played",
    "events_when_stopped",
    "markers",
    "events_when_about_to_finish",
    "about_to_finish_time",
}
MARKER_SETTINGS = {"time", "events"}
STEALING_METHODS = ("oldest", "newest", "skip")
DUCKING_SETTINGS = {"target", "attack", "attenuation", "release_point", "release"}
TRACK_SETTINGS = {"volume", "simultaneous_sounds", "is_preloaded", "ducking"}
POOL_SETTINGS = {"sounds", "type", "track"}
# the last three: pyglet picks these itself
SYSTEM_SETTINGS = {"tracks", "buffer", "frequency", "channels"}


def _volume(value: Any, where: str) -> float:
    """``0.5``, or decibels as MPF writes them: ``-5db`` (a gain: 0 dB is full volume)."""
    match value:
        case bool():
            raise ConfigError(f"{where}: expected a volume, got {value!r}")
        case int() | float():
            number = float(value)
        case str() as text if text.strip().lower().endswith("db"):
            number = _decibels(text, where)
        case _:
            raise ConfigError(f"{where}: {value!r} isn't a volume (e.g. 0.5 or -5db)")
    return _audible(number, value, where)


def _decibels(text: str, where: str) -> float:
    """``-5db``: a gain, so 0 dB is full volume."""
    try:
        return 10 ** (float(text.strip()[:-2]) / 20)
    except ValueError:
        raise ConfigError(f"{where}: {text!r} isn't a volume (e.g. 0.5 or -5db)") from None


def _audible(number: float, value: Any, where: str) -> float:
    if not 0 <= number <= 1:
        raise ConfigError(
            f"{where}: a volume is from 0.0 to 1.0, not {value!r} (1.0 is the file as it was "
            "recorded: to play it louder, make the file louder)"
        )
    return number


def _unsupported(data: dict[str, Any], known: set[str], where: str) -> None:
    unknown = sorted(set(data) - known)
    if unknown:
        raise ConfigError(f"{where}: not supported yet: {', '.join(unknown)}")


@dataclass(frozen=True)
class Track:
    name: str
    volume: float = 0.5
    simultaneous_sounds: int = 8
    # load its sounds as the machine starts, not when first played
    is_preloaded: bool = True
    # what its sounds turn down while they play, unless they have their own
    ducking: Ducking | None = None


@dataclass(frozen=True)
class Ducking:
    """While a sound plays, turn other tracks down (MPF's ``ducking:``)."""

    target: tuple[str, ...]       # the tracks: one, or several (``music, levelup``)
    attack: float = 0.01          # seconds to turn it down
    attenuation: float = 1.0      # how far down: a volume (0.5) or decibels (-5db)
    release_point: float = 0.0    # seconds before the sound ends to start turning it back up
    release: float = 0.01         # seconds to turn it back up


@dataclass(frozen=True)
class Sound:
    name: str
    file: str                     # the full path
    track: str
    volume: float = 0.5
    priority: int = 0
    loops: int = 0                # 0 plays once, -1 forever, 2 plays three times
    # where each loop goes back to, in seconds: what's before that is only heard the first time
    loop_start_at: float = 0.0
    # how long it may wait for its track; None: as long as it takes
    max_queue_time: float | None = None
    mode_end_action: str = "stop_looping"
    ducking: Ducking | None = None
    # how many of it play at once; None: as many as the track allows
    simultaneous_limit: int | None = None
    # one more than the limit: stop the oldest or newest copy, or skip
    stealing_method: str = "oldest"
    fade_in: float = 0.0          # seconds to come up to its volume as it starts
    fade_out: float = 0.0         # seconds to go quiet when it's stopped (not when it ends)
    # posted as it's heard starting, and once it's over
    events_when_played: tuple[str, ...] = ()
    events_when_stopped: tuple[str, ...] = ()
    # events posted so many seconds in, as it's first heard (MPF's markers)
    markers: tuple[Marker, ...] = ()
    # posted this long before it ends by itself (MPF's about_to_finish): the next part cued
    about_to_finish: Marker | None = None


@dataclass(frozen=True)
class Marker:
    """A time in a sound, in seconds from the start of its file, and the events posted as it's
    heard getting there (MPF's ``markers:``): music handing over to its next part. For its
    ``about_to_finish``, the time is before its end."""

    time: float
    events: tuple[str, ...]


@dataclass(frozen=True)
class Pool:
    name: str
    sounds: tuple[str, ...]
    weights: tuple[int, ...]
    type: str = "random"

    def pick(self, rng: random.Random, without: Collection[str] = ()) -> str:
        """One of its sounds at random, by weight, leaving out ``without`` (unless that's all of
        them)."""
        weighed = list(zip(self.sounds, self.weights, strict=True))
        left = [(sound, weight) for sound, weight in weighed if sound not in without] or weighed
        sounds, weights = zip(*left, strict=True)
        return rng.choices(sounds, weights=weights)[0]


@dataclass
class Sounds:
    tracks: dict[str, Track]
    sounds: dict[str, Sound]
    pools: dict[str, Pool]
    own: dict[str, Sound] = field(default_factory=dict[str, Sound])   # vukery's, if it plays them

    @classmethod
    def load(cls, config: GameConfig) -> Sounds:
        """The machine's sounds, from its ``assets/sounds/`` and its config. A file the config names
        that isn't there stands in as silence, outside production."""
        system = config.section("sound_system")
        _unsupported(system, SYSTEM_SETTINGS, "sound_system")
        library = _library(config, _tracks(mapping(system.get("tracks"), "sound_system: tracks")))
        found = library.sounds(config.section("sounds"))
        own = _own(library.tracks[library.default_track])
        loaded = cls(library.tracks, found, _numbered(found), own)
        for name, entry in config.section("sound_pools").items():
            loaded.pools[str(name)] = _pool(
                str(name),
                mapping(entry, f"sound_pools: {name}"),
                loaded,
            )
        return loaded

    def use_own(self, *names: str) -> None:
        """vukery's own sounds, for a game that plays them and has none by their names."""
        for name in names:
            if name not in self.sounds and name in self.own:
                self.sounds[name] = self.own[name]

    def resolve(self, name: str, rng: random.Random, picked: dict[str, list[str]]) -> Sound:
        """The sound to play for ``name``: the sound itself, or a pool's pick. ``picked`` keeps
        what each pool has played, for the types that care."""
        if name in self.sounds:
            return self.sounds[name]
        pool = self.pools.get(name)
        if pool is None:
            raise ConfigError(
                f"No sound or sound pool named {name!r} (sounds are the files in assets/sounds/, "
                "plus sounds: and sound_pools:)"
            )
        return self.sounds[_pick(pool, rng, picked.setdefault(name, []))]

    def to_data(self) -> dict[str, Any]:
        """What a media controller needs: the tracks, and each sound's file."""
        return {
            "tracks": {
                name: {
                    "name": track.name,
                    "volume": track.volume,
                    "simultaneous_sounds": track.simultaneous_sounds,
                    "is_preloaded": track.is_preloaded,
                }
                for name, track in self.tracks.items()
            },
            "sounds": {
                name: {"file": sound.file, "track": sound.track}
                for name, sound in self.sounds.items()
            },
        }


def _own(track: Track) -> dict[str, Sound]:
    """vukery's own sounds, on the default track."""
    return {
        name: Sound(name, str(path), track.name, ducking=track.ducking)
        for name, path in _files(OWN_SOUNDS, {}).items()
    }


def _track(name: str, data: dict[str, Any]) -> Track:
    where = f"sound_system: tracks: {name}"
    _unsupported(data, TRACK_SETTINGS, where)
    limit = int(data.get("simultaneous_sounds", 8))
    if limit < 1:
        raise ConfigError(f"{where}: simultaneous_sounds must be 1 or more")
    return Track(
        name,
        _volume(data.get("volume", 0.5), f"{where}: volume"),
        limit,
        bool(data.get("is_preloaded", True)),
    )


def _files(folder: Path, tracks: dict[str, Track]) -> dict[str, Path]:
    """The audio files in ``assets/sounds/`` and in its folders (one for each track), by name."""
    files: dict[str, Path] = {}
    if not folder.is_dir():
        return files
    for path in sorted([*folder.iterdir(), *folder.glob("*/*")]):
        if path.suffix.lower() in AUDIO_FILES:
            _check_file(path, folder, tracks, files)
            files[path.stem] = path
    return files


def _check_file(path: Path, folder: Path, tracks: dict[str, Track], files: dict[str, Path]) -> None:
    if path.parent != folder and path.parent.name not in tracks:
        raise ConfigError(
            f"assets/sounds/{path.parent.name}/: a folder there is a track's, and there's none "
            f"by that name (sound_system: tracks: {', '.join(tracks)})"
        )
    if path.stem in files and path.parent != files[path.stem].parent:
        raise ConfigError(f"assets/sounds/: there are two sounds named {path.stem}")


def _numbered(sounds: dict[str, Sound]) -> dict[str, Pool]:
    """The pools numbered sounds make: ``rev1`` and ``rev2`` are ``rev``."""
    members: dict[str, list[str]] = {}
    for name in sounds:
        if match := NUMBERED.fullmatch(name):
            members.setdefault(match[1], []).append(name)
    return {
        name: Pool(name, tuple(numbered), (1,) * len(numbered))
        for name, numbered in members.items()
        if len(numbered) > 1 and name not in sounds
    }


@dataclass(frozen=True)
class _Library:
    """Where a game's sounds are: the folder, its files by name, the tracks, and the track for a
    file in the folder itself (not in a track's folder)."""

    folder: Path
    files: dict[str, Path]
    tracks: dict[str, Track]
    default_track: str
    will_stand_in: bool = False      # a file that isn't there: silence, and a warning

    def sounds(self, configured: dict[str, Any]) -> dict[str, Sound]:
        """Every file a sound, and the ``sounds:`` config's, each with its track's ducking unless
        it has its own."""
        found = {
            name: Sound(name, str(path), self.track_of(path)) for name, path in self.files.items()
        }
        for name, entry in configured.items():
            found[str(name)] = _sound(str(name), mapping(entry, f"sounds: {name}"), self)
        return {
            name: replace(sound, ducking=sound.ducking or self.tracks[sound.track].ducking)
            for name, sound in found.items()
        }

    def track_of(self, path: Path) -> str:
        return self.default_track if path.parent == self.folder else path.parent.name

    def path(self, name: str, file: Any, where: str) -> Path:
        """A sound's file: the one it names, or the one named for it."""
        if file is not None:
            path = self.folder / str(file)
            if not path.is_file():
                missing(f"{where}: no file {file!r} in assets/sounds/", self.will_stand_in)
            return path
        if name in self.files:
            return self.files[name]
        missing(
            f"{where}: no file named {name} in assets/sounds/ (or give it a file:)",
            self.will_stand_in,
        )
        return self.folder / name

    def track(self, data: dict[str, Any], path: Path, where: str) -> str:
        track = str(data.get("track", self.track_of(path)))
        if track not in self.tracks:
            known = ", ".join(self.tracks)
            raise ConfigError(f"{where}: no track named {track!r} (sound_system: tracks: {known})")
        return track


def _library(config: GameConfig, tracks: dict[str, Track]) -> _Library:
    """Where the machine's sounds are, and whether a missing file stands in (outside
    production)."""
    default_track = next(
        (name for name in ("effects", "sfx") if name in tracks),     # sfx: an MPF game's
        next(iter(tracks)),
    )
    folder = config.game_dir / "assets" / "sounds"
    will_stand_in = config.environment != "production"
    return _Library(folder, _files(folder, tracks), tracks, default_track, will_stand_in)


def _tracks(entries: dict[str, Any]) -> dict[str, Track]:
    """The ``sound_system: tracks:`` (music and effects, without any), and what each ducks."""
    tracks = {
        name: _track(str(name), mapping(entry, f"sound_system: tracks: {name}"))
        for name, entry in entries.items()
    }
    if not tracks:
        tracks = {name: Track(name) for name in DEFAULT_TRACKS}
    for name, entry in entries.items():
        where = f"sound_system: tracks: {name}: ducking"
        if (ducking := mapping(entry, where).get("ducking")) is not None:
            ducks = _ducking(mapping(ducking, where), where, tracks)
            tracks[str(name)] = replace(tracks[str(name)], ducking=ducks)
    return tracks


def _sound(name: str, data: dict[str, Any], library: _Library) -> Sound:
    where = f"sounds: {name}"
    _unsupported(data, SOUND_SETTINGS, where)
    path = library.path(name, data.get("file"), where)
    queue, ducking = data.get("max_queue_time"), data.get("ducking")
    return Sound(
        name,
        str(path),
        library.track(data, path, where),
        _volume(data.get("volume", 0.5), f"{where}: volume"),
        int(data.get("priority", 0)),
        int(data.get("loops", 0)),
        seconds(data.get("loop_start_at", 0), f"{where}: loop_start_at"),
        None if queue is None else seconds(queue, f"{where}: max_queue_time"),
        _mode_end_action(data, where),
        None if ducking is None else _sound_ducking(ducking, where, library.tracks),
        _simultaneous_limit(data.get("simultaneous_limit"), where),
        _stealing_method(data, where),
        seconds(data.get("fade_in", 0), f"{where}: fade_in"),
        seconds(data.get("fade_out", 0), f"{where}: fade_out"),
        names(data.get("events_when_played"), f"{where}: events_when_played"),
        names(data.get("events_when_stopped"), f"{where}: events_when_stopped"),
        _markers(data.get("markers"), where),
        _about_to_finish(data, where),
    )


def _about_to_finish(data: dict[str, Any], where: str) -> Marker | None:
    """``events_when_about_to_finish``, ``about_to_finish_time`` seconds before it ends."""
    events = names(data.get("events_when_about_to_finish"), f"{where}: events_when_about_to_finish")
    if not events:
        return None
    before = seconds(data.get("about_to_finish_time", 0), f"{where}: about_to_finish_time")
    return Marker(before, events)


def _markers(entries: Any, where: str) -> tuple[Marker, ...]:
    """MPF's ``markers:``, each a ``time`` and its ``events``."""
    match entries:
        case None:
            return ()
        case list():
            each = cast(list[Any], entries)
            return tuple(_marker(mapping(entry, f"{where}: markers"), where) for entry in each)
        case _:
            raise ConfigError(f"{where}: markers is a list, each with a time and its events")


def _marker(data: dict[str, Any], where: str) -> Marker:
    _unsupported(data, MARKER_SETTINGS, f"{where}: markers")
    events = names(data.get("events"), f"{where}: markers: events")
    if "time" not in data or not events:
        raise ConfigError(f"{where}: a marker has a time and its events")
    return Marker(seconds(data["time"], f"{where}: markers: time"), events)


def _mode_end_action(data: dict[str, Any], where: str) -> str:
    action = str(data.get("mode_end_action", "stop_looping"))
    if action not in MODE_END_ACTIONS:
        raise ConfigError(
            f"{where}: mode_end_action is {' or '.join(MODE_END_ACTIONS)}, not {action!r}"
        )
    return action


def _simultaneous_limit(limit: Any, where: str) -> int | None:
    if limit is not None and (not isinstance(limit, int) or isinstance(limit, bool) or limit < 1):
        raise ConfigError(f"{where}: simultaneous_limit must be 1 or more, not {limit!r}")
    return limit


def _stealing_method(data: dict[str, Any], where: str) -> str:
    stealing = str(data.get("stealing_method", "oldest"))
    if stealing not in STEALING_METHODS:
        raise ConfigError(
            f"{where}: stealing_method is {', '.join(STEALING_METHODS)}, not {stealing!r}"
        )
    return stealing


def _sound_ducking(ducking: Any, where: str, tracks: dict[str, Track]) -> Ducking:
    return _ducking(mapping(ducking, f"{where}: ducking"), f"{where}: ducking", tracks)


def _ducking(data: dict[str, Any], where: str, tracks: dict[str, Track]) -> Ducking:
    _unsupported(data, DUCKING_SETTINGS, where)
    target = names(data.get("target"), f"{where}: target")
    if not target or not set(target) <= set(tracks):
        raise ConfigError(
            f"{where}: target must be tracks ({', '.join(tracks)}), not {', '.join(target)!r}"
        )
    return Ducking(
        target,
        seconds(data.get("attack", 0.01), f"{where}: attack"),
        _volume(data.get("attenuation", 1.0), f"{where}: attenuation"),
        seconds(data.get("release_point", 0), f"{where}: release_point"),
        seconds(data.get("release", 0.01), f"{where}: release"),
    )


def _pool(name: str, data: dict[str, Any], loaded: Sounds) -> Pool:
    where = f"sound_pools: {name}"
    _unsupported(data, POOL_SETTINGS, where)
    kind = _pool_type(data, where)
    members, weights = _members(data.get("sounds") or [], loaded, where)
    if not members and name in loaded.pools:      # numbered files: the pool they already are
        return replace(loaded.pools[name], type=kind)
    if not members:
        raise ConfigError(f"{where}: list its sounds")
    return Pool(name, tuple(members), tuple(weights), kind)


def _pool_type(data: dict[str, Any], where: str) -> str:
    kind = str(data.get("type", "random"))
    if kind not in POOL_TYPES:
        raise ConfigError(f"{where}: type {kind!r} isn't supported yet ({', '.join(POOL_TYPES)})")
    return kind


def _members(entries: Any, loaded: Sounds, where: str) -> tuple[list[str], list[int]]:
    """A pool's sounds, and how often each is picked: ``rev1|2`` twice as often."""
    if isinstance(entries, str):
        entries = [part.strip() for part in entries.split(",")]
    listed: list[Any] = entries
    members = [_member(str(entry), loaded, where) for entry in listed]
    return [sound for sound, _ in members], [weight for _, weight in members]


def _member(entry: str, loaded: Sounds, where: str) -> tuple[str, int]:
    sound, _, weight = entry.partition("|")
    if sound not in loaded.sounds:
        raise ConfigError(f"{where}: no sound named {sound!r}")
    return sound, int(weight) if weight else 1


def _pick(pool: Pool, rng: random.Random, already: list[str]) -> str:
    """A pool's next sound, as its type picks: ``already`` is what it's played."""
    match pool.type:
        case "sequence":
            return _in_turn(pool, already)
        case "random_force_next":
            return _not_again(pool, rng, already)
        case "random_force_all":
            return _each_once(pool, rng, already)
        case _:
            return pool.pick(rng)


def _in_turn(pool: Pool, already: list[str]) -> str:
    if len(already) == len(pool.sounds):
        already.clear()
    already.append(pool.sounds[len(already)])
    return already[-1]


def _not_again(pool: Pool, rng: random.Random, already: list[str]) -> str:
    """Only the last one sits out."""
    pick = pool.pick(rng, without=already)
    already[:] = [pick]
    return pick


def _each_once(pool: Pool, rng: random.Random, already: list[str]) -> str:
    """Each one once, before any plays again."""
    if set(already) >= set(pool.sounds):
        already.clear()
    already.append(pool.pick(rng, without=already))
    return already[-1]
