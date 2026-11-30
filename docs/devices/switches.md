# Switches

!!! note "0.0.x"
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
| `events_when_activated`, `events_when_deactivated` | none | more events to post when it closes or opens |
| `platform_settings` | none | FAST only: `debounce_open` and `debounce_close`, in ms, for this switch |

## The events a switch posts

When a switch changes, in this order (MPF's):

1. `<switch>_active` or `<switch>_inactive`;
2. for each tag, `sw_<tag>` (on closing only) and `sw_<tag>_active` or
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
| `no_audit`, `no_audit_free` | the [auditor](../machine/settings-and-audits.md#the-auditor) leaves it out (always, or on free play) |

Ball devices have tags of their own (`trough`, `home`, `drain`): see
[Ball devices](ball-devices.md).

## Switch groups

`switch_groups:` lists switches in order, so they act as one: see
[Groups, banks and ladders](../modes/groups.md).

## In specs

`game.switch("s_target")` taps a switch, and `game.switch("s_hole",
state="active")` sets one. See [Testing a game](../getting-started/testing.md).

## Coming from MPF

| MPF | vukery |
|---|---|
| `switches:` with `number`, `type`, `debounce`, `tags`, `label`, `events_when_activated`, `events_when_deactivated`, `platform_settings` | the same |
| `<switch>_active`, `sw_<tag>` events | the same |
| `self.machine.switch_controller.is_active(switch, ms=)` | `self.machine.switches.is_active(name, seconds=)` |
| switch handlers (`add_switch_handler`) | `@on.switch(...)` on a mode |
