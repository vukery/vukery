"""Maintenance: working on the machine from the machine itself, with its buttons and its display.

vukery's counterpart of MPF's service mode, between games only. It's on when
``maintenance: enabled``: by default in production and test, not in
development. A machine left unattended without service switches is better
off without it (``vuk it``'s production config says so).

- **Getting in:** in attract, hold both flippers, then hold start too, for
  ``maintenance: hold`` seconds (2 by default). A start pressed while both
  flippers are down doesn't start a game. A machine with service buttons
  (switches tagged ``service_enter``, ``service_up``, ``service_down``,
  ``service_esc``, MPF's tags) can use those instead: enter gets in.
- **Around:** a flipper moves through the items (left back, right on), start
  picks one, and both flippers together go back, and out from the top.
  Service buttons do the same: up, down, enter, esc.
- **Switch test:** a bordered grid of ten slots, two columns of five. A
  switch takes the next empty slot the first time it closes and keeps it; it's
  green with black text while active. With all ten taken, a new switch takes
  the slot of the inactive switch hit longest ago, so switches that stay
  closed (a trough full of balls) stay put. The ones already active fill
  the first slots.
- **Lamp test:** one light at a time, white, with its name; the flippers
  step, start runs through them by itself (and stops).
- **Coil test:** pick a coil and start pulses it with its own pulse. The
  engine's coil limits apply, as everywhere. Flippers' hold coils aren't in
  it. A ball device's eject coil, with a ball in the device, ejects it
  through the device, so the ball is expected where it goes.
- Ball search is off while it runs.

It posts MPF's ``service_mode_entered`` and ``service_mode_exited`` (ball
saves turn off on the first, as in MPF).
"""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import count
from typing import Any, ClassVar

from vukery.media.scenes import Scene, SceneFunction, Text, scene
from vukery.modes.built_in import BuiltInMode

ITEMS = ("SWITCH TEST", "LAMP TEST", "COIL TEST")
GRID = 10                                  # two columns of five
LIGHTS_KEY = "maintenance"
WHITE = "ffffff"
ACTIVE_BACKGROUND = "00c000"   # a switch test slot while its switch is active


@scene
def maintenance_menu() -> Scene:
    return Scene(Text("MAINTENANCE", y=0.85, size=0.1, color="ffcc00"),
                 Text("{maintenance.item}", y=0.5, size=0.15),
                 Text("{maintenance.position}", y=0.2, size=0.07))


@scene
def maintenance_switches() -> Scene:
    def cell(i: int) -> Scene:   # a bordered slot: green with black text while its switch is active
        slot = f"maintenance.switch_{i + 1}"
        inside = Scene(Text(f"{{{slot}}}", size=0.45, color=f"{{{slot}_color}}"),
                       background=f"{{{slot}_background}}").placed(width=0.96, height=0.84)
        return Scene(inside, background="808080").placed(x=0.25 + 0.5 * (i // 5), y=0.78 - 0.155 * (i % 5),
                                                          width=0.48, height=0.145)

    return Scene(Text("SWITCH TEST", y=0.94, size=0.07, color="ffcc00"), *(cell(i) for i in range(GRID)),
                 Text("{maintenance.more}", y=0.05, size=0.05))


@scene
def maintenance_lamps() -> Scene:
    return Scene(Text("LAMP TEST", y=0.85, size=0.1, color="ffcc00"),
                 Text("{maintenance.name}", y=0.5, size=0.15),
                 Text("{maintenance.position}", y=0.2, size=0.07))


@scene
def maintenance_coils() -> Scene:
    return Scene(Text("COIL TEST", y=0.85, size=0.1, color="ffcc00"),
                 Text("{maintenance.name}", y=0.5, size=0.15),
                 Text("{maintenance.position}  START PULSES", y=0.2, size=0.07))


class Maintenance(BuiltInMode, built_in=True):
    customizable = frozenset({"lamp_test_seconds", "look"})
    priority = 2_000_000           # above everything, tilt included, while it's in use
    start_on = ()                  # its door (below) starts it
    game_mode = False
    stop_on_ball_end = False

    @dataclass(frozen=True)
    class Look:
        menu: SceneFunction = maintenance_menu
        switches: SceneFunction = maintenance_switches
        lamps: SceneFunction = maintenance_lamps
        coils: SceneFunction = maintenance_coils

    lamp_test_seconds: ClassVar[float] = 1.0   # how long each light stays on when the lamp test runs by itself
    look: ClassVar[Look] = Look()

    def __init__(self, machine: Any):
        super().__init__(machine)
        self.door: MaintenanceDoor | None = None   # set by the machine
        self.inside = False
        self.page = "menu"                 # menu, switches, lamps or coils
        self.index = {"menu": 0, "lamps": 0, "coils": 0}
        self.running = False               # the lamp test, by itself
        self._handlers: list[Any] = []
        self._pressed: set[str] = set()    # flippers down since the last chord ended
        self._chord: set[str] = set()      # every flipper down in this chord
        self._slots: list[str | None] = [None] * GRID   # the switch test's grid, in order
        self._hit: dict[str, int] = {}     # when each switch in it was last hit (an order)
        self._hits = count(1)

    def scene_functions(self) -> tuple[SceneFunction, ...]:
        look = self.look
        return (look.menu, look.switches, look.lamps, look.coils)

    # --- in and out (the door below starts it)

    def mode_start(self, **_: Any) -> None:
        self.info_log("Entering maintenance")
        self.inside = True
        self.machine.ball_search.block()   # no searching (and pulsing coils) while someone works on it
        events = self.machine.events
        self._handlers = [
            events.add_handler("sw_start", self._start_pressed),
            *(events.add_handler(f"sw_{side}_flipper_active", self._flipper_down, side=side)
              for side in ("left", "right")),
            *(events.add_handler(f"sw_{side}_flipper_inactive", self._flipper_up, side=side)
              for side in ("left", "right")),
            events.add_handler("sw_service_enter", self._service, button="enter"),
            events.add_handler("sw_service_up", self._service, button="up"),
            events.add_handler("sw_service_down", self._service, button="down"),
            events.add_handler("sw_service_esc", self._service, button="esc"),
        ]
        self._pressed, self._chord = set(), set()   # the buttons held to get in don't count when let go
        self.post("service_mode_entered")
        self._go("menu")

    def mode_stop(self, **_: Any) -> None:
        self.info_log("Leaving maintenance")
        self._leave_page()
        self.page = "menu"
        self.machine.events.remove_handlers(self._handlers)
        self._handlers = []
        self.inside = False
        self.machine.ball_search.unblock()
        self.post("service_mode_exited")

    def exit(self) -> None:
        self.stop()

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
        match sorted(chord):
            case ["left", "right"]:
                self._back()
            case ["left"]:
                self._step(-1)
            case _:
                self._step(1)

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

    def _step(self, by: int) -> None:
        match self.page:
            case "menu":
                self.index["menu"] = (self.index["menu"] + by) % len(ITEMS)
            case "lamps" | "coils" as page if self._things(page):
                self.running = False
                self.cancel_delay("lamp_test")
                self.index[page] = (self.index[page] + by) % len(self._things(page))
            case _:
                return
        self._refresh()

    def _pick(self) -> None:
        match self.page:
            case "menu":
                self._go(("switches", "lamps", "coils")[self.index["menu"]])
            case "lamps":
                self.running = not self.running
                if self.running and self.index["lamps"] >= len(self._things("lamps")) - 1:
                    self.index["lamps"] = 0   # from the last one: run through again from the first
                if self.running:
                    self.delay("lamp_test", self.lamp_test_seconds, self._run_lamps)
                else:
                    self.cancel_delay("lamp_test")
                self._refresh()
            case "coils" if (coils := self._things("coils")):
                self._fire(coils[self.index["coils"]])
            case _:
                pass

    def _fire(self, name: str) -> None:
        """Pulse a coil. A ball device's eject coil, with a ball in the device, ejects it through the device
        instead, so the ball is expected where it goes (otherwise the device thinks it lost a ball, and the
        playfield gains one that isn't there)."""
        device = next((d for d in self.machine.ball_devices.values() if d.config.eject_coil == name), None)
        if device is not None and device.available > 0:
            self.info_log("Coil test: %s ejects a ball", device.name)
            device.eject(1, device.targets[0] if device.targets else None)
            return
        self.info_log("Coil test: pulsing %s", name)
        self.machine.coils[name].pulse()

    def _back(self) -> None:
        if self.page == "menu":
            self.exit()
        else:
            self._go("menu")

    def _run_lamps(self) -> None:
        if not self.running or self.page != "lamps":
            return
        lights = self._things("lamps")
        self.index["lamps"] = min(self.index["lamps"] + 1, len(lights) - 1)
        if self.index["lamps"] == len(lights) - 1:   # once through, then it stops on the last one
            self.running = False
        else:
            self.delay("lamp_test", self.lamp_test_seconds, self._run_lamps)
        self._refresh()

    # --- pages

    def _things(self, page: str) -> list[str]:
        match page:
            case "lamps":
                return list(self.machine.lights)
            case "coils":   # not a flipper's hold coil: a hold winding isn't made to be pulsed on its own
                holds = {flipper.hold_coil.name for flipper in self.machine.flippers.values()
                         if flipper.hold_coil is not None}
                return [name for name in self.machine.coils if name not in holds]
            case _:
                return []

    def _go(self, page: str) -> None:
        self._leave_page()
        self.page = page
        if page == "switches":
            self._start_switch_test()
        self.show_scene(getattr(self.look, page))
        self._refresh()

    def _leave_page(self) -> None:
        self.running = False
        self.cancel_delay("lamp_test")
        if self.page == "lamps":
            for light in self.machine.lights.values():
                light.remove(LIGHTS_KEY)
        self.remove_scene(getattr(self.look, self.page))

    def _refresh(self) -> None:
        match self.page:
            case "menu":
                self.publish(item=ITEMS[self.index["menu"]], position=f"{self.index['menu'] + 1}/{len(ITEMS)}")
            case "switches":
                self._publish_switches()
            case "lamps":
                self._publish_thing("lamps", self._light_up)
            case "coils":
                self._publish_thing("coils", None)
            case _:
                pass

    def _publish_thing(self, page: str, show: Callable[[str], None] | None) -> None:
        things = self._things(page)
        if not things:
            self.publish(name="NONE", position="0/0")
            return
        name = things[self.index[page]]
        auto = "  AUTO" if self.running else ""
        self.publish(name=name, position=f"{self.index[page] + 1}/{len(things)}{auto}")
        if show is not None:
            show(name)

    def _light_up(self, name: str) -> None:
        for light_name, light in self.machine.lights.items():
            light.color(WHITE if light_name == name else "000000", priority=self.priority, key=LIGHTS_KEY)

    # --- the switch test

    def switch_changed(self, name: str, state: int) -> None:
        """The door saw a switch change. A switch hit for the first time takes the next empty slot; with
        none left, the slot of the inactive switch hit longest ago (the trough's stay, active)."""
        if not (self.inside and self.page == "switches"):
            return
        if state:
            self._hit[name] = next(self._hits)
            if name not in self._slots:
                self._place(name)
        self._publish_switches()

    def _place(self, name: str) -> None:
        if None in self._slots:
            self._slots[self._slots.index(None)] = name
            return
        idle = [i for i, slot in enumerate(self._slots) if slot is not None and not self.machine.switches[slot].state]
        if idle:   # all ten taken: the oldest one that's open now makes room
            self._slots[min(idle, key=lambda i: self._hit.get(self._slots[i] or "", 0))] = name

    def _start_switch_test(self) -> None:
        """The slots start with the switches that are active now (balls in the trough), oldest first,
        but not the buttons held to get here (start picked it); those take a slot once they're hit."""
        self._slots = [None] * GRID
        self._hit = {}
        buttons = {s.name for tag in ("start", "left_flipper", "right_flipper") for s in self.machine.switches.tagged(tag)}
        for name in [n for n in (self.door.active if self.door is not None else []) if n not in buttons]:
            self._hit[name] = next(self._hits)
            self._place(name)

    def _publish_switches(self) -> None:
        values: dict[str, Any] = {}
        for i, name in enumerate(self._slots, start=1):
            active = name is not None and bool(self.machine.switches[name].state)
            values |= {f"switch_{i}": name or "",
                       f"switch_{i}_background": ACTIVE_BACKGROUND if active else "000000",
                       f"switch_{i}_color": "000000" if active else "ffffff"}
        hidden = [n for n, s in self.machine.switches.switches.items() if s.state and n not in self._slots]
        values["more"] = f"+{len(hidden)} MORE ACTIVE" if hidden else ""
        self.publish(**values)


class MaintenanceDoor:
    """The way in, always listening while maintenance is on: the combo, the service enter button, and
    no game starting while someone's getting in or it's in use. It also keeps the switch test's list."""

    def __init__(self, machine: Any, mode: Maintenance, hold: float) -> None:
        self.machine, self.mode, self.hold = machine, mode, hold
        self.active: list[str] = []   # active switches, oldest first
        self._timer: Any = None
        mode.door = self
        events = machine.events
        events.add_handler("request_to_start_game", self._may_start_game, priority=1_000)
        events.add_handler("sw_start", self._start_pressed)
        for event in ("sw_start_inactive", "sw_left_flipper_inactive", "sw_right_flipper_inactive"):
            events.add_handler(event, self._let_go)
        events.add_handler("sw_service_enter", self._service_enter)
        events.add_handler("reset_complete", self._power_on)
        machine.switches.monitors.append(self._switch_changed)

    def _open(self) -> bool:
        return self.machine.game is None and not (self.mode.active or self.mode.starting)

    def _flippers_down(self) -> bool:
        """Both flipper buttons (tagged left_flipper and right_flipper) are down."""
        sides = [self.machine.switches.tagged(f"{side}_flipper") for side in ("left", "right")]
        return all(sides) and all(switch.state for switches in sides for switch in switches)

    def _may_start_game(self, **_: Any) -> bool:
        """No game while it's in use, or while both flippers are down (someone's getting in)."""
        return not (self.mode.active or self.mode.starting or self._flippers_down())

    def _start_pressed(self, **_: Any) -> None:
        if self._open() and self._flippers_down():
            self._let_go()
            self._timer = self.machine.clock.call_later(self.hold, self._enter)

    def _let_go(self, **_: Any) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _enter(self) -> None:
        self._timer = None
        if self._open():
            self.mode.start()

    def _service_enter(self, **_: Any) -> None:
        if self._open():
            self.mode.start()

    def _power_on(self, **_: Any) -> None:
        self.active = [name for name, switch in self.machine.switches.switches.items() if switch.state]

    def _switch_changed(self, name: str, state: int) -> None:
        if name in self.active:
            self.active.remove(name)
        if state:
            self.active.append(name)
        self.mode.switch_changed(name, state)
