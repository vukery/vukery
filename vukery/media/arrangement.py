"""How ``vuk me`` arranges its panes, and the ``config/dashboard.yaml`` file that stores it.

The dashboard has three columns:

1. ``list``: the game, and every switch, light, coil and device, in one
   scrolling pane, full height, up to half the window wide;
2. the ``backbox`` over one pane per display (named after the display),
   stacked top to bottom in config order. This column takes whatever width
   the other two leave;
3. the ``playfield``, full height, as wide as its 1:2 shape needs, but at
   most a third of the window.

``dashboard: panes:`` stores the list's ``width`` and the middle column's
``height``s, as percentages of the window to the nearest 0.1. The heights
add up to 100. The edges you drag are:

- ``x1``: between the list and the middle column;
- ``y1``, ``y2``…: between the middle column's panes, top to bottom.

``dashboard: backbox:`` and ``dashboard: playfield:`` place switches and
lights in those panes, as ``[x, y]`` fractions from the pane's bottom-left
corner, so they move and scale with it.

``vuk me`` rewrites ``config/dashboard.yaml`` when a pane is resized or
something is placed, unless ``is_arrangement_locked: true``.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import yaml

from vukery.core.errors import ConfigError
from vukery.core.yaml_values import mapping, parse_yaml

MIN_PERCENT = 5.0
MAX_LIST_PERCENT = 50.0       # the list pane is at most half the window
MAX_PLAYFIELD_PERCENT = 33.0  # the playfield pane is at most a third of the window
TOLERANCE = 0.2  # how far hand-edited percentages may be off and still add up
PLACES = ("backbox", "playfield")  # the panes switches and lights can be placed in


def _tenth(value: float) -> float:
    return round(value + 0.0, 1)


@dataclass(frozen=True)
class Arrangement:
    """The list's width and the middle column's heights, as percentages of the window."""

    x1: float = 40.0
    # the middle column, top to bottom: (pane, height)
    stack: tuple[tuple[str, float], ...] = (("backbox", 100.0),)

    @classmethod
    def default(cls, displays: Sequence[str] = ()) -> Arrangement:
        """The backbox over the displays, which share the rest of the column."""
        if not displays:
            return cls()
        each = _tenth(45.0 / len(displays))
        heights = [55.0] + [each] * len(displays)
        heights[-1] = _tenth(100 - sum(heights[:-1]))
        return cls(stack=tuple(zip(["backbox", *displays], heights, strict=True)))

    def to_panes(self) -> dict[str, dict[str, float]]:
        """What ``dashboard.yaml`` stores: the list's width, the middle column's heights."""
        panes = {"list": {"width": _tenth(self.x1)}}
        for name, height in self.stack:
            panes[name] = {"height": _tenth(height)}
        return panes

    @classmethod
    def from_panes(cls, panes: dict[str, Any], displays: Sequence[str] = ()) -> Arrangement:
        """Read ``dashboard: panes:``. Panes left out keep their default size, if the heights still
        add up.

        The playfield and the middle column size themselves, so their widths
        (and the playfield's entry) are ignored if they're there.
        """
        default = cls.default(displays)
        names = ["backbox", *displays]
        unknown = sorted(set(panes) - {"list", "playfield", *names})
        if unknown:
            raise ConfigError(f"dashboard: panes: no pane named {', '.join(unknown)} "
                              f"({', '.join(['list', *names, 'playfield'])})")

        x1 = _list_width(_number(panes, "list", "width", default.x1))
        heights = [
            _number(panes, name, "height", h)
            for name, (_, h) in zip(names, default.stack, strict=True)
        ]
        _check_heights(heights, names)
        heights[-1] = _tenth(100 - sum(heights[:-1]))
        return cls(x1=_tenth(x1), stack=tuple(zip(names, heights, strict=True)))

    def edges(self) -> list[str]:
        return ["x1", *(f"y{i}" for i in range(1, len(self.stack)))]

    def drag(self, edge: str, percent: float) -> Arrangement:
        """Move one edge to ``percent`` (from the left, or from the top), within the limits."""
        match edge:
            case "x1":
                return replace(self, x1=_tenth(min(max(percent, MIN_PERCENT), MAX_LIST_PERCENT)))
            case _ if (
                edge.startswith("y") and edge[1:].isdigit() and 1 <= int(edge[1:]) < len(self.stack)
            ):
                return self._drag_between(int(edge[1:]), percent)
            case _:
                raise ValueError(f"No edge named {edge!r}")

    def _drag_between(self, i: int, percent: float) -> Arrangement:
        """The edge between panes i-1 and i of the middle column."""
        m = MIN_PERCENT
        above = sum(h for _, h in self.stack[: i - 1])  # where pane i-1 starts, from the top
        below = above + self.stack[i - 1][1] + self.stack[i][1]  # where pane i ends
        cut = _tenth(min(max(percent, above + m), below - m))
        stack = list(self.stack)
        stack[i - 1] = (stack[i - 1][0], _tenth(cut - above))
        stack[i] = (stack[i][0], _tenth(below - cut))
        return replace(self, stack=tuple(stack))


HEADER = """\
# vuk me's dashboard. vuk me rewrites this file when you resize a pane or drag
# a switch or light into place, unless is_arrangement_locked is true. Hand edits are
# fine, too.
"""


def _flow(value: Any) -> str:
    return yaml.safe_dump(value, default_flow_style=True, width=1000).strip()


def _placed_lines(place: str, placed: Mapping[str, Sequence[float]]) -> list[str]:
    """The switches and lights placed in the playfield or the backbox, if any are."""
    if not placed:
        return []
    return [
        f"  {place}:  # switches and lights placed in the {place}: [x, y], each 0 to 1",
        *(f"    {name}: {_flow([round(float(v), 3) for v in xy])}" for name, xy in placed.items()),
    ]


def _number(panes: dict[str, Any], name: str, key: str, fallback: float) -> float:
    value = mapping(panes.get(name), f"dashboard: panes: {name}").get(key, fallback)
    try:
        return float(value)
    except (TypeError, ValueError) as e:
        raise ConfigError(f"dashboard: panes: {name}: {key} is a percentage, e.g. 40.0") from e


def _list_width(x1: float) -> float:
    if not MIN_PERCENT <= x1 <= MAX_LIST_PERCENT:
        raise ConfigError(
            f"dashboard: panes: list: width is {MIN_PERCENT} to {MAX_LIST_PERCENT}%, got {x1}"
        )
    return x1


def _check_heights(heights: list[float], names: list[str]) -> None:
    if any(h < MIN_PERCENT for h in heights):
        raise ConfigError(
            f"dashboard: panes: every pane needs at least {MIN_PERCENT}% of the height"
        )
    if abs(sum(heights) - 100) > TOLERANCE * len(heights):
        raise ConfigError(
            f"dashboard: panes: the heights of {', '.join(names)} add up to "
            f"{_tenth(sum(heights))}, not 100"
        )


def _lines(
    arrangement: Arrangement,
    dashboard: dict[str, Any],
    positions: Mapping[str, Mapping[str, Sequence[float]]] | None,
) -> list[str]:
    """``dashboard.yaml``'s own lines: the lock, the panes, and what's placed."""
    is_locked = "true" if dashboard.get("is_arrangement_locked") else "false"
    is_full = "true" if dashboard.get("is_full_screen") else "false"

    lines = [
        HEADER,
        "dashboard:",
        f"  is_arrangement_locked: {is_locked}  # true: vuk me can't change the layout",
        f"  is_full_screen: {is_full}  # true: vuk me opens full screen (F11 toggles it)",
        "  # Pane sizes, as a % of the window. The playfield is as wide as its 1:2 shape",
        "  # needs (at most 33%); the backbox and displays take the rest.",
        "  panes:",
    ]
    for name, size in arrangement.to_panes().items():
        lines += [f"    {name}:", *(f"      {key}: {value}" for key, value in size.items())]
    for place in PLACES:
        placed = (
            positions.get(place, {}) if positions is not None else mapping(dashboard.get(place))
        )
        lines += _placed_lines(place, placed)
    return lines + _table_lines(dashboard)


def _table_lines(dashboard: dict[str, Any]) -> list[str]:
    """Balls on the playfield: the ``table:`` section, kept as it was written."""
    if "table" not in dashboard:
        return []
    table = yaml.safe_dump({"table": dashboard["table"]}, sort_keys=False, default_flow_style=None)
    return [f"  {line}" for line in table.splitlines()]


def write_config(
    path: Path,
    arrangement: Arrangement,
    positions: Mapping[str, Mapping[str, Sequence[float]]] | None = None,
) -> None:
    """Save the panes, and ``positions`` if given, to ``config/dashboard.yaml``, keeping its
    other settings (a ``table:`` written there by hand, too: vuk me saves its own elsewhere,
    see ``vukery.media.table_file``)."""
    data = mapping(parse_yaml(path.read_text()) if path.is_file() else None, str(path))
    dashboard = mapping(data.pop("dashboard", None), f"{path}: dashboard")
    text = "\n".join(_lines(arrangement, dashboard, positions)) + "\n"
    if data:  # anything else someone put in this file
        text += "\n" + yaml.safe_dump(data, sort_keys=False)
    path.write_text(text)
