"""Sounds: what the machine can play, from ``assets/sounds/`` and MPF's sound sections.

- **Every file in ``assets/sounds/``** is a sound, named by its file name
  without the extension (``assets/sounds/explosion.ogg`` is ``explosion``). In
  a folder named for a track, it plays on that track
  (``assets/sounds/music/theme.ogg``).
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
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from vukery.core.errors import ConfigError
from vukery.core.shows import seconds
from vukery.core.yaml_values import mapping, names

NUMBERED = re.compile(r"(.*[^-_\d])[-_]?\d+")      # rev1, rev-1 or rev_1: one of the pool rev
# without sound_system: tracks:, these. A sound plays on effects unless it says otherwise
DEFAULT_TRACKS = ("music", "effects")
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
}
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
            try:
                number = 10 ** (float(text.strip()[:-2]) / 20)
            except ValueError:
                raise ConfigError(f"{where}: {value!r} isn't a volume (e.g. 0.5 or -5db)") from None
        case _:
            raise ConfigError(f"{where}: {value!r} isn't a volume (e.g. 0.5 or -5db)")
    if not 0 <= number <= 1:
        raise ConfigError(f"{where}: a volume is from 0.0 to 1.0, not {value!r}")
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
    """While a sound plays, turn another track down (MPF's ``ducking:``)."""

    target: str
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

    @classmethod
    def load(
        cls,
        game_dir: Path,
        system: dict[str, Any],
        sounds: dict[str, Any],
        pools: dict[str, Any],
    ) -> Sounds:
        _unsupported(system, SYSTEM_SETTINGS, "sound_system")
        tracks = {
            name: _track(str(name), mapping(entry, f"sound_system: tracks: {name}"))
            for name, entry in mapping(system.get("tracks"), "sound_system: tracks").items()
        }
        if not tracks:
            tracks = {name: Track(name) for name in DEFAULT_TRACKS}
        for name, entry in mapping(system.get("tracks"), "sound_system: tracks").items():
            where = f"sound_system: tracks: {name}: ducking"
            if (ducking := mapping(entry, where).get("ducking")) is not None:
                ducks = _ducking(mapping(ducking, where), where, tracks)
                tracks[str(name)] = replace(tracks[str(name)], ducking=ducks)
        default_track = next(
            (name for name in ("effects", "sfx") if name in tracks),     # sfx: an MPF game's
            next(iter(tracks)),
        )
        folder = game_dir / "assets" / "sounds"
        files = _files(folder, tracks)
        found = {
            name: Sound(name, str(path), _track_of(path, folder, default_track))
            for name, path in files.items()
        }
        for name, entry in sounds.items():
            found[str(name)] = _sound(
                str(name),
                mapping(entry, f"sounds: {name}"),
                folder,
                files,
                tracks,
                default_track,
            )
        found = {
            name: replace(sound, ducking=sound.ducking or tracks[sound.track].ducking)
            for name, sound in found.items()
        }
        loaded = cls(tracks, found, _numbered(found))
        for name, entry in pools.items():
            loaded.pools[str(name)] = _pool(
                str(name),
                mapping(entry, f"sound_pools: {name}"),
                loaded,
            )
        return loaded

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

        already = picked.setdefault(name, [])
        match pool.type:
            case "sequence":
                if len(already) == len(pool.sounds):
                    already.clear()
                pick = pool.sounds[len(already)]
            case "random_force_next":
                pick = pool.pick(rng, without=already)
                already.clear()          # only the last one sits out
            case "random_force_all":
                if set(already) >= set(pool.sounds):
                    already.clear()
                pick = pool.pick(rng, without=already)
            case _:
                return self.sounds[pool.pick(rng)]

        already.append(pick)
        return self.sounds[pick]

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
        if path.suffix.lower() not in AUDIO_FILES:
            continue
        if path.parent != folder and path.parent.name not in tracks:
            raise ConfigError(
                f"assets/sounds/{path.parent.name}/: a folder there is a track's, and there's none "
                f"by that name (sound_system: tracks: {', '.join(tracks)})"
            )
        if path.stem in files and path.parent != files[path.stem].parent:
            raise ConfigError(f"assets/sounds/: there are two sounds named {path.stem}")
        files[path.stem] = path
    return files


def _track_of(path: Path, folder: Path, default_track: str) -> str:
    return default_track if path.parent == folder else path.parent.name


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


def _sound(
    name: str,
    data: dict[str, Any],
    folder: Path,
    files: dict[str, Path],
    tracks: dict[str, Track],
    default_track: str,
) -> Sound:
    where = f"sounds: {name}"
    _unsupported(data, SOUND_SETTINGS, where)
    file = data.get("file")
    if file is not None:
        path = folder / str(file)
        if not path.is_file():
            raise ConfigError(f"{where}: no file {file!r} in assets/sounds/")
    elif name in files:
        path = files[name]
    else:
        raise ConfigError(f"{where}: no file named {name} in assets/sounds/ (or give it a file:)")
    track = str(data.get("track", _track_of(path, folder, default_track)))
    if track not in tracks:
        raise ConfigError(
            f"{where}: no track named {track!r} (sound_system: tracks: {', '.join(tracks)})"
        )
    action = str(data.get("mode_end_action", "stop_looping"))
    if action not in MODE_END_ACTIONS:
        raise ConfigError(
            f"{where}: mode_end_action is {' or '.join(MODE_END_ACTIONS)}, not {action!r}"
        )
    queue = data.get("max_queue_time")
    limit = data.get("simultaneous_limit")
    if limit is not None and (not isinstance(limit, int) or isinstance(limit, bool) or limit < 1):
        raise ConfigError(f"{where}: simultaneous_limit must be 1 or more, not {limit!r}")
    stealing = str(data.get("stealing_method", "oldest"))
    if stealing not in STEALING_METHODS:
        raise ConfigError(
            f"{where}: stealing_method is {', '.join(STEALING_METHODS)}, not {stealing!r}"
        )
    ducking = (
        mapping(data.get("ducking"), f"{where}: ducking")
        if data.get("ducking") is not None
        else None
    )
    return Sound(
        name,
        str(path),
        track,
        _volume(data.get("volume", 0.5), f"{where}: volume"),
        int(data.get("priority", 0)),
        int(data.get("loops", 0)),
        seconds(data.get("loop_start_at", 0), f"{where}: loop_start_at"),
        None if queue is None else seconds(queue, f"{where}: max_queue_time"),
        action,
        None if ducking is None else _ducking(ducking, f"{where}: ducking", tracks),
        limit,
        stealing,
        seconds(data.get("fade_in", 0), f"{where}: fade_in"),
        seconds(data.get("fade_out", 0), f"{where}: fade_out"),
        names(data.get("events_when_played"), f"{where}: events_when_played"),
        names(data.get("events_when_stopped"), f"{where}: events_when_stopped"),
    )


def _ducking(data: dict[str, Any], where: str, tracks: dict[str, Track]) -> Ducking:
    _unsupported(data, DUCKING_SETTINGS, where)
    target = str(data.get("target", ""))
    if target not in tracks:
        raise ConfigError(f"{where}: target must be a track ({', '.join(tracks)}), not {target!r}")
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
    kind = str(data.get("type", "random"))
    if kind not in POOL_TYPES:
        raise ConfigError(f"{where}: type {kind!r} isn't supported yet ({', '.join(POOL_TYPES)})")
    entries: list[Any] = data.get("sounds") or []
    if isinstance(entries, str):
        entries = [part.strip() for part in entries.split(",")]
    members: list[str] = []
    weights: list[int] = []
    for entry in entries:
        sound, _, weight = str(entry).partition("|")
        if sound not in loaded.sounds:
            raise ConfigError(f"{where}: no sound named {sound!r}")
        members.append(sound)
        weights.append(int(weight) if weight else 1)
    if not members and name in loaded.pools:      # numbered files: the pool they already are
        return replace(loaded.pools[name], type=kind)
    if not members:
        raise ConfigError(f"{where}: list its sounds")
    return Pool(name, tuple(members), tuple(weights), kind)
