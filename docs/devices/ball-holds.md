# Ball holds

!!! note "What works"
    MPF's `ball_holds:` device: holding balls in ball devices, releasing
    one, all, or one if full, resetting at the ball's start and end, and
    events with delays. Specced with MPF's ball hold scenarios.
    `source_playfield` isn't supported yet.

A ball hold keeps balls that land in its [ball devices](ball-devices.md)
until it lets them go.

## On a mode

Most belong to a mode, so declare it there:

```python
from vukery import BallHold, Mode


class Locks(Mode):
    start_on = "ball_starting"

    pot_hole = BallHold("bd_pot_hole", will_start_with_mode=False)

    def light_the_lock(self):
        self.pot_hole.enable()
```

It holds balls while the mode runs, and lets them go as it stops;
`will_start_with_mode=False` leaves the holding to the mode. It's named after the mode
(give a second one a `name=`), and it's the device itself:
`self.pot_hole.release_one()`.

A saucer that keeps the ball for a moment, then kicks it out, says how long:

```python
class HoleScore(Mode):
    saucer = BallHold("bd_missile", balls=1, release_after=1)   # each, a second later
```

`release_after` is MPF's `release_one_events: ball_hold_<name>_held_ball: 1s`:
each ball held is let go that many seconds later (a mode that stops sooner lets
them all go then).

## In the config

MPF's `ball_holds:` still loads, for a game moving over a piece at a time. This
is [COMBAT](https://github.com/deathsave/combat)'s missile saucer as MPF had it:

```yaml
ball_holds:
  missile_hold:
    hold_devices: bd_missile
    balls: 1
    enable_events: ball_starting
    release_one_events:
      s_kicker_missile_active: 1s   # any event can wait first: event: delay
```

From code:

```python
hold = self.machine.ball_holds["missile_hold"]
hold.release_one()                # the last ball held
hold.release_one_if_full()        # the same, only once it's full
hold.release(2)                   # up to two
hold.release_all()
hold.reset()                      # all of them, and they don't count as drains
hold.disable()                    # hold no more (those it has stay); enable() again
hold.is_holding("bd_missile")     # a ball held in that device
hold.is_full()                    # remaining_space: how many more it can take
```

Each release returns how many balls went. A [multiball lock](multiballs.md#locks) is a
ball hold too, with all of these.

## How it works

- **Holding:** while it's enabled, a ball coming into one of its
  `hold_devices` is claimed (from the device's `ball_enter` relay), up to
  `balls` (default: the devices' capacity). The device keeps it.
- **Releasing:** `release_one_events`, `release_all_events` and
  `release_one_if_full_events` eject held balls to the playfield, the last
  held first.
- **Resetting:** on `reset_events` (by default `machine_reset_phase_3`,
  `ball_starting`, `ball_will_end`, `service_mode_entered`) it releases
  everything. Those balls don't count as drains, and the ball doesn't end
  until they've drained. The ball's modes have stopped by then, so nothing a
  ball hits on its way home starts anything.
- **On and off:** enabled on `ball_started` and disabled on
  `ball_will_end` (MPF's machine-wide defaults), unless `enable_events` and
  `disable_events` say otherwise. A disabled hold keeps what it has.

## Settings

| Setting | Default | |
|---|---|---|
| `hold_devices` | (required) | ball devices |
| `balls` | their capacity | |
| `enable_events` | `ball_started` | |
| `disable_events` | `ball_will_end` | |
| `release_one_events` | | |
| `release_all_events` | | |
| `release_one_if_full_events` | | |
| `reset_events` | `machine_reset_phase_3, ball_starting, ball_will_end, service_mode_entered` | |
| `priority` | `0` | among the handlers of the device's `ball_enter` |

## Events

MPF's: `ball_hold_<name>_held_ball` (`balls_held`, `total_balls_held`),
`ball_hold_<name>_full` (`balls`), `ball_hold_<name>_balls_released`
(`balls_released`).

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

MPF's ball holds usually live in a mode's config, and are on while their
mode runs. vukery's config is the machine's, so name the mode's events
instead: `enable_events: mode_bombs_dropped_started`,
`disable_events: mode_bombs_dropped_stopped`.
