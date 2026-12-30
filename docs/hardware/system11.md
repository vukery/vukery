# System 11 on FAST (Retro controller and A/C relay)

!!! note "What works today"
    vukery supports the **FAST Retro controller** driving a Williams System 11
    (`fast: net: controller: sys11`), its matrix lamps and GI strings, and the
    **A/C relay overlay** (`system11:`). Both are ported from MPF's code and
    tested against MPF's mock FAST boards and virtual-time specs. They have
    **not yet run on a physical System 11 machine**: try them on the machine
    before playing a game on one. FAST Retro on WPC (`wpc89`, `wpc95`) comes
    with the first vukery game on a WPC machine.

**Swords of Vengeance is the proof.** It's a Williams Swords of Fury (System 11)
rebuilt on a FAST Retro controller, moved from MPF to vukery, and the game this
support is built for and checked on, as
[COMBAT](https://github.com/deathsave/combat) is for the Nano and
[Grand Prix](https://github.com/deathsave/grand-prix) for OPP boards. It plays in `vuk me` today, both its own game and the original
Swords of Fury's ROM in PinMAME, and its first run on the machine is what turns
"not yet run on a physical machine" into "runs a real machine".

A Williams System 11 machine (such as Swords of Fury) has one driver position
shared between A-side coils and C-side flashers, switched by an **A/C relay**.
On a FAST Retro controller:

- FAST's NET processor talks over one serial port (`sys11` hardware key `1100`,
  reported as `CH:1100,FF`). There are no I/O loop boards to configure: vukery
  registers FAST's single built-in `FP-RETRO-I/O` board (48 drivers, 96
  switches) for you.
- Switches, coils and lamps use System 11 / Fliptronics numbers (`s11`, `c01`,
  `l12`, `DIP3`, `FLRM`, `G01`), listed below.
- The optional A/C relay overlay in `system11:` drives the relay coil and
  routes coils with `a` or `c` suffixes to the A or C side.

## Config

Put the board and relay settings in `config/hardware.yaml` or
`config/environments/production.yaml` (where `hardware: platform: fast` lives).
`vuk it --organize` puts `system11` in `hardware.yaml`.

```yaml
hardware:
  platform: fast

fast:
  net:
    controller: sys11
    port: auto                 # found by USB ID and ID: handshake
    baud: 921600
    watchdog: 1s

system11:
  ac_relay_driver: c_ac_relay
  ac_relay_switch: s_ac_relay
  ac_relay_delay_ms: 400
  ac_relay_debounce_ms: 40
  prefer_a_side_event: prefer_a_side
  prefer_c_side_event: prefer_c_side
  will_queue_c_side_while_preferred: false
```

And the relay coil, relay switch, A/C coils and flashers in `coils.yaml` and
`switches.yaml` (coils and switches keep MPF's numbers):

```yaml
switches:
  s_ac_relay:
    number: s51                # S51: the switch address FAST's mode 25 reports on

coils:
  c_ac_relay:
    number: c20
    default_hold_power: 1.0
    max_hold_power: 1.0        # the A/C relay coil must hold at power 1.0
  c_outhole:
    number: c01a               # a = A side: C01 on the A side
    default_pulse_ms: 32
  f_left_loop:
    number: c09c               # c = C side: C09 on the C side (driver 8 on FAST Retro)
    default_pulse_ms: 120
  f_backglass:
    number: c19                # no suffix: a driver that never switches sides
    default_pulse_ms: 120
```

### `system11:` settings

| Setting | Default | Notes |
|---|---|---|
| `ac_relay_driver` | (required) | Name of the A/C relay coil in `coils:`. vukery checks it can hold at power 1.0. |
| `ac_relay_switch` | `null` | Switch in `switches:` that reports the relay's position. Leave `null` (or out) if the board times it instead. |
| `ac_relay_delay_ms` | `75` (ms) | With no `ac_relay_switch`, how long the relay takes to switch before its side's queued coils run. |
| `ac_relay_debounce_ms` | `0` (ms) | Extra time after a side's coils stop before the relay may switch away from that side. |
| `prefer_a_side_event` | `game_ended` | Event that makes A the preferred side (also preferred at startup, so the relay rests). |
| `prefer_c_side_event` | `game_will_start` | Event that makes C the preferred side (flashers answer without waiting for the relay). |
| `will_queue_c_side_while_preferred` | `true` | While preferring A (and while switching back to A), keep C-side flasher requests in the C queue instead of dropping them. |
| `platform` | `fast` | Accepted for MPF compatibility: leave out or set `fast`. Any other value is refused. |
| `is_debugging` | `false` | Log the overlay's decisions at debug level. |

On simulated platforms (`development` and `test`), a `system11:` section in the
config is ignored, just like `fast:`, so the same game runs in `vuk me` and in
specs with no relay board attached. On any other real platform (`cobrapin`),
having a `system11:` section is an error rather than silently running without
its relay.

## Numbers on a FAST Retro controller

Case doesn't matter (`c01a`, `C01A` and `FLRM`/`flrm` all work).

- **Switches:** `S11`–`S108` (`s11`…`s108`, rows 1–10, columns 1–8), direct
  switches `SD1`–`SD8`, Fliptronics `SF1`–`SF8`, and DIP switches `DIP1`–`DIP8`
  (same addresses as `SF1`–`SF8`: `0x58`–`0x5F`). Plain hex numbers aren't used
  on Retro; vukery refuses a switch number that isn't in FAST's Retro map.
- **Coils without an `a`/`c` suffix** are direct FAST drivers: `C01`–`C32`
  (`0x00`–`0x1F`), `C33`–`C44` (`0x24`–`0x2F`), and the flipper outputs `FLRM`,
  `FLRH`, `FLLM`, `FLLH`, `FURM`, `FURH`, `FULM`, `FULH` (`0x20`–`0x27`).
- **Coils ending in `a` or `c`** go through the A/C overlay. The suffix says
  which side of the relay the coil sits on, and is stripped to find the FAST
  driver (`c01a` drives `C01` on side A; `c09c` drives `C09` on side C). On FAST
  Retro's System 11 relay mapping, A-side circuits sit on drivers 0–7 and C-side
  circuits on drivers 8–15 (so `c09c` reaches driver index 8), while
  configurations persist per coil number.

## Hardware rules on System 11

The controller's own rules (flippers and `autofire_coils:` in `coils.yaml`,
as in [COMBAT](https://github.com/deathsave/combat) and [Grand Prix](https://github.com/deathsave/grand-prix))
run **on FAST directly**, with no USB round trip.
That works only for coils that don't change with the relay: `c22`, `c26`, `flrm`
and the other unsuffixed numbers above.

An A/C-switched coil (`c01a`, `c09c`) **cannot have a hardware rule**: the board
would fire it while the relay is on the other side. Setting one raises a
`ConfigError` that names the coil. Fire an A/C coil from a mode instead, on the
switch's event — vukery queues it on its side and switches the relay first:

```python
from vukery import Mode, on


class SaucerKick(Mode):
    start_on = "ball_started"

    @on.switch("s_saucer")
    def kick_saucer(self):
        self.machine.coils["c_saucer_eject"].pulse()
```

Holds and timed enables on A/C coils work through the overlay too. While a
side's coil is held on, the relay won't switch away from it until that coil is
released (or its pulse is done, plus `ac_relay_debounce_ms`).

## Matrix lamps and GI strings

Matrix lamps and GI strings live on the `lights:` section with `subtype:`:

```yaml
lights:
  l_outlane_left:
    number: l12
    subtype: matrix            # L11–L88; sent as L1:<lamp>,<brightness>
  l_backglass_logo:
    number: l73
    subtype: matrix
  gi_pf:
    number: G01                # G01–G08; sent as GI:<string>,<brightness>
    subtype: gi
    default_on_color: ffffff
```

- `matrix` maps `L11`–`L88` through FAST's Retro lamp map (`l12` → `01` on the
  wire, sent as `L1:01,...`) and takes one channel. `on()`, `off()` and
  `color(...)` set its brightness (`default_on_color: ffffff` is full
  brightness); `fade_ms` (or `fade_ms=` in code) steps brightness over time at
  `fast.net.lamp_hz` updates per second (default 30).
- `gi` maps `G01`–`G08` (`G01` → `00`, sent as `GI:00,...`) and fades at
  `fast.net.gi_hz` (default 30). On a non-Retro FAST controller `matrix` and
  `gi` take a plain lamp/GI number and send hex.

You can also set them from a mode with `self.light("l_outlane_left")` or
`self.light("gi_pf", color="808080")`, as on any light (see
[Lights](../devices/lights.md)).

## Digital outputs, GI relays and diverters belong in Python modes

MPF's `digital_outputs:` and `diverters:` sections are **game logic**: they say
which events turn a relay on and off, or which targets and switches steer a
diverter. In vukery — as [COMBAT](https://github.com/deathsave/combat) and
[Grand Prix](https://github.com/deathsave/grand-prix) were migrated — YAML holds
only the coil itself (its number and limits in `coils.yaml`) and the rule is a
small Python mode.

### A relay turned on and off by events (`digital_outputs:`)

Give the coil `can_enable: true` (and `default_hold_power` if it's not 1.0) in
`coils.yaml` so vukery lets a mode hold it on:

```yaml
coils:
  c_flipper_relay:               # MPF's flipper_enable_relay (number: c31)
    number: c31
    can_enable: true
    default_hold_power: 1.0
```

Then a mode turns it on and off on its events:

```python
from vukery import Mode, on


class FlipperRelay(Mode):
    start_on = "ball_will_start"
    stop_on = "ball_will_end"

    @on.event("ball_will_start", "enable_flippers")
    def enable_relay(self):
        self.machine.coils["c_flipper_relay"].enable()

    @on.event("ball_will_end", "disable_flippers", "service_mode_entered")
    def disable_relay(self):
        self.machine.coils["c_flipper_relay"].disable()
```

For an **inverted** relay (like an old System 11 GI enable relay where enabling
the coil cuts GI), swap the two handlers' bodies — call `.disable()` on your GI
event and `.enable()` on your lights-off event — and document the inversion in
a comment on the coil in `coils.yaml`. If GI is wired to the Retro controller's
own GI strings, `subtype: gi` lights above need no relay coil at all.

### A held diverter (`diverters:`)

Grand Prix's `loop_gate` mode is the pattern: `enable()` holds the coil within
its limits, `self.delay` releases it after `activation_time`, and a switch
releases it as the ball goes through:

```python
from vukery import Mode, on


class BridgeTop(Mode):
    start_on = "game_started"
    stop_on = "game_ended"

    def mode_start(self):
        self.is_bridge_enabled = False
        self.machine.coils["c_diverter_top"].disable()

    def mode_stop(self):
        self.is_bridge_enabled = False
        self.cancel_delay("release")
        self.machine.coils["c_diverter_top"].disable()

    @on.event("enable_bridge_top")
    def bridge_enabled(self):
        self.is_bridge_enabled = True

    @on.event("disable_bridge_top")
    def bridge_disabled(self):
        self.is_bridge_enabled = False
        self.cancel_delay("release")
        self.machine.coils["c_diverter_top"].disable()

    @on.switch("s_center_ramp_exit")
    def activate(self):
        if not self.is_bridge_enabled:
            return
        coil = self.machine.coils["c_diverter_top"]
        coil.enable()
        self.delay("release", 1.0, coil.disable)   # activation_time: 1s

    @on.switch("s_bridge_top")
    def ball_through(self):
        self.cancel_delay("release")
        self.machine.coils["c_diverter_top"].disable()
```

`c_diverter_top` (`c27`) and `c_diverter_bottom` (`c25`) on Swords of Vengeance
are unsuffixed FAST drivers, so they pulse and hold immediately with no relay
wait. (Routing balls to more than one playfield is a separate engine feature
that isn't in vukery yet; a diverter mode controls the coils and switches.)

## Safety and firmware

- **Watchdog:** `fast.net.watchdog` (default `1000` ms) turns every coil off on
  the controller if vukery stops talking to it. When vukery stops, it also stops
  the overlay's timers and handlers before closing the serial port.
- **Relay coil limits:** vukery checks `c_ac_relay` can hold at power 1.0 when it
  starts, and enforces every coil's pulse and hold limits on every call.
- **No board rules on A/C coils:** vukery refuses hardware rules on
  `System11Driver` coils so a rule can never fire the wrong side of the relay.
- **Firmware:** as MPF's Retro communicator, the Retro NET port must report
  firmware **2.06 or newer** (`ID:NET …`). The built-in `FP-RETRO-I/O` board is
  reported at the NET processor's firmware version.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `hardware: platform: fast`, `driverboards: sys11` | `hardware: platform: fast` and `fast: net: controller: sys11` (`driverboards:` isn't needed) |
| `hardware: coils: system11` / `switches: system11` | a `system11:` section in config: on FAST it puts coils through the overlay and configures switches on FAST |
| `system11: platform: fast` | optional (`platform: fast` or leave it out) |
| `system11: debug` | `is_debugging` |
| `system11: console_log` / `file_log` | `is_debugging: true`, or `logging: components:` (`system11: debug`) |
| `system11: queue_c_side_while_preferred` | `will_queue_c_side_while_preferred` |
| Coil numbers `c01a` / `c09c` | unchanged, on `system11` |
| `s11`, `DIP3`, `c20`, `FLRM`, `l12`, `G01` numbers | unchanged on `controller: sys11` |
| `digital_outputs:` | a Python mode turning the coil on and off (`enable()` / `disable()`) |
| `diverters:` | a Python mode holding and releasing the coil, as [Grand Prix](https://github.com/deathsave/grand-prix)'s `loop_gate` does ([Rules from parts](../modes/rules.md#gates-and-diverters)) |
| `autofire_coils:` on a `...a` or `...c` coil | a Python mode (`@on.switch` → `coil.pulse()`); board rules only run on unsuffixed coils |
| `fast: aud:` (FAST Audio board) | not supported: vukery plays sound through its own `sound_system:` (see [Sound](../media/sound.md)) |
