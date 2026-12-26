"""The table, edited in vuk me: its flippers moved and aimed, and its ejects aimed, by dragging
their handles. What's edited changes the table being played at once, and the ``table:`` section,
for saving.

- **A flipper's pivot**, dragged, moves it.
- **Its tip**, dragged, aims it at rest and sets its length; with shift held, aims it up.
- **An eject's arrow**, dragged, aims it: its length is the ball's speed.
- **A gate's spot**, dragged, gives its coil the painted gate nearest it.

Where switches and lights are placed is the dashboard's own dragging: a device's mouth, a
rubber, a drop target and a spinner are where their switches are.
"""

import copy
import math
from dataclasses import replace
from typing import Any, NamedTuple

from vukery.core.yaml_values import mapping
from vukery.table.flipper import Flipper
from vukery.table.play import Play
from vukery.table.setup import Device, Eject

HANDLE = 0.025                # widths: this near a handle, a press takes it
ARROW = 0.06                  # widths of arrow for each width a second an eject goes
SHORTEST, LONGEST = 0.05, 0.3   # a flipper's length, in widths


class Handle(NamedTuple):
    what: str                 # what dragging it moves: pivot, rest, up, eject or gate
    name: str                 # whose: the flipper's, the device's or the gate's coil
    at: tuple[float, float]
    about: tuple[float, float]    # what it turns about: the pivot, or where the eject is


class Editor:
    def __init__(self, play: Play, section: dict[str, Any]):
        self.play, self.section = play, copy.deepcopy(section)
        self.taken: tuple[str, str] | None = None     # (what, whose): pivot, rest, up or eject

    def handles(self) -> list[Handle]:
        """Each handle: what it moves, whose, where it is and what it turns about, in widths."""
        found: list[Handle] = []
        for flipper in self.play.table.flippers:
            shape = flipper.shape
            found += [
                Handle("pivot", flipper.name, shape.pivot, shape.pivot),
                Handle("rest", flipper.name, _end(flipper, shape.rest), shape.pivot),
                Handle("up", flipper.name, _end(flipper, shape.up), shape.pivot),
            ]
        for device in self.play.setup.devices.values():
            if device.eject:
                found.append(Handle("eject", device.name, _arrow(device.eject), device.eject.at))
        return found + [self._gate(coil, level, (x, y))
                        for coil, (level, x, y) in self.play.gates.items()]

    def _gate(self, coil: str, level: str, at: tuple[float, float]) -> Handle:
        """A gate's spot: a line from the painted gate its coil opens."""
        gate = next((g for g in self.play.table.levels[level].gates if g.coil == coil), None)
        return Handle("gate", coil, at, gate.middle if gate else at)

    def grab(self, x: float, y: float, is_shift: bool) -> bool:
        """The handle at (x, y) taken, if there's one; a flipper's tip, with shift, aims it up."""
        near = [h for h in self.handles() if math.hypot(h.at[0] - x, h.at[1] - y) < HANDLE]
        near.sort(key=lambda h: (h.what != ("up" if is_shift else "rest"), h.what == "up"))
        self.taken = (near[0].what, near[0].name) if near else None
        return self.taken is not None

    def move(self, x: float, y: float) -> None:
        """The handle taken, to (x, y)."""
        if self.taken is None:
            return
        what, name = self.taken
        if what == "eject":
            self._aim_eject(self.play.setup.devices[name], x, y)
        elif what == "gate":
            self._place_gate(name, x, y)
        else:
            self._edit_flipper(self._flipper(name), what, x, y)

    def let_go(self) -> bool:
        """The handle let go of: whether one was taken (and the section changed)."""
        was, self.taken = self.taken, None
        return was is not None

    def _flipper(self, name: str) -> Flipper:
        return next(f for f in self.play.table.flippers if f.name == name)

    def _edit_flipper(self, flipper: Flipper, what: str, x: float, y: float) -> None:
        (px, py), shape = flipper.shape.pivot, flipper.shape
        aim = round(math.degrees(math.atan2(y - py, x - px)), 1)
        if what == "pivot":
            shape = replace(shape, pivot=(x, y))
        elif what == "rest":
            shape = replace(shape, rest=aim, length=_length(math.hypot(x - px, y - py)))
        else:
            shape = replace(shape, up=aim)
        flipper.shape = shape
        flipper.angle = math.radians(shape.up if flipper.is_up else shape.rest)
        self._save_flipper(flipper)

    def _save_flipper(self, flipper: Flipper) -> None:
        flippers = self.section.setdefault("flippers", {})
        settings = dict(mapping(flippers.get(flipper.name)))
        x, y = flipper.shape.pivot
        settings |= {"pivot": [round(x, 3), round(y / self.play.setup.length, 3)],
                     "length": round(flipper.shape.length, 3),
                     "rest": flipper.shape.rest, "up": flipper.shape.up}
        flippers[flipper.name] = settings

    def _place_gate(self, coil: str, x: float, y: float) -> None:
        self.play.place_gate(coil, x, y)
        gates = self.section.setdefault("gates", {})
        place = [round(x, 3), round(y / self.play.setup.length, 3)]
        settings = gates.get(coil)
        if isinstance(settings, dict):
            place = dict(mapping(settings)) | {"at": place}
        gates[coil] = place

    def _aim_eject(self, device: Device, x: float, y: float) -> None:
        assert device.eject is not None
        (ax, ay) = device.eject.at
        angle = round(math.degrees(math.atan2(y - ay, x - ax)) % 360, 1)
        speed = round(math.hypot(x - ax, y - ay) / ARROW, 2)
        self.play.setup.devices[device.name] = replace(
            device, eject=Eject(device.eject.at, angle, speed),
        )
        devices = self.section.setdefault("devices", {})
        settings = dict(mapping(devices.get(device.name)))
        settings["eject"] = dict(mapping(settings.get("eject"))) | {"angle": angle, "speed": speed}
        devices[device.name] = settings


def _end(flipper: Flipper, degrees: float) -> tuple[float, float]:
    """Where its tip is, at ``degrees``."""
    (x, y), length, angle = flipper.shape.pivot, flipper.shape.length, math.radians(degrees)
    return x + length * math.cos(angle), y + length * math.sin(angle)


def _arrow(eject: Eject) -> tuple[float, float]:
    """The tip of an eject's arrow: the way it goes, as long as it's fast."""
    (x, y), reach = eject.at, eject.speed * ARROW
    angle = math.radians(eject.angle)
    return x + reach * math.cos(angle), y + reach * math.sin(angle)


def _length(reach: float) -> float:
    return round(max(SHORTEST, min(LONGEST, reach)), 3)
