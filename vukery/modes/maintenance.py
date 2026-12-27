"""Maintenance: working on the machine from the machine itself, with its buttons and its display.

vukery's counterpart of MPF's service mode. It's on when
``maintenance: enabled``: by default in production and test, not in
development. A machine left unattended without service switches is better
off without it (``vuk it``'s production config says so).

- **Getting in:** hold both flippers and start, in any order, for
  ``maintenance: hold`` seconds (2 by default). A game starts, and a player joins, as start
  is let go: a start press that had both flippers down with it starts nothing. While it's
  open, attract waits. During a game, getting
  in ends it where it is (``Game.abandon``): no bonus, high scores or match. A
  machine with service buttons
  (switches tagged ``service_enter``, ``service_up``, ``service_down``,
  ``service_esc``, MPF's tags) can use those instead: enter gets in.
- **Around:** a flipper moves through the items (left back, right on), start
  picks one, and both flippers together go back, and out from the top.
  Service buttons do the same: up, down, enter, esc.
- **The menu:** TESTS (SWITCHES, COILS, LIGHTS), ADJUSTMENTS, COIL STRENGTH,
  AUDITS, then the game's own items (``items``): picking one runs it. Last, when ``vuk on``'s
  service runs the machine, RESTART: vukery closes, and the service starts it
  again, with the config as it is then.
- **The tests are grids** of every switch and coil, in the config's order,
  and every light by name (``l_ball2`` before ``l_ball10``), a page at a
  time: each cell has the name, and under it the board and number it's wired
  to (its ``number``). Each test's grid follows the first display: cells as
  big as fit them all on a page (up to twice 480 by
  80 pixels), or, with more than fit, cells of about 480 by 80 (4 by 9 on
  1920x720), a page at a time. ``maintenance: columns`` and ``rows`` fix it.
  - **Switches:** white while inactive, green while active, red when it hasn't
    gone active in the auditor's ``missing_switch_min_games`` games (check it).
    The flippers turn the pages. A game's ``switch_sound`` plays as each one
    closes, to hear it from the playfield.
  - **Coils:** the flippers pick one (yellow), start pulses it with its own
    pulse. The engine's coil limits apply, as everywhere. Flippers' hold
    coils aren't in it. A ball device's eject coil, with a ball in the
    device, ejects it through the device, so the ball is expected where it
    goes.
  - **Lights:** the flippers pick one (yellow), and it blinks on the
    playfield; everything else is off, shows included. Start turns them all
    on, to spot one that's out, and start again goes back to one at a time.
- **Adjustments:** each operator setting (``settings.entries()``), its value;
  start changes it (the flippers choose, start saves, both flippers leave it
  as it was). The first is the machine's ``volume``: while it's being
  chosen, everything already playing plays at the choice. Then RESET
  SETTINGS (to their defaults) and RESET HIGH SCORES (with the high score
  mode), start twice each.
- **Coil strength:** each coil, and how hard it fires: SOFTEST, SOFT, NORMAL
  (the config's pulse), STRONG or STRONGEST. Start changes it (the flippers
  choose), and start again saves it and fires it, to see. It's kept across
  restarts, until the config's pulse for that coil changes. RESET COIL
  STRENGTHS (start twice) puts them all back to NORMAL.
- **Audits:** the totals (games and balls played, play time, the average
  game), the high scores, then the auditor's events, players and switches
  that haven't gone active in a while (unless ``auditor: enabled: false``); the
  last line resets them (start twice).
- Ball search is off while it runs.

It posts MPF's ``service_mode_entered`` and ``service_mode_exited`` (ball
saves turn off on the first, as in MPF).
"""

import asyncio
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, ClassVar

from vukery.core.errors import ConfigError
from vukery.core.switches import Switch
from vukery.core.update import Update, reboot, update, update_os
from vukery.devices.coil import NORMAL, Coil
from vukery.devices.light import Light, LightConfig
from vukery.media.fonts import DEFAULT
from vukery.media.scenes import Scene, SceneFunction, Text, scene, scene_name
from vukery.modes.built_in import BuiltIn
from vukery.modes.credits import Credits, earnings_lines
from vukery.modes.high_score import HighScore

COLUMNS, ROWS = 4, 9                       # a test's page without a display to size it by
CELL_WIDTH, CELL_HEIGHT = 480, 80          # pixels: how big a cell is, about, by default
NAME_LENGTH = 36                           # longer names are cut, to fit a cell
LIGHTS_KEY = "maintenance"
BLINK_SECONDS = 0.25                       # the light test's picked light: on, off, on…
TITLE = "ffcc00"
WHITE, BLACK = "ffffff", "000000"

# a test's cell: (background, text)
OPEN = (WHITE, BLACK)                      # a switch, open
CLOSED = ("00c000", BLACK)                 # a switch, active
MISSING = ("c00000", WHITE)                # a switch that hasn't gone active in a while
PLAIN = ("202020", WHITE)                  # a coil or a light
PICKED = (TITLE, BLACK)                    # the coil or light the flippers are on
EMPTY = (BLACK, WHITE)
BORDER = "808080"


@scene
def maintenance_menu() -> Scene:
    return Scene(
        Text("{maintenance.title}", y=0.85, size=0.1, color=TITLE),
        Text("{maintenance.item}", y=0.5, size=0.15),
        Text("{maintenance.position}", y=0.2, size=0.07),
        Text("{maintenance.message}", y=0.08, size=0.06, color="00c000"),
    )


def grid(title: str, columns: int = COLUMNS, rows: int = ROWS) -> Scene:
    """A test's page: a title, the cells, down the columns (a name, and its board and number under
    it, smaller), and a line for where you are and what start does."""
    step = 0.86 / rows                     # the cells fill from 0.93 down to 0.07

    def cell(i: int) -> Scene:
        slot = f"maintenance.cell_{i + 1}"
        color = f"{{{slot}_color}}"
        name = Text(f"{{{slot}}}", x=0.03, y=0.66, size=0.48, color=color, anchor="left")
        number = Text(f"{{{slot}_number}}", x=0.03, y=0.24, size=0.3, color=color, anchor="left")
        inside = Scene(name, number, background=f"{{{slot}_background}}")
        border = Scene(inside.placed(width=0.98, height=0.9), background=f"{{{slot}_border}}")

        column, row = i // rows, i % rows
        return border.placed(
            x=(column + 0.5) / columns,
            y=0.93 - step * (row + 0.5),
            width=1 / columns - 0.004,
            height=step * 0.97,
        )

    heading = Text(title, x=0.01, y=0.965, size=0.05, color=TITLE, anchor="left")
    where = Text("{maintenance.position}", x=0.99, y=0.965, size=0.05, anchor="right")
    hint = Text("{maintenance.hint}", y=0.03, size=0.045)

    return Scene(heading, where, *(cell(i) for i in range(columns * rows)), hint)


def grid_scene(name: str, title: str, columns: int, rows: int) -> SceneFunction:
    """A test's scene function, named ``name``, with a grid this size."""

    def page() -> Scene:
        return grid(title, columns, rows)

    page.__name__ = name
    return scene(page)


# the look's defaults: the mode makes them again at the machine's grid size (maintenance: columns,
# rows), under the same names
maintenance_switches = grid_scene("maintenance_switches", "SWITCHES", COLUMNS, ROWS)
maintenance_coils = grid_scene("maintenance_coils", "COILS", COLUMNS, ROWS)
maintenance_lights = grid_scene("maintenance_lights", "LIGHTS", COLUMNS, ROWS)


@scene
def maintenance_adjustments() -> Scene:
    return Scene(
        Text("ADJUSTMENTS", y=0.85, size=0.1, color=TITLE),
        Text("{maintenance.name}", y=0.6, size=0.1),
        Text("{maintenance.value}", y=0.4, size=0.13, color="{maintenance.value_color}"),
        Text("{maintenance.position}", y=0.15, size=0.07),
    )


@scene
def maintenance_strength() -> Scene:
    return Scene(
        Text("COIL STRENGTH", y=0.85, size=0.1, color=TITLE),
        Text("{maintenance.name}", y=0.6, size=0.1),
        Text("{maintenance.value}", y=0.4, size=0.13, color="{maintenance.value_color}"),
        Text("{maintenance.position}", y=0.15, size=0.07),
    )


@scene
def maintenance_audits() -> Scene:
    return Scene(
        Text("AUDITS", y=0.85, size=0.1, color=TITLE),
        Text("{maintenance.name}", y=0.6, size=0.1),
        Text("{maintenance.value}", y=0.4, size=0.13),
        Text("{maintenance.position}", y=0.15, size=0.07),
    )


@dataclass(frozen=True)
class MenuItem:
    """A game's own menu item: picking it runs ``action(mode)``. What it returns (a short text)
    shows under the menu for a moment (``DONE`` if it returns nothing)."""

    label: str
    action: Callable[[Any], str | None]


def _restart(mode: Any) -> str:
    """Close vukery, once the display has said so. The service starts it again."""
    mode.delay("restart", RESTART_SECONDS, lambda: mode.machine.stop("RESTART, in maintenance"))
    return "RESTARTING"


def _update(mode: Any) -> str:
    """Bring the game up to its newest release, then restart into it."""
    mode.start_update()
    return "UPDATING"


RESTART_SECONDS = 0.5
RESTART = MenuItem("RESTART", _restart)
REBOOT_PROMPT = "NEW VUKERY-OS INSTALLED, PRESS START TO REBOOT"
REBOOTING = "REBOOTING"
CANT_REBOOT = "CAN'T REBOOT: SWITCH IT OFF AND ON"    # an older vukery-os
UPDATE = MenuItem("UPDATE", _update)        # with RESTART, in a game that's a git checkout
RESET_AUDITS = "RESET AUDITS"
RESET_EARNINGS = "RESET EARNINGS"          # with the credits mode
RESET_SETTINGS = "RESET SETTINGS"          # every setting back to its default
RESET_HIGH_SCORES = "RESET HIGH SCORES"
RESET_STRENGTHS = "RESET COIL STRENGTHS"   # every coil back to the config's pulse
MENUS = {"menu": "MAINTENANCE", "tests": "TESTS"}
TESTS = ("switches", "coils", "lights")
LISTS = ("adjustments", "strength", "audits")      # a line at a time
UP: dict[str, str] = {
    **{page: "menu" for page in ("tests", *LISTS)},
    **{page: "tests" for page in TESTS},
}


class _Sizing(BuiltIn, built_in=True):
    """Its pages: the menus, and each test's grid, sized to the first display."""

    look: ClassVar[Any]
    items: ClassVar[tuple[MenuItem, ...]]
    message_seconds: ClassVar[float]
    # menu, tests, switches, coils, lights, adjustments, strength or audits
    page = "menu"
    # the value being chosen for a setting, or a coil's strength (None: not editing)
    editing: Any = None
    _confirming = False           # start pressed once on a RESET line
    is_all_on = False             # the light test: every light on
    _blink_on = False
    index: dict[str, int]
    grids: dict[str, tuple[int, int]]
    _page_scenes: dict[str, SceneFunction]

    def _display_size(self) -> tuple[int, int] | None:
        displays = list(self.machine.config.section("displays").values())
        if not displays:
            return None

        width, height = int(displays[0].get("width", 0)), int(displays[0].get("height", 0))
        return (width, height) if width and height else None

    def _grid_size(self, count: int) -> tuple[int, int]:
        """A test's grid. ``maintenance: columns`` and ``rows`` fix it. Otherwise it follows the
        first display: the biggest cells (up to about twice 480 by 80 pixels, and never taller
        for their width, so names fit) that show every one on a page, or, when they don't fit,
        as many cells of about 480 by 80 as the display holds, a page at a time."""
        size = self._display_size()
        most = _most(size)
        columns, rows = _fixed(self.machine.config.section("maintenance"))
        if columns is not None or rows is not None:
            return columns or most[0], rows or most[1]
        if size is None or count > most[0] * most[1]:
            return most
        return _fitted(count, size, most)

    def cells(self, page: str) -> int:
        """How many cells a test's page has."""
        columns, rows = self.grids[page]
        return columns * rows

    def _scenes_by_page(self) -> dict[str, SceneFunction]:
        """Each page's scene: the look's, with the tests' grids made at this machine's size
        (unless a game's look brings its own)."""
        look = self.look
        sized = {
            page: (
                grid_scene(scene_name(default), page.upper(), *self.grids[page])
                if getattr(look, page) is default
                else getattr(look, page)
            )
            for page, default in (
                ("switches", maintenance_switches),
                ("coils", maintenance_coils),
                ("lights", maintenance_lights),
            )
        }
        return {
            "menu": look.menu,
            **sized,
            "adjustments": look.adjustments,
            "strength": look.strength,
            "audits": look.audits,
        }

    def scene_functions(self) -> tuple[SceneFunction, ...]:
        return tuple(self._page_scenes.values())

    def _scene(self, page: str) -> SceneFunction:
        return self._page_scenes["menu" if page in MENUS else page]

    def _things(self, page: str) -> list[str]:
        match page:
            case "switches":
                return list(self.machine.switches.switches)
            # by name, so similar lights are together: a config often lists them by board
            case "lights":
                return sorted(self.machine.lights, key=_by_name)
            # not a flipper's hold coil: a hold winding isn't made to be pulsed on its own
            case "coils":
                holds = {
                    flipper.hold_coil.name
                    for flipper in self.machine.flippers.values()
                    if flipper.hold_coil is not None
                }
                return [name for name in self.machine.coils if name not in holds]
            case _:
                return []

    def _pages(self, page: str) -> int:
        return max(1, -(-len(self._things(page)) // self.cells(page)))

    def menu(self, page: str = "menu") -> list[tuple[str, str | MenuItem]]:
        """A menu's items: each one's label, and its page or the game's item."""
        if page == "tests":
            return [(name.upper(), name) for name in TESTS]

        pages: list[tuple[str, str | MenuItem]] = [
            ("TESTS", "tests"),
            ("ADJUSTMENTS", "adjustments"),
            ("COIL STRENGTH", "strength"),
            ("AUDITS", "audits"),
        ]
        return [*pages, *((item.label, item) for item in (*self.items, *self._service_items()))]

    def _service_items(self) -> tuple[MenuItem, ...]:
        """What only makes sense when vuk on's service starts vukery again after it closes."""
        if not self.machine.is_service:
            return ()
        if (self.machine.config.game_dir / ".git").exists():
            return (UPDATE, RESTART)
        return (RESTART,)


class _Audits(_Sizing, built_in=True):
    """The audits' lines: the totals, the earnings, the high scores and the auditor's."""

    def _audits(self) -> list[tuple[str, str]]:
        """The totals every machine keeps, the high scores, then the auditor's (with an
        ``auditor:`` section)."""
        lines = [*self._totals(), *self._earnings(), *self._high_scores()]
        return [*lines, *self._auditors()] if self.machine.auditor.on else lines

    def _totals(self) -> list[tuple[str, str]]:
        totals = self.machine.auditor.audits.get("totals", {})
        games, seconds = int(totals.get("games", 0)), float(totals.get("seconds", 0))
        # games MPF counted weren't timed
        timed = games - int(totals.get("untimed", 0))
        return [
            ("GAMES PLAYED", f"{games:,}"),
            ("BALLS PLAYED", f"{int(totals.get('balls', 0)):,}"),
            ("PLAY TIME", _duration(seconds)),
            ("AVERAGE GAME", _duration(seconds / timed if timed > 0 else 0)),
        ]

    def _auditors(self) -> list[tuple[str, str]]:
        auditor = self.machine.auditor
        lines = [
            (event.upper(), f"{int(count):,}")
            for event, count in auditor.audits.get("events", {}).items()
        ]
        for name, entry in auditor.audits.get("player", {}).items():
            top = entry.get("top") or [0]
            lines += [
                (f"{name.upper()} BEST", f"{int(top[0]):,}"),
                (f"{name.upper()} AVERAGE", f"{int(entry.get('average', 0)):,}"),
                (f"{name.upper()} PLAYERS", f"{int(entry.get('total', 0)):,}"),
            ]
        return lines + [
            (f"{switch.upper()} MISSING", f"{games} GAMES")
            for switch, games in auditor.missing_switches()
        ]

    def _high_scores(self) -> list[tuple[str, str]]:
        """Each high score table's entries: its label, and who and how much."""
        high_score = self._high_score()
        if high_score is None:
            return []

        return [
            (label.upper(), f"{name} {high_score.formatted(category, value)}")
            for category, rows in high_score.tables.items()
            for label, (name, value) in zip(high_score.categories[category], rows, strict=False)
        ]

    def _earnings(self) -> list[tuple[str, str]]:
        """What the credits mode took, with credits."""
        credit = self._credits()
        if credit is None:
            return []
        return [(name.upper(), value) for name, value in earnings_lines(credit.earnings)]

    def _credits(self) -> Credits | None:
        """The built-in credits mode (or a subclass), if the game has it."""
        mode = self.machine.modes.modes.get("credits")
        return mode if isinstance(mode, Credits) else None

    def _high_score(self) -> HighScore | None:
        """The built-in high score mode (or a subclass), if the game has it."""
        mode = self.machine.modes.modes.get("high_score")
        return mode if isinstance(mode, HighScore) else None


class _Lines(_Audits, built_in=True):
    """The lines of the adjustments and coil strength pages, and the RESET lines after them."""

    def _setting(self) -> Any:
        return self.machine.settings.entries()[self.index["adjustments"]]

    def _strength_coils(self) -> list[Coil]:
        """The coils with a strength to choose: those that pulse, and are wired."""
        coils = [self.machine.coils[name] for name in self._things("coils")]
        return [coil for coil in coils if coil.config.is_wired and coil.pulse_ms() > 0]

    def _coil(self) -> Coil:
        return self._strength_coils()[self.index["strength"]]

    def _reset_strengths(self) -> None:
        for coil in self.machine.coils.values():
            if coil.strength != NORMAL:
                self.machine.set_coil_strength(coil.name, NORMAL)

    def _resets(self, page: str) -> dict[str, Callable[[], None]]:
        """The RESET lines at the end of a page, and what each does."""
        match page:
            case "adjustments":
                return {RESET_SETTINGS: self.machine.settings.reset, **self._high_scores_reset()}
            case "strength" if self._strength_coils():
                return {RESET_STRENGTHS: self._reset_strengths}
            case "audits":
                return {RESET_AUDITS: self.machine.auditor.reset, **self._earnings_reset()}
            case _:
                return {}

    def _high_scores_reset(self) -> dict[str, Callable[[], None]]:
        high_score = self._high_score()
        return {RESET_HIGH_SCORES: high_score.reset} if high_score is not None else {}

    def _earnings_reset(self) -> dict[str, Callable[[], None]]:
        credit = self._credits()
        return {RESET_EARNINGS: credit.reset_earnings} if credit is not None else {}

    def _reset(self, page: str) -> tuple[str, Callable[[], None]] | None:
        """The RESET line the page is on, if it's on one."""
        entries = self._entries(page)
        if not entries:
            return None

        label = entries[min(self.index[page], len(entries) - 1)][0]
        action = self._resets(page).get(label)
        return None if action is None else (label, action)

    def _entries(self, page: str) -> list[tuple[str, str]]:
        """A page's lines: a name and its value, then the RESET lines."""
        return [*self._lines(page), *((label, "") for label in self._resets(page))]

    def _lines(self, page: str) -> list[tuple[str, str]]:
        match page:
            case "adjustments":
                settings = self.machine.settings
                return [
                    (s.label.upper(), settings.label(s.name).upper()) for s in settings.entries()
                ]
            case "strength":
                return [
                    (coil.name.upper(), _strength(coil.strength, coil.pulse_ms()))
                    for coil in self._strength_coils()
                ]
            case "audits":
                return self._audits()
            case _:
                return []


class _Grids(_Lines, built_in=True):
    """The tests' grids: each cell's name, number and colors, and the light test's lights."""

    switch_sound: ClassVar[str | None]
    is_inside: bool

    def _check_switch_sound(self) -> None:
        sounds = self.machine.sounds
        if self.switch_sound is not None and not (
            self.switch_sound in sounds.sounds or self.switch_sound in sounds.pools
        ):
            raise ConfigError(
                f"{type(self).__name__}: switch_sound: no sound or sound pool named "
                f"{self.switch_sound!r}"
            )

    def switch_changed(self, name: str, state: int) -> None:
        """The door saw a switch change: the switch test shows it (and plays ``switch_sound`` as
        one goes active)."""
        if not (self.is_inside and self.page == "switches"):
            return

        self._publish_grid("switches")
        if state and self.switch_sound is not None:
            self.play_sound(self.switch_sound)

    def _device(self, page: str, name: str) -> Switch | Coil | Light:
        match page:
            case "switches":
                return self.machine.switches[name]
            case "coils":
                return self.machine.coils[name]
            case _:
                return self.machine.lights[name]

    def _number(self, page: str, name: str) -> str:
        """Where it's wired: its ``number`` (a light's channels, when it has those instead)."""
        device = self._device(page, name)
        if not device.config.is_wired:
            return "NOT WIRED"
        if isinstance(device, Light):
            return _light_number(device.config)
        return device.config.number

    def _look_of(self, page: str, name: str, picked: bool, missing: set[str]) -> tuple[str, str]:
        match page:
            case "switches" if self.machine.switches[name].state:
                return CLOSED
            case "switches":
                return MISSING if name in missing else OPEN
            case "lights" if self.is_all_on:
                return OPEN
            case _:
                return PICKED if picked else PLAIN

    def _publish_grid(self, page: str) -> None:
        things = self._things(page)
        sheet = self.index[page] if page == "switches" else self.index[page] // self.cells(page)
        picked = None
        if page != "switches" and self.index[page] < len(things):
            picked = things[self.index[page]]
        pages = self._pages(page)
        self.publish(
            **self._sheet(page, things, sheet, picked),
            position=f"PAGE {sheet + 1}/{pages}" if pages > 1 else "",
            hint=self._hint(page, things),
        )
        if page == "lights":
            self._show_lights()

    def _sheet(
        self,
        page: str,
        things: list[str],
        sheet: int,
        picked: str | None,
    ) -> dict[str, Any]:
        """A page of a test's cells: each one's name, number and colors."""
        cells = self.cells(page)
        shown = things[sheet * cells:(sheet + 1) * cells]
        missing = {name for name, _ in self.machine.auditor.missing_switches()}
        values: dict[str, Any] = {}
        for slot, name in enumerate(shown, start=1):
            look = self._look_of(page, name, name == picked, missing)
            values |= _cell(slot, name, self._number(page, name), look)
        for slot in range(len(shown) + 1, cells + 1):
            values |= _cell(slot, None, "", EMPTY)
        return values

    def _hint(self, page: str, things: list[str]) -> str:
        if not things:
            return "NONE"
        if page == "switches":
            pages = "FLIPPERS: PAGES   " if self._pages("switches") > 1 else ""
            return f"{pages}BOTH FLIPPERS: BACK"
        return f"{self._start_does(page, things)}   BOTH FLIPPERS: BACK"

    def _start_does(self, page: str, things: list[str]) -> str:
        if page == "coils":
            return f"{things[self.index['coils']]}   START PULSES"
        if self.is_all_on:
            return "ALL ON   START: ONE AT A TIME"
        return f"{things[self.index['lights']]}   START: ALL ON"

    def _show_lights(self) -> None:
        """All on, or only the picked light, blinking; everything else off, shows included."""
        lights = self._things("lights")
        picked = lights[self.index["lights"]] if lights else None
        for name, light in self.machine.lights.items():
            on = self.is_all_on or (name == picked and self._blink_on)
            light.color(WHITE if on else BLACK, priority=self.priority, key=LIGHTS_KEY)

    def _blink(self) -> None:
        self._blink_on = not self._blink_on
        self._show_lights()
        self.delay("blink", BLINK_SECONDS, self._blink)


class _Publishing(_Grids, built_in=True):
    """Going to a page, and what its scene reads."""

    def _go(self, page: str) -> None:
        self._leave_page()
        self.page = page
        self.show_scene(self._scene(page))
        if page == "lights":
            self._blink()
        self._refresh()

    def _leave_page(self) -> None:
        self.editing, self._confirming = None, False
        self._try_volume()
        self.is_all_on = False
        self.cancel_delay("blink")
        if self.page == "lights":
            for light in self.machine.lights.values():
                light.remove(LIGHTS_KEY)
        self.remove_scene(self._scene(self.page))

    def _refresh(self) -> None:
        match self.page:
            case "menu" | "tests" as page:
                self._publish_menu(page)
            case "adjustments" | "strength" | "audits" as page:
                self._publish_entry(page)
            case "switches" | "coils" | "lights" as page:
                self._publish_grid(page)
            case _:
                pass

    def _publish_menu(self, page: str) -> None:
        menu = self.menu(page)
        self.publish(
            title=MENUS[page],
            item=menu[self.index[page]][0],
            position=f"{self.index[page] + 1}/{len(menu)}",
        )

    def _publish_entry(self, page: str) -> None:
        entries = self._entries(page)
        if not entries:
            self.publish(name="NONE", value="", value_color=WHITE, position="0/0")
            return
        index = self.index[page] = min(self.index[page], len(entries) - 1)
        name, value = entries[index]
        value, color, hint = self._entry_look(page, name, value)
        self.publish(
            name=name,
            value=value,
            value_color=color,
            position=f"{index + 1}/{len(entries)}{hint}",
        )

    def _entry_look(self, page: str, name: str, value: str) -> tuple[str, str, str]:
        """A line's value, its color, and what start does, when it's not plain."""
        match page:
            case "adjustments" if self.editing is not None:
                return self._setting().values[self.editing].upper(), TITLE, "  START SAVES"
            case "strength" if self.editing is not None:
                chosen = _strength(self.editing, self._coil().strengths()[self.editing])
                return chosen, TITLE, "  START SAVES AND FIRES"
            case _ if name in self._resets(page):
                return "START AGAIN TO RESET" if self._confirming else "START RESETS", WHITE, ""
            case _:
                return value, WHITE, ""

    def _try_volume(self) -> None:
        """While the volume is being chosen, everything plays at the choice, to hear it."""
        media = self.machine.media
        if media is None:
            return

        match self.editing:
            case int() | float() as volume if self._setting().name == "volume":
                media.try_volume(float(volume))
            case _:
                media.try_volume(None)


class _Updating(_Publishing, built_in=True):
    """A game's menu item run, and UPDATE: the game, then vukery-os."""

    _updating: asyncio.Task[None] | None = None   # UPDATE, while git and uv work
    _reboot_ready = False         # UPDATE installed a new vukery-os: start reboots

    def _run(self, item: MenuItem) -> None:
        self.info_log("Menu item: %s", item.label)
        self.publish(message=item.action(self) or "DONE")
        self.delay("message", self.message_seconds, lambda: self.publish(message=""))

    def start_update(self) -> None:
        """Step: update the game, then vukery-os, unless an update is already running."""
        if self._updating is None or self._updating.done():
            self._updating = self.machine.create_task(self._update())

    async def _update(self) -> None:
        """The game, then vukery-os (on a machine that runs it): a new game restarts into it, a new
        vukery-os runs from the next power-on."""
        result = await update(self.machine.config.game_dir, progress=self._show)
        self.info_log("Update: %s", result.message)
        system = await update_os(progress=self._show)
        if system is not None:
            self.info_log("vukery-os update: %s", system.message)

        if system is not None and system.changed:
            # the reboot starts the new game too
            self._reboot_ready = True
            self._show(REBOOT_PROMPT)
            return
        self._restart_into(result, system)

    def _restart_into(self, result: Update, system: Update | None) -> None:
        """A new game restarts into it, unless a game started while it updated."""
        said = ", ".join(r.message for r in (result, system) if r is not None)
        if not result.changed:
            self._show(said, seconds=self.message_seconds * 2)
            return
        if self.machine.game is not None:
            self.warning_log("Updated, but a game started: it runs at the next restart")
            return
        self._show(f"{said}: RESTARTING")
        self.machine.clock.call_later(
            RESTART_SECONDS * 2,
            lambda: self.machine.stop("UPDATE, in maintenance"),
        )

    async def _reboot(self) -> None:
        if not await reboot():
            self._show(CANT_REBOOT)

    def _show(self, message: str, seconds: float | None = None) -> None:
        """A message under the menu, for ``seconds`` (as long as it takes, by default)."""
        self.cancel_delay("message")
        self.publish(message=message)
        if seconds is not None:
            self.delay("message", seconds, lambda: self.publish(message=""))


class _Moving(_Updating, built_in=True):
    """The flippers' moves: through a page, a choice, or back; and a coil fired."""

    def _step(self, by: int) -> None:
        match self.page:
            case "adjustments" | "strength" if self.editing is not None:
                self._choose(by)
            case page if count := self._count(page):
                self._confirming = self.is_all_on = False
                self.index[page] = (self.index[page] + by) % count
            case _:
                return
        self._refresh()

    def _count(self, page: str) -> int:
        """How many places the flippers move through on a page (0: it has none)."""
        match page:
            case "menu" | "tests":
                return len(self.menu(page))
            case "adjustments" | "strength" | "audits":
                return len(self._entries(page))
            case "switches":
                return self._pages(page)
            case _:
                return len(self._things(page))

    def _choose(self, by: int) -> None:
        """The flippers choose a setting's value, round and round, or a coil's strength."""
        if self.page == "adjustments":
            choices = list(self._setting().values)
            self.editing = choices[(choices.index(self.editing) + by) % len(choices)]
            self._try_volume()
        else:
            choices = list(self._coil().strengths())
            # it stops at the ends: past the strongest isn't the softest
            index = choices.index(self.editing) + by
            self.editing = choices[min(max(index, 0), len(choices) - 1)]

    def _back(self) -> None:
        if self.page == "menu":
            self.exit()
        elif self.editing is not None:
            self.editing = None   # back out of a change without saving it
            self._try_volume()
            self._refresh()
        else:
            self._go(UP[self.page])

    def exit(self) -> None:
        """Step: leave maintenance (the menu's EXIT, or the door closing)."""
        self.stop()

    def _pick_strength(self, coil: Coil) -> None:
        """Start choosing a coil's strength, or keep the choice, and fire it to see."""
        if self.editing is None:
            self.editing = coil.strength if coil.strength in coil.strengths() else NORMAL
            return

        self.machine.set_coil_strength(coil.name, self.editing)
        self.info_log("Coil strength: %s %s (%s ms)", coil.name, self.editing, coil.pulse_ms())
        self.editing = None
        self._fire(coil.name)

    def _fire(self, name: str) -> None:
        """Pulse a coil. A ball device's eject coil, with a ball in the device, ejects it through
        the device instead, so the ball is expected where it goes (otherwise the device thinks it
        lost a ball, and the playfield gains one that isn't there)."""
        device = next(
            (d for d in self.machine.ball_devices.values() if d.config.eject_coil == name),
            None,
        )
        if device is not None and device.available > 0:
            self.info_log("Coil test: %s ejects a ball", device.name)
            device.eject(1, device.targets[0] if device.targets else None)
            return
        self.info_log("Coil test: pulsing %s", name)
        self.machine.coils[name].pulse()


class _Picking(_Moving, built_in=True):
    """Start: what it picks on each page."""

    def _pick(self) -> None:
        if not self._reboot_ready:
            self._pick_on(self.page)
            return

        self._reboot_ready = False
        self._show(REBOOTING)
        self.machine.create_task(self._reboot())

    def _pick_on(self, page: str) -> None:
        if page in MENUS:
            self._open_item(page)
        elif (reset := self._reset(page)) is not None:
            self._pick_reset(page, reset)
        else:
            picks = {
                "adjustments": self._pick_setting,
                "strength": self._pick_coil_strength,
                "lights": self._pick_lights,
                "coils": self._pick_coil,
            }
            picks.get(page, lambda: None)()

    def _open_item(self, page: str) -> None:
        match self.menu(page)[self.index[page]]:
            case (_, str() as target):
                self._go(target)
            case (_, MenuItem() as item):
                self._run(item)

    def _pick_reset(self, page: str, reset: tuple[str, Callable[[], None]]) -> None:
        """Start once asks, start again resets."""
        if self._confirming:
            label, action = reset
            action()
            self.info_log("%s: done", label)
            if page == "audits":
                self.index["audits"] = 0
        self._confirming = not self._confirming
        self._try_volume()             # a settings reset may change the volume
        self._refresh()

    def _pick_setting(self) -> None:
        """Start choosing a setting's value, or save the choice."""
        name = self._setting().name
        if self.editing is None:
            self.editing = self.machine.settings.get(name)
        else:
            self.machine.settings.set(name, self.editing)
            self.info_log("Setting %s = %r", name, self.editing)
            self.editing = None
        self._try_volume()
        self._refresh()

    def _pick_coil_strength(self) -> None:
        if self._entries("strength"):
            self._pick_strength(self._coil())
            self._refresh()

    def _pick_lights(self) -> None:
        """All on, or one at a time again."""
        if self._things("lights"):
            self.is_all_on = not self.is_all_on
            self._refresh()

    def _pick_coil(self) -> None:
        if coils := self._things("coils"):
            self._fire(coils[self.index["coils"]])


class Maintenance(_Picking, built_in=True):
    """Working on the machine from its buttons and its display: tests, adjustments and audits (see
    the module's docstring)."""
    # plain text, not the game's font (media: font:): these are pages to read
    font = DEFAULT
    priority = 2_000_000           # above everything, tilt included, while it's in use
    start_on = ()                  # its door (below) starts it
    is_game = False

    @dataclass(frozen=True)
    class Look:
        """How it looks: the scene of each of its pages."""

        menu: SceneFunction = maintenance_menu
        switches: SceneFunction = maintenance_switches
        coils: SceneFunction = maintenance_coils
        lights: SceneFunction = maintenance_lights
        adjustments: SceneFunction = maintenance_adjustments
        strength: SceneFunction = maintenance_strength
        audits: SceneFunction = maintenance_audits

    message_seconds: ClassVar[float] = 2.0
    """Seconds a menu item's message shows under the menu."""
    items: ClassVar[tuple[MenuItem, ...]] = ()
    """The game's own menu items, after vukery's."""
    switch_sound: ClassVar[str | None] = None
    """A sound, or a pool, the switch test plays as each switch goes active, to hear it from the
    playfield."""
    look: ClassVar[Look] = Look()
    """The scene of each of its pages."""

    door: MaintenanceDoor | None = None   # set by the machine
    is_inside = False

    def __init__(self, machine: Any):
        super().__init__(machine)
        pages: tuple[str, ...] = ("menu", "tests", *TESTS, *LISTS)
        self.index: dict[str, int] = dict.fromkeys(pages, 0)
        self._handlers: list[Any] = []
        self._pressed: set[str] = set()    # flippers down since the last chord ended
        self._chord: set[str] = set()      # every flipper down in this chord
        self._check_switch_sound()

        # each test's grid: (columns, rows)
        self.grids = {page: self._grid_size(len(self._things(page))) for page in TESTS}
        self._page_scenes = self._scenes_by_page()

    # --- in and out (the door below starts it)

    def cue(self, cue: Any) -> None:
        """Its door opens it, with no game on: so does a cue."""
        cue.start(self.name)

    @property
    def is_in_use(self) -> bool:
        """Open, or opening: no game, and no attract, until it's closed."""
        return (self.is_active or self.is_starting) and not self.is_stopping

    def mode_start(self, **_: Any) -> None:
        self.info_log("Entering maintenance")
        self.is_inside = True
        self._reboot_ready = False         # a prompt left last time doesn't wait for start now
        # no searching (and pulsing coils) while someone works on it
        self.machine.ball_search.block()
        events = self.machine.events
        self._handlers = [
            events.add_handler("sw_start", self._start_pressed),
            *(
                events.add_handler(f"sw_{side}_flipper_active", self._flipper_down, side=side)
                for side in ("left", "right")
            ),
            *(
                events.add_handler(f"sw_{side}_flipper_inactive", self._flipper_up, side=side)
                for side in ("left", "right")
            ),
            events.add_handler("sw_service_enter", self._service, button="enter"),
            events.add_handler("sw_service_up", self._service, button="up"),
            events.add_handler("sw_service_down", self._service, button="down"),
            events.add_handler("sw_service_esc", self._service, button="esc"),
        ]
        # the buttons held to get in don't count when let go
        self._pressed, self._chord = set(), set()
        self.post("service_mode_entered")
        self._go("menu")

    def mode_stop(self, **_: Any) -> None:
        self.info_log("Leaving maintenance")
        self._leave_page()
        self.page = "menu"
        self.machine.events.remove_handlers(self._handlers)
        self._handlers = []
        self.is_inside = False
        self.machine.ball_search.unblock()
        self.post("service_mode_exited")

    def _start_pressed(self, **_: Any) -> None:
        self._pick()

    # --- the buttons

    def _flipper_down(self, side: str, **_: Any) -> None:
        self._pressed.add(side)
        self._chord.add(side)

    def _flipper_up(self, side: str, **_: Any) -> None:
        if side not in self._pressed:
            return
        self._pressed.discard(side)
        if self._pressed:
            return   # the chord ends when every flipper in it is up
        chord, self._chord = self._chord, set()
        if chord == {"left", "right"}:
            self._back()
        else:
            self._step(-1 if chord == {"left"} else 1)

    def _service(self, button: str, **_: Any) -> None:
        match button:
            case "enter":
                self._pick()
            case "up":
                self._step(1)
            case "down":
                self._step(-1)
            case _:
                self._back()



def _most(size: tuple[int, int] | None) -> tuple[int, int]:
    """As many cells of about 480 by 80 as the display holds."""
    if size is None:
        return COLUMNS, ROWS
    return max(1, round(size[0] / CELL_WIDTH)), max(1, round(size[1] / CELL_HEIGHT))


def _fixed(settings: dict[str, Any]) -> tuple[int | None, int | None]:
    """``maintenance: columns`` and ``rows``, if they're set."""
    columns, rows = settings.get("columns"), settings.get("rows")
    for value in (columns, rows):
        if value is not None and (isinstance(value, bool) or not isinstance(value, int)
                                  or value < 1):
            raise ConfigError(f"maintenance: columns and rows are whole numbers above 0, "
                              f"not {value!r}")
    return columns, rows


def _fitted(count: int, size: tuple[int, int], most: tuple[int, int]) -> tuple[int, int]:
    """The biggest cells that show all ``count`` on a page."""
    if count == 0:
        return 1, 1
    width, height = size

    def rows_for(columns: int) -> int:
        """Enough rows for them all, and enough that a cell is no taller, for its width, than
        480 by 80 (text grows with a cell's height: a long name still fits)."""
        shape = -(-height * columns * CELL_WIDTH // (width * CELL_HEIGHT))
        return max(-(-count // columns), shape)

    def fit(columns: int) -> tuple[float, int]:
        rows = rows_for(columns)
        scale = min(width / columns / CELL_WIDTH, height / rows / CELL_HEIGHT)
        return scale, -(columns * rows)       # bigger cells, then fewer empty ones

    # no fewer columns than keep a cell within twice 480 by 80
    fewest = min(most[0], max(1, -(-width // (2 * CELL_WIDTH))))
    columns = max(range(fewest, most[0] + 1), key=fit)
    return columns, rows_for(columns)


def _light_number(config: LightConfig) -> str:
    """A light's ``number``, or its channels' numbers."""
    if config.number:
        return config.number
    channels = config.channels or {}
    return " ".join(str(c.get("number", "")) for c in channels.values())


def _cell(slot: int, name: str | None, number: str, look: tuple[str, str]) -> dict[str, Any]:
    """A test's cell, as its scene reads it: an empty one has no name."""
    background, color = look
    cell = f"cell_{slot}"
    return {
        cell: (name or "")[:NAME_LENGTH],
        f"{cell}_number": number,
        f"{cell}_background": background,
        f"{cell}_color": color,
        f"{cell}_border": BLACK if name is None else BORDER,
    }


def _strength(strength: str, pulse_ms: int) -> str:
    return f"{strength.upper()} {pulse_ms} MS"


def _duration(seconds: float) -> str:
    """``1:02:03`` (an hour or more) or ``2:03``."""
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{secs:02}" if hours else f"{minutes}:{secs:02}"


class MaintenanceDoor:
    """The way in, always listening while maintenance is on: the combo, the service enter button,
    and no game starting while someone's getting in or it's in use. It also tells the switch test
    about switches."""

    def __init__(self, machine: Any, mode: Maintenance, hold: float) -> None:
        self.machine, self.mode, self.hold = machine, mode, hold
        self._timer: Any = None
        self._was_combo = False            # this start press had both flippers down with it
        mode.door = self
        self._listen(machine.events)
        machine.switches.monitors.append(self._switch_changed)

    def _listen(self, events: Any) -> None:
        events.add_handler("request_to_start_game", self._may_start_game, priority=1_000)
        events.add_handler("player_add_request", self._may_start_game, priority=1_000)
        events.add_handler("sw_start", self._start_pressed)
        for event in ("sw_left_flipper", "sw_right_flipper"):
            events.add_handler(event, self._button_pressed)
        for event in ("sw_start_inactive", "sw_left_flipper_inactive", "sw_right_flipper_inactive"):
            events.add_handler(event, self._let_go)
        events.add_handler("sw_service_enter", self._service_enter)

    def _is_open(self) -> bool:
        return not self.mode.is_in_use

    def _are_flippers_down(self) -> bool:
        """Both flipper buttons (tagged left_flipper and right_flipper) are down."""
        sides = [self.machine.switches.tagged(f"{side}_flipper") for side in ("left", "right")]
        return all(sides) and all(switch.state for switches in sides for switch in switches)

    def _is_start_down(self) -> bool:
        return any(switch.state for switch in self.machine.switches.tagged("start"))

    def _may_start_game(self, **_: Any) -> bool:
        """No game or player while it's in use, or from a start press that was part of the combo
        (someone getting in, or giving up on it)."""
        return not (self.mode.is_in_use or self._was_combo or self._are_flippers_down())

    def _start_pressed(self, **_: Any) -> None:
        self._was_combo = False
        self._button_pressed()

    def _button_pressed(self, **_: Any) -> None:
        """Start or a flipper went down: with all three down, in any order, the hold begins."""
        if not (self._is_start_down() and self._are_flippers_down()):
            return

        self._was_combo = True
        if self._is_open() and self._timer is None:
            self._timer = self.machine.clock.call_later(self.hold, self._enter)

    def _let_go(self, **_: Any) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _enter(self) -> None:
        self._timer = None
        self._open()

    def _service_enter(self, **_: Any) -> None:
        self._open()

    def _open(self) -> None:
        """In: a game going on ends where it is."""
        if not self._is_open():
            return

        game = self.machine.game
        if game is not None:
            self.machine.info_log("Maintenance: ending the game")
            game.abandon()
        self.mode.start()

    def _switch_changed(self, name: str, state: int) -> None:
        self.mode.switch_changed(name, state)


def _by_name(name: str) -> list[Any]:
    """Sorts names as people do: the numbers in them by their value (``l_ball2``, ``l_ball10``)."""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", name)]
