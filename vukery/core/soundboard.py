"""What a switch or an event sounds like: a mode's ``sounds`` table, MPF's ``sound_player``.

    class GreenFlag(Mode):
        priority = 2000
        sounds = {
            "sw_tag_slings": "boing",         # a switch tag: any switch tagged slings
            "s_inlane2": "swoop",             # a switch
            "chain_complete": "fly_by",       # an event
        }

    class RedLine(Mode):
        priority = 3000
        sounds = {"race_switches": None}      # a switch group: quiet, it makes its own

**A hit plays one sound: the highest running mode's.** For a switch going active, each mode's
table is looked up by the switch's name, then by its tags (``sw_<tag>``), then by the switch groups
it's in; the highest mode with an entry for it plays that, and no mode under it plays anything. So
Red Line's ``race_switches`` quiets Green Flag's slings, whichever key each one uses. An entry of
``None`` is quiet; a function of the mode picks one (or ``None``) as it's hit.

Any other key is an event. The sound is the mode's own: it stops with it, as its
``mode_end_action`` says. For a sound with options (a volume, a delay), use a handler.
"""

from collections.abc import Callable, Iterable
from functools import partial
from typing import TYPE_CHECKING, Any

from vukery.core.events import Handler

if TYPE_CHECKING:
    from vukery.core.machine import Machine
    from vukery.core.modes import Mode

type Sound = str | Callable[[Any], str | None] | None


class Soundboard:
    """The running modes' ``sounds`` tables, played as switches and events come."""

    def __init__(self, machine: Machine) -> None:
        self.machine = machine
        self.running: list[Mode] = []
        self.handlers: dict[str, Handler] = {}       # one per event key, while a mode has it

        machine.switches.monitors.append(self._switched)

    def join(self, mode: Mode) -> None:
        self.running.append(mode)
        for key in mode.sounds:
            if self._is_event(key) and key not in self.handlers:
                self.handlers[key] = self.machine.events.add_handler(
                    key,
                    partial(self._posted, key),
                    facility="sounds",
                )

    def leave(self, mode: Mode) -> None:
        if mode in self.running:
            self.running.remove(mode)

        wanted = {key for running in self.running for key in running.sounds}
        for key in [key for key in self.handlers if key not in wanted]:
            self.machine.events.remove_handler(self.handlers.pop(key))

    def _is_event(self, key: str) -> bool:
        switches = self.machine.switches
        tags = {f"sw_{tag}" for switch in switches.switches.values() for tag in switch.config.tags}
        return not (key in switches.switches or key in tags or key in self.machine.switch_groups)

    def _posted(self, key: str, **_: Any) -> None:
        self._play([key])

    def _switched(self, name: str, state: int) -> None:
        if not state or not self.running:
            return

        switch = self.machine.switches[name]
        tags = [f"sw_{tag}" for tag in switch.config.tags]
        groups = [
            group
            for group, members in self.machine.switch_groups.items()
            if any(member.name == name for member in members)
        ]
        self._play([name, *tags, *groups])

    def _play(self, keys: Iterable[str]) -> None:
        keys = list(keys)

        # the highest priority first; of equals, the latest started
        ranked = sorted(self.running, key=lambda mode: (mode.priority, self.running.index(mode)))
        for mode in reversed(ranked):
            key = next((key for key in keys if key in mode.sounds), None)
            if key is not None:
                _play_entry(mode, mode.sounds[key])
                return


def _play_entry(mode: Mode, entry: Sound) -> None:
    """A mode's sound for a switch: a name, or a function of the mode giving one (or None)."""
    sound = entry(mode) if callable(entry) else entry
    if sound is not None:
        mode.play_sound(sound)


def soundboard(machine: Machine) -> Soundboard:
    found: Soundboard | None = machine.__dict__.get("_soundboard")
    if found is None:
        found = Soundboard(machine)
        machine.__dict__["_soundboard"] = found
    return found
