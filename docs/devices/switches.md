# Switches

!!! note "What works"
    Built: MPF's `switches:` settings, NO and NC switches, FAST debounce,
    tags, the events a switch posts, and switch groups.

```yaml
switches:
  s_start:
    number: 0                     # the board and input (FAST: "io3208-0"); simulated: any unique one
    tags: start
    label: Start button           # what vuk me shows (default: the name)
  s_trough1:
    number: 1
    type: NC                      # an opto: normally closed
```

## Settings

| Setting | Default | |
|---|---|---|
| `number` | required | the hardware number. On the simulated platforms, any unique one |
| `type` | `NO` | `NO` (normally open) or `NC` (normally closed, an opto): vukery inverts an NC switch, so active always means "something's there" |
| `debounce` | `auto` | `auto`, `quick` or `normal`: FAST's debounce times (see [FAST](../hardware/fast.md)) |
| `tags` | none | what the switch is for (below) |
| `label` | the name | what [`vuk me`](../tools/dashboard.md) shows |
| `events_when_activated`, `events_when_deactivated` | none | more events to post when it goes active or inactive |
| `ignore_window_ms` | `0` | once a change posts its events, the switch's next changes post nothing for this many ms; then, if it's in the other state, that state's events. A ramp or orbit that mustn't count twice |
| `is_wired` | `true` | `false`: it's [not in the machine yet](#not-wired-yet) |
| `platform_settings` | none | FAST only: `debounce_open` and `debounce_close`, in ms, for this switch |

## Not wired yet

A switch, coil or light can be in the config before it's in the machine:

```yaml
switches:
  s_ramp_enter:
    is_wired: false        # no number yet, or a planned one
```

- **In development and in specs it's like any other:** click it in `vuk me`,
  write its rules, test them.
- **On the real machine the boards never hear of it.** The game runs: the
  switch stays open, and the coil and light do nothing. vukery logs which ones it
  left out as it starts, and [maintenance](../modes/built-in/maintenance.md) shows
  them as `NOT WIRED`.
- **A flipper or autofire coil with a part that isn't wired** is left out as a
  whole.
- **`number` can wait.** There's no need for a made-up one, which a real board
  might have.

When it's in, give it its number and take `is_wired` out.

## The events a switch posts

When a switch changes, in this order (MPF's):

1. `<switch>_active` or `<switch>_inactive`;
2. for each tag, `sw_<tag>` (on going active only) and `sw_<tag>_active` or
   `sw_<tag>_inactive`;
3. its `events_when_activated` or `events_when_deactivated`.

In a mode, `@on.switch("s_hole")` is the way to react to one (see
[Modes](../modes/index.md#reacting-to-things)), and `@on.event("sw_start")`
to a tag. `self.machine.switches.is_active("s_hole", seconds=1)` reads one
now: active, and for at least that long.

## Tags vukery reads

| Tag | What it does |
|---|---|
| `start` | the start button: starts a game, adds players, picks in menus |
| `left_flipper`, `right_flipper` | the flipper buttons: menus (high score initials, maintenance) |
| `service_enter`, `service_up`, `service_down`, `service_esc` | service buttons, for the [maintenance mode](../modes/built-in/maintenance.md) |
| `playfield_active` | a ball hit it: [ball search](ball-search.md) starts its timer over |
| `tilt_warning`, `tilt`, `slam_tilt` | the [tilt](../modes/built-in/tilt.md) mode's plumb bob, tilt and slam switches |
| `no_audit`, `no_audit_free` | the [auditor](../running/settings-and-audits.md#the-auditor) leaves it out (always, or on free play) |

Ball devices have tags of their own (`trough`, `home`, `drain`): see
[Ball devices](ball-devices.md).

## Switch groups

`switch_groups:` lists switches in order, so they act as one: see
[Groups, banks and ladders](../modes/groups.md). A group's name can be a key in a
[scoring table](../modes/scoring.md#scoring), for each of its switches.

## In specs

`game.switch("s_target")` taps a switch, and `game.switch("s_hole",
state="active")` sets one. See [Testing a game](../testing/index.md).

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `switches:` with `number`, `type`, `debounce`, `tags`, `label`, `events_when_activated`, `events_when_deactivated`, `platform_settings`, `ignore_window_ms` | the same |
| `<switch>_active`, `sw_<tag>` events | the same |
| `self.machine.switch_controller.is_active(switch, ms=)` | `self.machine.switches.is_active(name, seconds=)` |
| switch handlers (`add_switch_handler`) | `@on.switch(...)` on a mode |
