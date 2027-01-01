# Ball saves

!!! note "What works"
    MPF's `ball_saves:` device: timer, hurry-up, grace period, how many
    balls, only the last ball, eject delay, delayed ejects, early saves, and a
    time worked out from the player. Specced with MPF's ball save scenarios.
    Saving into ball locks comes later.

A ball save gives a drained ball back for a while. As in MPF, it's a device:
a game can have several, each switched on by its own events.

## On a mode

Most belong to a mode, so declare it there:

```python
from vukery import BallSave, Mode
from vukery.shows import flash


class Pit(Mode):
    start_on = "ball_starting"

    ball_save = BallSave(
        active_time=10,
        hurry_up_time=5,
        grace_period=2,
        timer_start_events="sw_playfield_active",
        show=flash("l_shoot_again"),    # plays while the clock runs
    )
```

It's on while the mode runs; `will_start_with_mode=False` leaves
that to the mode. It's named after the mode (give a second one a `name=`),
and it's the device itself: `self.ball_save.enable()`, and `disable()` to end it
early. `is_unlimited` reads whether it saves any number of balls (`balls=-1`).
Times are in seconds.

**A time from the player.** `active_time` can be a function of the mode, worked out each time
the clock starts, as a [music](../media/sound.md)'s `start_at` can:

```python
    ball_save = BallSave(active_time=lambda mode: 20 * mode.player.damage_protection)
```

**Early saves.** `early_save_events="s_left_outlane_active"` (MPF's `early_ball_save_events`)
serves the new ball as soon as the ball goes down an outlane, instead of once it drains; the
next ball to drain is the one it saved. It saves early once until that ball drains, and it
counts against `balls`.

**Waiting for a callout.** `delayed_eject_events="callout_ball_saved_done"` keeps the saved ball
in the trough until that event (the callout played with its `events_when_stopped`, say), instead
of serving it at once. If the mode stops first, the ball is served then, as MPF does;
`self.ball_save.delayed_eject()` serves it from a mode.

**Its show.** `show` plays while the save's clock runs: `flash("l_shoot_again")`, or any
[show](../media/shows.md). It plays twice as fast for the hurry-up, and stops for the grace
period. It plays a step over the mode's own lights, so a shoot again light the mode keeps on for
an extra ball comes back once the save is over:

```python
@on.event("player_extra_balls")
def extra_balls_changed(self):
    self.light("l_shoot_again", "orange" if self.player.extra_balls else None)
```

## In the config


```yaml
ball_saves:
  default:
    active_time: 10s
    hurry_up_time: 2s           # before the end: shoot again light blinks faster
    grace_period: 2s            # after the end: still saves, lights already off
    enable_events: mode_base_started
    timer_start_events: sw_playfield_active   # the clock starts once the ball's in play
    balls: 1
  pazuzu:
    active_time: 50s
    enable_events: start_pazuzu
    balls: 2
```

While it's on, a ball that drains is claimed before the game counts it, and
a new ball is served from the trough (to its `eject_targets`: the shooter
lane, say). A mode can also switch one on or off:

```python
self.machine.ball_saves["pazuzu"].enable()
```

## Settings

| Setting | Default | |
|---|---|---|
| `active_time` | `0` | seconds; `0` saves until it's disabled. MPF's `+15s` reads as 15 s |
| `hurry_up_time` | `0` | how long before the end the hurry-up starts |
| `grace_period` | `0` | how long after the end it still saves |
| `balls` | `1` | `-1`: any number |
| `is_last_ball_only` | `false` | only save the last ball in play (not during a multiball) |
| `eject_delay` | `0` | wait before serving the new ball |
| `delayed_eject_events` | none | or keep the new ball in the trough until one of these, or until the mode stops (a callout ending): not with `eject_delay` |
| `enable_events` | none | |
| `timer_start_events` | none | start the clock on these instead of when enabled (can't also be in `enable_events`) |
| `early_save_events` | none | serve the new ball on these, before the ball drains (an outlane) |
| `disable_events` | `ball_will_end, service_mode_entered` | |
| `is_auto_launch` | `true` | `false`: the new ball waits in the plunger lane for the player |

Times take `10s`, `500ms` or a number: seconds for `active_time` (as MPF's),
milliseconds for the others (as MPF's).

## Events

| Event | |
|---|---|
| `ball_save_<name>_enabled` | |
| `ball_save_<name>_timer_start` | the clock started |
| `ball_save_<name>_hurry_up` | |
| `ball_save_<name>_grace_period` | |
| `ball_save_<name>_saving_ball` | `balls`, `early_save` |
| `ball_save_<name>_disabled` | |

Its look (a shoot again light show, a "shoot again" scene, a callout) is the
game's: react to these events in a mode. A tilted ball isn't saved: the
tilt ends the ball, which disables it first.

**Will a ball that drains now come back?** `self.machine.playfield.will_ball_return()`
says, for any ball save that's on and any multiball's shoot again: a "whoosh"
instead of a "welp" for an outlane, say.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

The section, settings and events are MPF's. A ball save defined in a mode's
config in MPF goes in the machine config here; its `enable_events` (the
mode's started event, usually) still tie it to the mode, and it's disabled at
the end of each ball.
