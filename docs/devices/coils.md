# Coils

!!! note "What works"
    Coils are built and tested on the FAST Nano (pulse, enable, timed
    enable, limits). [Flippers](flippers.md) and autofire coils (slingshots,
    pop bumpers) drive them as hardware rules.

Coils use the `coils:` section, with the same settings as MPF.

```yaml
coils:
  c_trough_eject:
    number: pf3208-4
    default_pulse_ms: 23
  c_ball_lock:
    number: pf3208-6
    default_hold_power: 0.25    # may be enabled (held on) at 25% power
  c_long_pulse:
    number: io1616-6
    max_hold_power: 1.0
    platform_settings:
      pwm2_ms: 2000             # FAST: hold up to 25.5 seconds
```

## Settings

| Setting | Default | Notes |
|---|---|---|
| `number` | (required) | The board and driver, e.g. `pf3208-4` on FAST I/O boards; `c01a` / `flrm` on [FAST Retro / System 11](../hardware/system11.md) |
| `default_pulse_ms` | `10` | |
| `default_pulse_power` | `1.0` | 0.0 to 1.0 |
| `max_pulse_ms` | the platform's maximum | |
| `max_pulse_power` | `1.0` | |
| `default_hold_power` | none | Power when the coil is enabled (held on). |
| `max_hold_power` | none | |
| `can_enable` | `false` | Allow holding the coil on at full power |
| `default_timed_enable_ms` | `0` | How long a timed enable holds |
| `will_pulse_with_timed_enable` | `false` | Make every pulse a timed enable |
| `will_recycle` | none | FAST: use `platform_settings: recycle_ms` instead |
| `is_wired` | `true` | `false`: it's [not in the machine yet](switches.md#not-wired-yet) |
| `platform_settings` | | FAST: `recycle_ms`, `pwm2_ms`. [CobraPin](../hardware/cobrapin.md): `recycle_factor` |

## Starting points by use

What to start from for each kind of coil. These are the typical values in 46
public MPF machine configs on GitHub (November 2026), thanks to everyone who
shares their machines. Each machine counts once, forks and copies are
counted once, and "most machines" is the middle half of them.

| Use | `default_pulse_ms` | Most machines | Hold | Machines |
|---|---|---|---|---|
| Flipper, single-wound (one coil pulses, then holds) | `25` | 20 to 35 | `default_hold_power: 0.125` (most: 0.1 to 0.25) | 6 |
| Flipper, dual-wound: the main (power) winding | `20` | 20 to 30 | none: the hold winding holds | 14 |
| Flipper, dual-wound: the hold winding | | | `can_enable: true`, or `default_hold_power` 0.5 to 1.0 | 27 |
| Slingshot | `15` | 10 to 25 | | 26 |
| Pop bumper | `20` | 12 to 37 | | 21 |
| Trough eject | `20` | 16 to 30 | | 30 |
| Plunger or auto-launch | `20` | 18 to 38 | | 17 |
| Saucer, scoop or VUK eject | `25` | 20 to 34 | | 23 |
| Drop target bank reset | `35` | 24 to 68 | | 18 |
| Knocker | `40` | | | 5 |
| Chime or bell | `20` | | | 5 |
| Diverter | | | `default_hold_power: 0.5` (held while diverting) | 2 |

- **Treat them as a place to start, not an answer.** The right pulse depends
  on the coil, the voltage, the mech and how worn it is. Start at the low
  end, watch the shot, and raise it a few milliseconds at a time.
- **Keep hold power low.** Holding a coil at full power for long burns it.
  Single-wound flippers hold at about an eighth of full power.
- **Pop bumpers and slingshots** fire as hardware rules (`autofire_coils`),
  so the board fires them instantly; their pulse is the coil's
  `default_pulse_ms`. MPF's `timeout_watch_time`, `timeout_max_switch_hits` and
  `timeout_disable_time` (switching a bumper off while its switch is stuck) are left out: the
  error that refuses them says so, and a migration drops them.

## Softer or stronger, on the machine

A coil gets weaker with wear and heat. In the
[maintenance mode](../modes/built-in/maintenance.md#coil-strength), an operator can
change how hard each one fires, without touching the config:

| Strength | Its pulse | From 20 ms |
|---|---|---|
| SOFTEST | 70% | 14 ms |
| SOFT | 85% | 17 ms |
| NORMAL | the config's | 20 ms |
| STRONG | 115% | 23 ms |
| STRONGEST | 130% | 26 ms |

- **They follow the config's pulse,** which was tuned for this mech, rather than
  what's usual for its kind. The spread comes from the machines above: for every kind of
  coil there, 130% of the usual pulse is still within what most machines use.
- A step is a millisecond at least, so short pulses change too.
- **Changing the coil's pulse in the config clears it:** that's the new NORMAL.
- **It scales every pulse the coil gets,** a ball device's retries and a game's own
  `pulse(pulse_ms=…)` too. Hold power doesn't change.
- `max_pulse_ms` is still the limit. Set it on a coil that mustn't go higher.

## From code

```python
coil = self.machine.coils["c_kicker"]
coil.pulse()                          # its default_pulse_ms and default_pulse_power
coil.pulse(pulse_ms=30, pulse_power=0.75)
coil.enable()                         # pulse, then hold (needs hold power: below)
coil.disable()
coil.timed_enable(timed_enable_ms=500)   # pulse, hold for 500ms, then off: done on the board
```

In a mode, `self.pulse("c_knocker")` is the same as
`self.machine.coils["c_knocker"].pulse()`, and takes the same `pulse_ms` and
`pulse_power`.

Every call goes through the limits below. Game code rarely pulses a coil
itself: ball devices, flippers, autofire coils, drop targets and shows do it.

## Limits are enforced

vukery checks every pulse and enable before it reaches the hardware:

- **Power must be between 0.0 and 1.0**, and no higher than `max_pulse_power`
  (for pulses) or the coil's hold limit (for enables).
- **Pulse time must be between 0 and `max_pulse_ms`** (or the platform's
  maximum).
- **A coil can only be enabled (held on) if it has hold power:** a
  `default_hold_power`, a `max_hold_power`, or `can_enable: true`.

A request outside these limits raises a `CoilLimitError` and the coil isn't
touched.

The hold power used when you don't give one follows MPF's order:
`default_hold_power`, then `max_hold_power`, then `1.0` if `can_enable`,
otherwise none.
