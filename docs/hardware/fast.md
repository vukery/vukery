# FAST hardware

!!! note "Where each controller stands"
    The **FAST Nano** is supported: its NET port (I/O boards, switches,
    coils) and its RGB port (LEDs). It's tested against MPF's mock FAST
    boards, and runs a real machine
    ([COMBAT](https://github.com/deathsave/combat)'s Nano, three I/O
    boards), playing games at the shop. The **Neuron**'s switches and coils
    (`controller: neuron`) pass MPF's Neuron scenarios, but haven't run a
    machine yet. The **FAST Retro** controller (`controller: sys11`, for Williams
    System 11 driver boards) is supported: switches, coils, matrix lamps and GI
    strings, with the A/C relay overlay described on the
    [System 11 page](system11.md). It's built for Swords of Vengeance and runs
    that machine, and every push tests it against MPF's mock boards and specs. Retro on WPC
    (`wpc89`, `wpc95`) comes with the first vukery game on a WPC machine. The Neuron's
    **EXP** expansion boards, and so the LEDs on them, come with the first
    game that has them.

vukery's FAST support is ported from MPF's, so the `fast:` section of an
MPF config mostly carries over (vukery's renamed keys like `is_debugging`
are listed in [Coming from MPF](../getting-started/coming-from-mpf.md)).

## Config

```yaml
fast:
  net:
    controller: nano
    port: auto            # or a device, e.g. /dev/ttyUSB1
    io_loop:
      pf3208:
        model: FP-I/O-3208
        order: 1
      pf0804:
        model: FP-I/O-0804
        order: 2
  rgb:
    port: auto
```

### `net:`

| Setting | Default | Notes |
|---|---|---|
| `controller` | (required) | `nano`, `neuron` (switches and coils, not yet run on a machine), or `sys11` for a FAST Retro controller on System 11 (see [System 11](system11.md)). `wpc89` and `wpc95` are refused until a vukery game has a WPC machine. |
| `port` | `auto` | One device or a list. `auto` detects it (see below). |
| `io_loop` | | Your I/O boards on a Nano or Neuron: a name for each, with its `model` and its `order` in the loop (starting at 1, no gaps). Leave out on a Retro controller. |
| `baud` | `921600` | |
| `watchdog` | `1000` (ms) | If vukery stops talking to the board for this long, the board turns every coil off |
| `gi_hz` | `30` | GI brightness updates per second while a GI fade runs (`subtype: gi`) |
| `lamp_hz` | `30` | Matrix lamp brightness updates per second while a fade runs (`subtype: matrix`) |
| `default_quick_debounce_open` / `_close` | `2` (ms) | For switches with `debounce: quick` |
| `default_normal_debounce_open` / `_close` | `4` (ms) | For switches with `debounce: normal` or `auto` |
| `will_mute_unconfigured_switches` | `false` | Ignore switches that aren't in your config |
| `is_debugging` | `false` | Log every serial message (or `fast.net: debug` in [logging](../running/logging.md)'s `components:`) |

### `rgb:`

| Setting | Default | Notes |
|---|---|---|
| `port` | `auto` | |
| `baud` | `921600` | |
| `led_hz` | `30` | LED updates per second. FAST's maximum is 30. |
| `will_ignore_reboot` | `true` | If the RGB processor reboots, log it and carry on. With `false`, the machine stops. |
| `is_debugging` | `false` | Log every RGB port message (or `fast.rgb: debug` in logging's `components:`) |

These MPF `fast:` sections aren't supported (yet): `exp`, `exp_int`, `aud`,
`dmd`, `seg`, `emu`. vukery stops with an error if your config has one.

## Port auto-detection

With `port: auto`, vukery finds the ports itself:

1. It looks for USB serial devices with FAST's vendor and product IDs. A
   Nano is one FTDI chip that shows up as **four** serial ports.
2. It sends `ID:` to each one. The ports that answer `NET` and `RGB` are
   used. The other two never answer.

If nothing answers, vukery stops with an error saying which ports it
couldn't find. Check that the controller is connected and powered, or set
`port:` to the device directly.

## Switch and coil numbers

Numbers name the board and the position on it, as in MPF:

```yaml
switches:
  s_trough1:
    number: pf3208-2     # board pf3208, switch 2
coils:
  c_trough_eject:
    number: pf3208-4     # board pf3208, driver 4
```

On a Nano, a hardware rule (like a slingshot) needs the switch and the coil
on the same I/O board, unless the switch is one of the first 8 switches. vukery
stops with an error if a rule breaks this.

### Retro numbers, matrix lamps and GI

On a Retro controller (`controller: sys11`), switches,
coils, matrix lamps and GI strings use System 11 numbers (`s11`, `DIP3`,
`c20`, `flrm`, `l12`, `G01`) instead of `io_loop` board names, and lights can
use `subtype: matrix` and `subtype: gi`. The tables, `L1:` / `GI:` commands and
the System 11 A/C relay overlay are on the [System 11 page](system11.md).

## Firmware

vukery checks the firmware when it connects and refuses to start if a board
is older than this:

| Board | Minimum firmware |
|---|---|
| Nano (NET) | 01.05 |
| Nano I/O boards | 01.05 |
| RGB | 00.87 |
| Retro (NET, and its built-in `FP-RETRO-I/O` board) | 02.06 (NET firmware, as MPF's Retro communicator) |

## Safety

- **The watchdog** turns every coil off if vukery stops talking to the
  board. When vukery stops normally, it tells the board to expire the
  watchdog right away.
- **If the Nano reboots** while running, vukery stops the machine.
- **No rules left over:** at startup vukery reads every driver's setup from
  the board and resets any that doesn't match the config, as MPF does. A
  flipper or pop bumper rule left from an earlier run, or from an old config
  that no longer has that coil, is turned off before the game starts.
- **If a board sends something vukery can't handle at startup** (such as old
  firmware, or I/O boards that don't match the config), startup fails with
  that error and the serial ports are closed.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

- The `fast:` section and the switch and coil numbers work on Nano and Neuron,
  and Retro numbers on `sys11`.
- FAST Retro controllers, matrix lamps (`subtype: matrix`) and GI (`subtype: gi`)
  are supported (see [System 11](system11.md)). The Neuron's EXP boards and FAST
  audio, DMD and segment displays aren't supported.
- Config errors are reported as vukery errors with the setting's name,
  instead of Python `AssertionError`s.

## Running it

```console
VUK_ENV=production vuk us   # or, to run it from boot: vuk up
```

vukery opens the serial ports with pyserial, on Linux and macOS. On Linux,
the user running the game needs to be in the `dialout` group
(`sudo usermod -aG dialout $USER`, then log in again). `VUK_LOG=debug` shows
the ports found, the firmware and each I/O board as it registers.
