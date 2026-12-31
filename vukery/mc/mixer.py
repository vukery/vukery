"""The media controller's mixer: which sounds are playing, and how loud, from moment to moment.

Pure logic on a clock, so it's specced without a sound card. The audio
output (``vukery.mc.audio``) feeds it the engine's sound messages and each
sound's length, then plays what it says. It follows MPF's sound system:

- **Tracks** play up to ``simultaneous_sounds`` at once. When a track is
  full, a new sound with a higher priority stops the lowest-priority one
  playing (the oldest of those); otherwise it waits in the track's queue for
  up to its ``max_queue_time`` (``None``: as long as it takes; ``0``: it's
  dropped).
- **A sound never waits behind itself** (vukery's): on a full track, a sound
  that a higher priority doesn't let in stops the oldest copy of itself
  playing there (the same sound, or a sound from the same pool) instead of
  queueing, so a run of pop bumper pings stays on time. Queueing is for
  waiting on other sounds.
- **``simultaneous_limit``** (MPF's): at most that many of one sound play at
  once. One more plays by stopping the oldest (``stealing_method: oldest``,
  the default) or the newest (``newest``) copy, or doesn't play (``skip``).
- **Loops:** ``0`` plays once, ``-1`` forever, ``2`` three times.
  ``start_at`` skips into the file the first time through, and each loop goes
  back to ``loop_start_at`` (an introduction is only heard once). A ``stop_looping``
  lets the current pass finish.
- **Fades:** a sound comes up to its volume over ``fade_in`` seconds as it starts, and goes quiet
  over ``fade_out`` seconds when it's stopped, with MPF's curve. One that's fading out has given up
  its place on its track, so stopping a song and playing another crossfades them (vukery's).
- **Ducking:** while a sound plays, its ``ducking`` target track is turned
  down to ``attenuation`` over ``attack`` seconds, and back up over
  ``release`` seconds, starting ``release_point`` seconds before the sound
  ends (or when it's stopped).
- **Volume:** the sound's, times its track's, times any ducking on that track,
  times the machine's (the ``volume`` setting, MPF's ``master_volume``).
- **Reporting back:** a sound played with ``report`` is told to the engine as it starts
  (``played``, with ``ends_in``: how long until it ends by itself, if that's known), and once
  it's over or won't play (``stopped``).
- **Joining late:** a play message with ``elapsed`` (from the welcome of a
  media controller that connected after the sound started) starts it that
  far in; one that's already over doesn't play.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, cast


@dataclass
class Playing:
    """A sound that's playing (or waiting in its track's queue)."""

    id: int
    sound: str
    track: str
    volume: float
    priority: int
    loops: int
    start_at: float
    length: float | None          # seconds, if known
    ducking: dict[str, Any] | None
    max_queue_time: float | None
    queued_at: float
    started_at: float | None = None
    ends_at: float = math.inf     # when it stops by itself
    order: int = 0
    loop_start_at: float = 0.0    # where each loop goes back to
    elapsed: float = 0.0          # how long ago it started, when we joined late
    name: str = ""                # what was played: the sound, or the pool it was picked from
    fade_in: float = 0.0
    fade_out: float = 0.0         # as it was stopped
    stopped_at: float | None = None               # when it was stopped, while it fades out
    report: bool = False          # the engine wants to know when it starts and ends

    @property
    def first_pass(self) -> float:
        return max((self.length or math.inf) - self.start_at, 0.0)

    def fade(self, now: float) -> float:
        """How much of its volume it has, as it fades in or out: 0.0 to 1.0."""
        if self.started_at is None:
            return 1.0
        until = now if self.stopped_at is None else self.stopped_at
        level = _eased(until - self.started_at, self.fade_in)
        if self.stopped_at is not None:           # from however loud it was
            level *= 1 - _eased(now - self.stopped_at, self.fade_out)
        return level

    @property
    def loop(self) -> float:
        """How long each pass after the first is."""
        return (self.length or math.inf) - self.loop_start_at


def _eased(elapsed: float, length: float) -> float:
    """How far along a fade is, from 0.0 to 1.0: slow, fast, slow (MPF's ``in_out_quad``)."""
    if elapsed >= length:
        return 1.0
    part = max(elapsed, 0.0) / length
    return 2 * part * part if part < 0.5 else 1 - 2 * (1 - part) ** 2


def _tracks(target: Any) -> tuple[str, ...]:
    """A ducking's tracks: a list of them, or one."""
    match target:
        case list() | tuple():
            return tuple(str(name) for name in cast(list[Any], target))
        case _:
            return (str(target),)


def _ignore(_message: dict[str, Any]) -> None:
    pass


@dataclass
class _Duck:
    target: tuple[str, ...]
    attenuation: float
    attack: float
    started_at: float
    release: float
    release_at: float   # when it starts turning the target back up

    def factor(self, now: float) -> float:
        down = 1 - self.attenuation
        if now < self.release_at:
            reached = 1.0 if self.attack <= 0 else min((now - self.started_at) / self.attack, 1.0)
            return 1 - down * reached
        back = 1.0 if self.release <= 0 else min((now - self.release_at) / self.release, 1.0)
        return self.attenuation + down * back

    def is_done(self, now: float) -> bool:
        return now >= self.release_at + self.release


class _Tracks:
    """Sounds on their tracks: started, ended, and waiting their turn."""

    tracks: dict[str, dict[str, Any]]
    now: Callable[[], float]
    tell: Callable[[dict[str, Any]], None]
    playing: list[Playing]
    queued: list[Playing]
    _ducks: dict[int, _Duck]

    def update(self) -> None:
        """Let sounds that are done end, drop queued sounds that waited too long, and start the
        next ones."""
        now = self.now()
        for sound in [p for p in self.playing if now >= p.ends_at]:
            self._end(sound, now)
        self._unqueue(
            lambda q: q.max_queue_time is not None and now - q.queued_at > float(q.max_queue_time)
        )
        for track in {q.track for q in self.queued}:
            self._start_waiting(track, now)
        for sound_id in [i for i, duck in self._ducks.items() if duck.is_done(now)]:
            del self._ducks[sound_id]

    def _start_waiting(self, track: str, now: float) -> None:
        """The track's queued sounds, the highest priority first, while there's room."""
        while len(self._on(track)) < self._limit(track):
            waiting = [q for q in self.queued if q.track == track]
            if not waiting:
                break
            best = max(waiting, key=lambda q: (q.priority, -q.order))
            self.queued.remove(best)
            self._start(best, now)

    def _wait(self, sound: Playing) -> None:
        if sound.max_queue_time is None or float(sound.max_queue_time) > 0:
            self.queued.append(sound)
        else:
            self._over(sound)

    def _limit(self, track: str) -> int:
        return int(self.tracks.get(track, {}).get("simultaneous_sounds", 8))

    def _on(self, track: str) -> list[Playing]:
        """What's playing on a track, but for the sounds fading out: they've given up their
        place."""
        return [p for p in self.playing if p.track == track and p.stopped_at is None]

    def _unqueue(self, gone: Callable[[Playing], bool]) -> None:
        """Take the waiting sounds that are ``gone`` out of the queue."""
        dropped = [q for q in self.queued if gone(q)]
        self.queued = [q for q in self.queued if q not in dropped]
        for sound in dropped:
            self._over(sound)

    def _over(self, sound: Playing) -> None:
        if sound.report:
            self.tell({"type": "sound", "action": "stopped", "id": sound.id})

    def _start(self, sound: Playing, now: float) -> None:
        sound.started_at = started = now - sound.elapsed
        if sound.length is not None and sound.loops >= 0:
            sound.ends_at = started + sound.first_pass + sound.loops * sound.loop
        self.playing.append(sound)
        if sound.report:
            self.tell(_played(sound, now))
        if sound.ducking:
            self._duck(sound, sound.ducking, started)

    def _duck(self, sound: Playing, duck: dict[str, Any], started: float) -> None:
        """Turn its ducking's target track down, while it plays."""
        release_at = sound.ends_at - float(duck.get("release_point", 0))
        self._ducks[sound.id] = _Duck(
            _tracks(duck["target"]),
            float(duck.get("attenuation", 1.0)),
            float(duck.get("attack", 0.01)),
            started,
            float(duck.get("release", 0.01)),
            release_at,
        )

    def _end(self, sound: Playing, now: float) -> None:
        if sound in self.playing:
            self.playing.remove(sound)
            self._over(sound)
        self._release_duck(sound, now)

    def _release_duck(self, sound: Playing, now: float) -> None:
        """Turn the track it turned down back up from here, if it isn't already."""
        if sound.id in self._ducks:
            self._ducks[sound.id].release_at = min(self._ducks[sound.id].release_at, now)


class _Stopping(_Tracks):
    """Sounds stopped, or let finish the pass they're on, or turned up or down; and how far into
    its file and how loud a playing sound is."""

    master: Callable[[], float]

    def stop(self, sound_id: int, fade_out: float = 0.0) -> None:
        """Stop a sound, over ``fade_out`` seconds."""
        now = self.now()
        self._unqueue(lambda q: q.id == sound_id)
        for sound in [p for p in self.playing if p.id == sound_id]:
            if fade_out <= 0:
                self._end(sound, now)
            elif sound.stopped_at is None:
                self._fade_out(sound, fade_out, now)
        self.update()

    def _fade_out(self, sound: Playing, fade_out: float, now: float) -> None:
        sound.stopped_at = now
        sound.fade_out = fade_out
        sound.ends_at = min(sound.ends_at, now + fade_out)
        self._release_duck(sound, now)

    def stop_looping(self, sound_id: int) -> None:
        """Finish the pass it's on, then stop."""
        now = self.now()
        self._unqueue(lambda q: q.id == sound_id)
        for sound in self.playing:
            if sound.id == sound_id and sound.started_at is not None and sound.length:
                self._last_pass(sound, sound.started_at, now)

    def _last_pass(self, sound: Playing, started: float, now: float) -> None:
        elapsed = now - started
        end = started + sound.first_pass
        if elapsed > sound.first_pass:
            end += math.ceil((elapsed - sound.first_pass) / sound.loop) * sound.loop
        sound.loops = 0
        sound.ends_at = min(sound.ends_at, end)
        duck = self._ducks.get(sound.id)
        if duck is not None and sound.ducking:
            release_point = float(sound.ducking.get("release_point", 0))
            duck.release_at = min(duck.release_at, end - release_point)

    def set_volume(self, sound_id: int, volume: float) -> None:
        for sound in (*self.playing, *self.queued):
            if sound.id == sound_id:
                sound.volume = volume

    def position(self, sound: Playing) -> float:
        """Seconds into the file a playing sound is now (where to start a player that joins
        late)."""
        if sound.started_at is None:
            return 0.0
        elapsed = self.now() - sound.started_at
        if elapsed < sound.first_pass or not sound.length:
            return sound.start_at + elapsed
        return sound.loop_start_at + (elapsed - sound.first_pass) % sound.loop

    def volume(self, sound: Playing) -> float:
        """How loud a playing sound is right now: its volume, its track's, its fade, any ducking,
        and the machine's."""
        now = self.now()
        track = float(self.tracks.get(sound.track, {}).get("volume", 0.5))
        ducked = 1.0
        for duck in self._ducks.values():
            if sound.track in duck.target:
                ducked *= duck.factor(now)
        return sound.volume * track * sound.fade(now) * ducked * self.master()


@dataclass
class Mixer(_Stopping):
    tracks: dict[str, dict[str, Any]]
    now: Callable[[], float]
    # a sound's length in seconds, if known
    length: Callable[[str], float | None] = lambda _sound: None
    # the machine's volume, from 0.0 to 1.0
    master: Callable[[], float] = lambda: 1.0
    # sends the engine a message
    tell: Callable[[dict[str, Any]], None] = _ignore
    playing: list[Playing] = field(default_factory=list[Playing])
    queued: list[Playing] = field(default_factory=list[Playing])
    _ducks: dict[int, _Duck] = field(default_factory=dict[int, _Duck])
    _order: int = 0

    # --- messages from the engine

    def handle(self, message: dict[str, Any]) -> None:
        match message:
            case {"action": "play"}:
                self.play(message)
            case {"action": "stop" | "stop_looping" as action, "id": int() as sound_id}:
                self._stopping(action, sound_id, float(message.get("fade_out") or 0.0))
            case {
                "action": "set_volume",
                "id": int() as sound_id,
                "volume": int() | float() as volume,
            }:
                self.set_volume(sound_id, float(volume))
            case _:
                pass

    def _stopping(self, action: str, sound_id: int, fade_out: float) -> None:
        if action == "stop":
            self.stop(sound_id, fade_out)
        else:
            self.stop_looping(sound_id)

    def play(self, message: dict[str, Any]) -> None:
        now = self.now()
        self._order += 1
        sound = self._sound(message, now)
        self.update()
        if self._has_room(sound, message, now):
            self._place(sound, now)

    def _sound(self, message: dict[str, Any], now: float) -> Playing:
        length = self.length(str(message["sound"]))
        loop_start_at = float(message.get("loop_start_at", 0.0))
        if length is not None and loop_start_at >= length:
            loop_start_at = 0.0       # past the end: there'd be nothing to loop
        return Playing(
            int(message["id"]),
            str(message["sound"]),
            str(message["track"]),
            float(message["volume"]),
            int(message.get("priority", 0)),
            int(message.get("loops", 0)),
            float(message.get("start_at", 0.0)),
            length,
            message.get("ducking"),
            message.get("max_queue_time"),
            now,
            order=self._order,
            loop_start_at=loop_start_at,
            elapsed=float(message.get("elapsed", 0.0)),
            name=str(message.get("name", message["sound"])),
            fade_in=float(message.get("fade_in", 0.0)),
            report=bool(message.get("report", False)),
        )

    def _has_room(self, sound: Playing, message: dict[str, Any], now: float) -> bool:
        """Within its ``simultaneous_limit``, once a copy of it is stopped, if it takes one. False:
        it's skipped."""
        if (limit := message.get("simultaneous_limit")) is None:
            return True
        copies = sorted(
            (p for p in self.playing if p.sound == sound.sound and p.stopped_at is None),
            key=lambda p: p.order,
        )
        if len(copies) < int(limit):
            return True
        return self._steal(copies, sound, str(message.get("stealing_method", "oldest")), now)

    def _steal(self, copies: list[Playing], sound: Playing, method: str, now: float) -> bool:
        match method:
            case "skip":
                self._over(sound)
                return False
            case "newest":
                self._end(copies[-1], now)
            case _:
                self._end(copies[0], now)
        return True

    def _place(self, sound: Playing, now: float) -> None:
        """On its track, if there's room or it makes some; otherwise it waits, or doesn't play."""
        on_track = self._on(sound.track)
        if len(on_track) >= self._limit(sound.track) and not self._make_room(sound, on_track, now):
            self._wait(sound)
            return
        self._start(sound, now)

    def _make_room(self, sound: Playing, on_track: list[Playing], now: float) -> bool:
        """A full track: a higher priority stops the lowest playing; a sound never waits behind
        itself, so it takes the place of its oldest copy."""
        lowest = min(on_track, key=lambda p: (p.priority, p.order))
        itself = [p for p in on_track if p.name == sound.name]
        if sound.priority > lowest.priority:
            self._end(lowest, now)
            return True
        if itself:
            self._end(min(itself, key=lambda p: p.order), now)
            return True
        return False


def _played(sound: Playing, now: float) -> dict[str, Any]:
    """A sound heard starting, and how long until it ends by itself, if it's known."""
    message: dict[str, Any] = {"type": "sound", "action": "played", "id": sound.id}
    if math.isfinite(sound.ends_at):
        message["ends_in"] = sound.ends_at - now
    return message
