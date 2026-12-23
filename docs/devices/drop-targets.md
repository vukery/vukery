# Drop targets

!!! note "0.2.x"
    MPF's `drop_targets:` and `drop_target_banks:` devices work: down and
    up from the switch, reset and knockdown coils, keep up, ignoring the
    switches while a coil fires, reset and knockdown retries, reset on
    complete, self-dropping targets, and ball search. They're specced with MPF's drop target scenarios.
    `reset_coil_max_wait_ms` and `knockdown_coil_max_wait_ms` (MPF's coil
    queueing) aren't supported yet. Banks are machine-wide (see
    [Coming from MPF](#coming-from-mpf)).

A **drop target** is a target that stays down once it's hit, until a coil
raises it. Its switch is active while it's down. A **bank** groups targets
and knows when they're all down. A bank usually has one reset coil that
raises every target at once:

```yaml
drop_targets:
  dt_left:
    switch: s_dt_left
  dt_center:
    switch: s_dt_center
  dt_right:
    switch: s_dt_right

drop_target_banks:
  dt_bank:
    drop_targets: dt_left, dt_center, dt_right
    reset_coil: c_dt_bank_reset
    reset_events:
      drop_target_bank_dt_bank_down: 1s   # a second after the last one drops
      ball_starting: 0
```

Score them in a mode, like any other switch or event:

```python
class Base(Mode):
    scoring = {
        "drop_target_dt_left_down": 500,      # each target as it drops
        "drop_target_dt_center_down": 500,
        "drop_target_dt_right_down": 500,
        "drop_target_bank_dt_bank_down": 25_000,  # all three
    }
```

From code:

```python
self.machine.drop_targets["dt_right"].knockdown()
self.machine.drop_target_banks["dt_bank"].reset()
self.machine.drop_target_banks["dt_bank"].down     # how many are down
```

## Self-dropping targets

A target with a `knockdown_coil` drops when the game says: memory targets
that come back for each player, a single target that blocks a hole in one
mode and not another, or one that rests down and comes up for a mode
(Grand Prix's Pure Evil). Its events say when it comes up and when it goes
down. One that rests down isn't raised as each ball starts:

```yaml
drop_targets:
  disqualifier:
    switch: s_disqualifier
    reset_coil: c_disqualifier_up
    knockdown_coil: c_disqualifier_down
    reset_events: pure_evil_enters                    # instead of each ball's start
    knockdown_events: pure_evil_exits, ball_will_end
    ignore_switch_ms: 1000                            # read the switch a second after a pulse
    max_reset_attempts: 3                             # a coil that didn't work fires again
    max_knockdown_attempts: 3
```

A mode reads where it is from the target, not the switch: while a coil's
pulse settles, the switch can bounce, and the target ignores it.

```python
class PureEvil(Mode):
    @on.event("drop_target_disqualifier_up")
    def target_up(self):
        self.stop(after=LASTS)

    @on.switch("s_disqualifier")
    def target_hit(self):
        if self.machine.drop_targets["disqualifier"].is_complete:
            return BLOCK                   # still down, as far as it's read: a bounce
        self.post("pure_evil_exits")
        return None
```

## How it works

- **Down and up** come from the switch. Each change counts as playfield
  activity for [ball search](ball-search.md), so don't also tag the switch
  `playfield_active`. vukery refuses that.
- **Resetting** a target pulses its `reset_coil` if it's down. Resetting a
  bank pulses each coil once: the bank's `reset_coil` and `reset_coils`,
  and the reset coils of its targets that are down. A bank whose targets
  are all up does nothing.
- **Ignoring the switches:** while a coil fires, a target bounces. So each
  time a coil fires, the switch is ignored for `ignore_switch_ms`, and then
  read again. A change inside that window posts nothing. With
  `max_reset_attempts`, a target or bank still down after that is reset
  again, up to that many times.
- **Knocking down** pulses a target's `knockdown_coil` if it's up. With
  `max_knockdown_attempts` (vukery's), a target still up once the switch is read
  again is knocked down again, up to that many times. A target that won't move,
  either way, is logged as an error once the tries are over: someone needs to
  look at it.
- **Keeping it up:** `enable_keep_up_events` holds the reset coil on, so
  the target can't drop, until `disable_keep_up_events`. The coil needs
  `can_enable` and hold power ([Coils](coils.md)).
- **Reset on complete:** a bank with `reset_on_complete` resets itself that
  long after its last target drops.
- **Ball search:** a target with coils takes part. In phase 1 it fires the
  coil that leaves it as it is: reset if it's up, knockdown if it's down.
  In phases 2 and 3 it fires both, 100 ms apart. A bank with its own reset
  coils resets whatever is down. `ball_search_order: 0` leaves a target or
  bank out.
- **At power on** vukery posts MPF's `machine_reset_phase_3`, so targets
  and banks reset with their default `reset_events`, as they do at each
  ball's start.

## Settings

A drop target (`drop_targets:`):

| Setting | Default | |
|---|---|---|
| `switch` | (required) | active while it's down |
| `reset_coil` | | raises it |
| `knockdown_coil` | | drops it |
| `reset_events` | `ball_starting, machine_reset_phase_3` | |
| `knockdown_events` | | |
| `enable_keep_up_events` | | |
| `disable_keep_up_events` | | |
| `ignore_switch_ms` | `500` | |
| `max_reset_attempts` | | |
| `max_knockdown_attempts` | | vukery's: tries a knockdown again, as `max_reset_attempts` does a reset |
| `ball_search_order` | `100` | `0`: left out |
| `playfield` | `playfield` | |

A bank (`drop_target_banks:`):

| Setting | Default | |
|---|---|---|
| `drop_targets` | (required) | |
| `reset_coil`, `reset_coils` | | each fires once |
| `reset_events` | `ball_starting, machine_reset_phase_3` | |
| `reset_on_complete` | | a time |
| `ignore_switch_ms` | `500` | |
| `max_reset_attempts` | | |
| `ball_search_order` | `100` | its own coils only |
| `playfield` | `playfield` | |

Every event setting takes delays (`event: 1s`). Every setting, with a
comment, is in the [configuration reference](../machine/config-reference.md).

## Events

MPF's:
- `drop_target_<name>_down` and `drop_target_<name>_up` (`device`);
- `drop_target_bank_<name>_down`, `drop_target_bank_<name>_up` and
  `drop_target_bank_<name>_mixed` (`prev_value`, and `down`: how many are
  down).

Each is posted once per change. While a bank's reset is settling, its
events wait until the switches are read again.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

The names, settings and events are MPF's, and `max_knockdown_attempts` is
vukery's own. MPF also lets a mode's config hold a bank. In vukery the bank is in the machine config, and the mode
scores its events, or calls `reset()` from code.
