# Multiballs

!!! note "0.1.x"
    MPF's `multiballs:` device: ball counts (total or add), balls from ball
    locks first, shoot again with hurry-up and grace period, and the end.
    Specced with MPF's multiball scenarios. Add-a-ball, the restart grace
    period, `replace_balls_in_play` and `source_playfield` aren't supported
    yet.

A multiball puts more balls in play.

## On a mode

Most belong to a mode, so declare it there:

```python
from vukery import Mode, Multiball


class Grooveline(Mode):
    start_on = "grooveline_lit"
    stop_on = "multiball_grooveline_ended"

    multiball = Multiball(balls=2, shoot_again=10)
```

It starts as the mode does, and stops giving balls back as it stops; `does_start_with_mode=False` leaves
that to the mode. It's named after the mode (give a second one a `name=`),
and it's the device itself: `self.multiball.stop()`.
Times are in seconds.

## In the config

[COMBAT](https://github.com/deathsave/combat)'s starts when its multiball
mode does:

```yaml
multiballs:
  multi_bombs:
    ball_count: 2
    shoot_again: 0              # no shoot again in COMBAT
    start_events: mode_multiball_started
```

From code:

```python
self.machine.multiballs["multi_bombs"].start()
```

## How it works

- **Starting**, while it's enabled: up to `ball_count` balls in all
  (`ball_count_type: total`, the default), or `ball_count` more (`add`).
  They come from its `ball_locks` devices first, then from the trough. If the
  trough doesn't have enough, [ball holds](ball-holds.md) let go of theirs, so
  a multiball never waits for a ball the machine doesn't have.
- **Shoot again:** for `shoot_again` (10s by default; `0`: not at all), a
  ball that drains is given back, with `hurry_up_time` and `grace_period`
  as a [ball save](ball-saves.md)'s. `stop_events` end it early.
- **The end:** after shoot again, each drain is a ball lost, and the
  multiball ends when one ball is left, or with the player's ball, however
  that ended.
- **On and off:** enabled on `ball_started` and disabled on
  `ball_will_end`, unless `enable_events` and `disable_events` say
  otherwise.

## Settings

| Setting | Default | |
|---|---|---|
| `ball_count` | (required) | at least 2 for `total`, 1 for `add` |
| `ball_count_type` | `total` | `total` or `add` |
| `ball_locks` | | ball devices to take balls from first |
| `shoot_again` | `10s` | |
| `hurry_up_time` | `0` | before shoot again ends |
| `grace_period` | `0` | after it ends |
| `start_events` | | |
| `stop_events` | | end shoot again now |
| `enable_events` | `ball_started` | |
| `disable_events` | `ball_will_end` | |
| `reset_events` | `machine_reset_phase_3, ball_starting` | |

## Events

MPF's: `multiball_<name>_started` (`balls`), `_shoot_again` (`balls`),
`_hurry_up`, `_grace_period`, `_shoot_again_ended`, `_ball_lost`, `_ended`,
and `ball_save_<name>_timer_start`.

## Coming from MPF

As with [ball holds](ball-holds.md#coming-from-mpf), vukery's config is the
machine's: name the mode's events where MPF relied on the mode running.
