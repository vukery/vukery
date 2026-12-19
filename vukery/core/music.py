"""Music, and any sound that plays all through a mode: only the highest running mode's is heard.

    from vukery import Mode, Music

    class GreenFlag(Mode):
        priority = 2000
        music = Music("blinding_lights", after=6)
        crowd = Music("at_the_track")

    class Grooveline(Mode):
        priority = 3000
        music = Music("groove_thing")

A ``Music`` plays its sound, looping, while its mode runs, unless a mode of a higher priority is
playing one on the same track (``sounds:``, or the sound's folder in ``assets/sounds/``). That one
takes over as it starts, and as it stops, the next one down comes back. So Grooveline's music
replaces Green Flag's, and Green Flag's crowd plays on under it: it's on another track.

- ``after``: seconds to wait each time it's heard again (the mode starting, or one above stopping).
- ``start_at``: seconds into the file. A function of the mode works too (``lambda mode: ...``).
- ``resume_at``: seconds into the file when it comes back, if not ``start_at``.
- ``priority``: added to the sound's own, as ``play_sound``'s.

On the mode, each is its running music (``self.music.is_heard``).
"""

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from vukery.core.groups import Part

if TYPE_CHECKING:
    from vukery.core.machine import Machine
    from vukery.core.modes import Mode

type At = float | Callable[[Any], float]


class Music(Part["Playing"]):
    def __init__(
        self,
        sound: str,
        after: float = 0.0,
        start_at: At = 0.0,
        resume_at: At | None = None,
        priority: int = 0,
    ) -> None:
        self.sound = sound
        self.after = after
        self.start_at = start_at
        self.resume_at = resume_at
        self.priority = priority

    def bind(self, mode: Mode) -> Playing:
        return Playing(self, mode)


class Playing:
    """A mode's music, as it runs."""

    def __init__(self, music: Music, mode: Mode):
        self.music, self.mode = music, mode
        self.is_heard = False
        self.has_played = False          # since its mode started
        self._delay = f"music:{music.attribute}"

    @property
    def track(self) -> str:
        sounds = self.mode.machine.sounds
        name = self.music.sound
        if name in sounds.sounds:
            return sounds.sounds[name].track
        pool = sounds.pools.get(name)
        if pool is None or not pool.sounds:
            return ""
        return sounds.sounds[pool.sounds[0]].track

    def start(self) -> None:
        self.has_played = False
        soundtracks(self.mode.machine).join(self)

    def stop(self) -> None:
        soundtracks(self.mode.machine).leave(self)

    def play(self) -> None:
        """It's the one to hear: in ``after`` seconds."""
        self.is_heard = True
        self.mode.delay(self._delay, self.music.after, self._play)

    def silence(self) -> None:
        self.is_heard = False
        self.mode.cancel_delay(self._delay)
        self.mode.stop_sound(self.music.sound)

    def _play(self) -> None:
        music = self.music
        resuming = self.has_played and music.resume_at is not None
        at = music.resume_at if resuming else music.start_at
        self.has_played = True

        self.mode.play_sound(
            music.sound,
            loops=-1,
            priority=music.priority,
            start_at=at(self.mode) if callable(at) else float(at or 0.0),
        )


class Soundtracks:
    """The machine's running music, by track: the highest mode's is heard."""

    def __init__(self) -> None:
        self.running: list[Playing] = []

    def join(self, playing: Playing) -> None:
        self.running.append(playing)
        self._choose(playing.track)

    def leave(self, playing: Playing) -> None:
        if playing in self.running:
            self.running.remove(playing)
        if playing.is_heard:
            playing.silence()
        self._choose(playing.track)

    def _choose(self, track: str) -> None:
        on_track = [p for p in self.running if p.track == track]
        if not on_track:
            return

        # the highest priority; of equals, the latest started
        top = max(reversed(on_track), key=lambda p: p.mode.priority)
        for playing in on_track:
            if playing is not top and playing.is_heard:
                playing.silence()
        if not top.is_heard:
            top.play()


def soundtracks(machine: Machine) -> Soundtracks:
    found: Soundtracks | None = machine.__dict__.get("_soundtracks")
    if found is None:
        found = Soundtracks()
        machine.__dict__["_soundtracks"] = found
    return found
