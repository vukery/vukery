# Flippers and autofire coils

!!! note "What works"
    Single- and dual-wound flippers, with or without an EOS switch, as MPF's,
    and autofire coils (slingshots, pop bumpers). Specced against MPF's
    flipper tests and FAST's commands, and played on
    [COMBAT](https://github.com/deathsave/combat)'s FAST Nano. Flipping from code (`sw_flip_events`), power settings and
    ball search come later.

Flippers use MPF's `flippers:` section. The controller drives them itself,
through hardware rules, the moment the button goes active: vukery only switches
the rules on (at `ball_started`) and off (at `ball_will_end` and
`service_mode_entered`), MPF's defaults.

```yaml
flippers:
  left_flipper:
    main_coil: c_flipper_main_1      # the power winding
    hold_coil: c_flipper_hold_1      # the hold winding: dual-wound
    activation_switch: s_flipper_1   # the cabinet button
    eos_switch: s_flipper_1_eos      # end of stroke
    will_use_eos: true
```

## What each kind does

| Flipper | Main coil | Hold coil |
|---|---|---|
| single-wound | pulses, then holds, until it's let go | |
| dual-wound | pulses until it's let go | pulses, then holds, until it's let go |
| dual-wound, `will_use_eos` | pulses until it's let go or EOS goes active | pulses, then holds, until it's let go |
| single-wound, `will_use_eos` | pulses, then holds; EOS going active cuts it to hold | |

Each coil fires with its own settings from `coils:` (`default_pulse_ms`,
`default_hold_power`), within its [limits](coils.md#limits-are-enforced). A
hold coil must be allowed to stay on: give it `default_hold_power`,
`max_hold_power` or `can_enable: true`, or vukery stops with an error.

## Settings

| Setting | Default | |
|---|---|---|
| `main_coil` | (required) | |
| `hold_coil` | none | a dual-wound flipper's hold winding |
| `activation_switch` | (required) | the button |
| `eos_switch` | none | the end-of-stroke switch |
| `will_use_eos` | `false` | cut the main coil (or drop a single-wound coil to hold) when EOS goes active |
| `will_repulse_on_eos_open` | `false` | pulse again if EOS opens while the button is held (the ball knocked it down) |
| `eos_active_ms_before_repulse` | `500` | |
| `enable_events` | `ball_started` | |
| `disable_events` | `ball_will_end, service_mode_entered` | |
| `label` | the name | |

`main_coil_overwrite`, `hold_coil_overwrite`, `power_setting_name`,
`sw_flip_events`, `sw_release_events` and the ball search settings aren't
supported yet; vukery says so if a config has them.

## Autofire coils

Slingshots and pop bumpers (MPF's `autofire_coils:`): the switch fires the
coil, as a hardware rule, so the board fires it at once.

```yaml
autofire_coils:
  left_sling:
    coil: c_left_sling
    switch: s_left_sling
```

| Setting | Default | |
|---|---|---|
| `coil` | (required) | fired with its `default_pulse_ms` |
| `switch` | (required) | |
| `is_switch_reversed` | `false` | fire when the switch opens instead |
| `enable_events` | `ball_started` | |
| `disable_events` | `ball_will_end, service_mode_entered` | |
| `ball_search_order` | `100` | its turn in [ball search](ball-search.md); `0` leaves it out |

A hit on its switch within 200ms of a ball search pulse is the pulse, not
the ball, so it doesn't count as playfield activity. Pop bumper sounds need
nothing extra: a sound never waits behind itself ([Sound](../media/sound.md)).

## In the log

Each flipper logs, at debug under `devices.flipper.<name>`, when it goes on
and off, each press of its button (whether its rule was on, and how soon after
the last press it came), and how long it was held. On CobraPin and legacy OPP
boards, each press also says what the board was last told to do with it. See
[when a flip goes missing](../hardware/cobrapin.md#when-a-flip-goes-missing).

To look at a game where a flipper misbehaved, play it, then run
[`vuk over --logs`](../tools/over.md) on your computer: it pulls the
machine's log for that game (with these lines) and replays the game next to
it.

## In `vuk me`

The dashboard shows which coils the rules are driving: while the button is
held, the hold coil, and the main coil until EOS goes active. On the simulated
platforms nothing moves the EOS switch by itself; press it to see the cut.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

The section, settings and rules are MPF's, so an MPF machine's `flippers:`
carries over. On FAST hardware the rules are FAST's driver modes 18 (pulse
and hold), 75 (pulse, cut by EOS) and 20 (pulse and hold, EOS drops to hold),
sent with MPF's own FAST code. [CobraPin](../hardware/cobrapin.md#coils-and-rules)
boards run every rule except the EOS ones.
