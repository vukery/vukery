"""A bank of drop targets with one switch for them all, as some older games have (COMBAT's
B.O.M.B.S.): each target that drops makes it active for a moment, and once they're all down its
``all_down`` switch goes active, until its ``reset_coil`` raises them.

::

    table:
      banks:
        s_drop_target: {targets: 5, all_down: s_drop_target_reset, reset_coil: c_drop_target}

The bank is shaped as the magenta painted nearest its switch: each patch of it a target, or one
long patch cut into its targets side by side. With none, they stand side by side where its switch
is placed, each ``width`` wide (0.05), facing ``angle`` (270: down the table).
"""

import math
from dataclasses import dataclass, replace
from typing import Any

from vukery.core.yaml_values import mapping
from vukery.table.config import PLAYFIELD
from vukery.table.target import DropTarget

WIDE = 0.05                   # widths: each of an unpainted bank's targets


@dataclass(frozen=True)
class Bank:
    switch: str
    targets: int
    all_down: str = ""
    reset_coil: str = ""


def banks(section: dict[str, Any]) -> dict[str, Bank]:
    """The section's banks, by their switch (``vukery.table.config`` has checked them)."""
    return {
        str(name): Bank(str(name), int(settings["targets"]), str(settings.get("all_down", "")),
                        str(settings.get("reset_coil", "")))
        for name, settings in ((n, mapping(s)) for n, s in mapping(section.get("banks")).items())
    }


def whole(bank: Bank, section: dict[str, Any], at: tuple[float, float]) -> DropTarget:
    """The bank as one wide target, where its switch is placed: shaped from the paint, and cut
    into its targets (``cut``) unless each is painted."""
    settings = mapping(mapping(section.get("banks")).get(bank.switch))
    return DropTarget(bank.switch, *at, float(settings.get("angle", 270.0)),
                      float(settings.get("width", WIDE)) * bank.targets,
                      str(settings.get("level", PLAYFIELD)))


def cut(target: DropTarget, count: int) -> list[DropTarget]:
    """A bank's one wide target, cut into ``count``, side by side across its face."""
    along = math.radians(target.angle + 90)
    width = target.width / count
    offsets = [(index + 0.5) * width - target.width / 2 for index in range(count)]
    return [replace(target, x=target.x + math.cos(along) * offset,
                    y=target.y + math.sin(along) * offset, width=width) for offset in offsets]
