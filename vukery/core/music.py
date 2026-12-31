"""A mode's music: only the highest running mode's is heard.

    from vukery import Mode, Music

    class GreenFlag(Mode):
        priority = 2000
        music = Music("blinding_lights", after=6)

    class Grooveline(Mode):
        priority = 3000
        music = Music("groove_thing")

A mode's ``Music`` plays, looping, while it runs, unless a mode of a higher priority has music
of its own. That one takes over as it starts, and as it stops, the next one down comes back. So
Grooveline's music replaces Green Flag's, and Green Flag's is back once Grooveline is over.

- ``after``: seconds to wait each time it's to be heard (the mode starting, or one above stopping).
- ``start_at``: seconds into the file. A function of the mode works too (``lambda mode: ...``).
- ``resume_at``: seconds into the file when it comes back, if not ``start_at``.
- ``priority``: added to the sound's own, as ``play_sound``'s.
- ``volume``: 0.0 to 1.0, multiplying the sound's own, as ``play_sound``'s (one song quieter
  under one mode).

``Music()``, with no sound, is quiet: no music below it is heard while its mode runs.

On the mode, it's its running music (``self.music.is_heard``).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from vukery.core.groups import Part

if TYPE_CHECKING:
    from vukery.core.machine import Machine
    from vukery.core.modes import Mode

type At = float | Callable[[Any], float]


@dataclass(eq=False)
class Music(Part["Playing"]):
    """A mode's music: it loops while its mode runs, unless a mode of a higher priority has music
    of its own (``start_at``, or ``resume_at`` when it comes back)."""
    sound: str | None = None
    after: float = 0.0
    start_at: At = 0.0
    resume_at: At | None = None
    priority: int = 0
    volume: float | None = None

    def __post_init__(self) -> None:
        if self.volume is not None and not 0 <= self.volume <= 1:
            raise ValueError(f"Music: volume is from 0.0 to 1.0, not {self.volume}")

    def bind(self, mode: Mode) -> Playing:
        return Playing(self, mode)


class Playing:
    """A mode's music, as it runs."""

    def __init__(self, music: Music, mode: Mode):
        self.music, self.mode = music, mode
        self.is_heard = False
        self.has_played = False          # since its mode started
        self._delay = f"music:{music.attribute}"

    def start(self) -> None:
        self.has_played = False
        conductor(self.mode.machine).join(self)

    def stop(self) -> None:
        conductor(self.mode.machine).leave(self)

    def play(self) -> None:
        """It's the one to hear: in ``after`` seconds."""
        self.is_heard = True
        self.mode.delay(self._delay, self.music.after, self._play)

    def silence(self) -> None:
        self.is_heard = False
        self.mode.cancel_delay(self._delay)
        if self.music.sound is not None:
            self.mode.stop_sound(self.music.sound)

    def _play(self) -> None:
        music = self.music
        if music.sound is None:          # quiet
            return

        resuming = self.has_played and music.resume_at is not None
        at = music.resume_at if resuming else music.start_at
        self.has_played = True
        self.mode.play_sound(
            music.sound,
            loops=-1,
            priority=music.priority,
            volume=music.volume,
            start_at=at(self.mode) if callable(at) else float(at or 0.0),
        )


class Conductor:
    """The machine's running music: the highest mode's is heard."""

    def __init__(self) -> None:
        self.running: list[Playing] = []

    def join(self, playing: Playing) -> None:
        self.running.append(playing)
        self._choose()

    def leave(self, playing: Playing) -> None:
        if playing in self.running:
            self.running.remove(playing)
        if playing.is_heard:
            playing.silence()
        self._choose()

    def _choose(self) -> None:
        if not self.running:
            return

        # the highest priority; of equals, the latest started
        top = max(reversed(self.running), key=lambda p: p.mode.priority)
        for playing in self.running:
            if playing is not top and playing.is_heard:
                playing.silence()
        if not top.is_heard:
            top.play()


def conductor(machine: Machine) -> Conductor:
    found: Conductor | None = machine.__dict__.get("_conductor")
    if found is None:
        found = Conductor()
        machine.__dict__["_conductor"] = found
    return found
