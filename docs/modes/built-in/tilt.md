# Tilt

!!! note "What works"
    Built: warnings, tilt, slam tilt, settling, the look. As MPF's `tilt`
    mode, and specced with MPF's tilt scenarios.

An optional [built-in mode](../index.md#built-in-modes). List it in `modes:`;
it runs all the time, even between games, so a slam tilt is always caught.

```yaml
modes:
  - tilt

switches:
  s_plumb_bob:
    number: 12
    tags: tilt_warning       # the plumb bob: warnings
  s_slam:
    number: 13
    tags: slam_tilt          # the slam switch on the coin door
```

**Warnings.** Each time the plumb bob's switch goes active, the player gets a warning, and
`tilt_warning_<n>` is posted (`tilt_warning_1`, `tilt_warning_2`…). One nudge can swing the bob
several times, so it counts once within `multiple_hit_window`. Warnings go
back to zero at the end of each ball.

**Tilt.** The warning that reaches `warnings_to_tilt`, or a switch tagged
`tilt`, tilts the ball: `tilt` is posted, the ball ends at once, its modes
stop (no more scoring), and the flippers and slingshots go dead. The next
ball waits until every ball in play has drained and the bob has been still
for `settle_time`, then `tilt_clear` is posted. An extra ball is still
played.

**Slam tilt.** A switch tagged `slam_tilt` tilts too, posts `slam_tilt`, and
the game ends after that ball: no extra balls. Between games, it only posts
the event.

## Its settings

```python
# modes/tilt/mode.py
from vukery.modes import Moment, Tilt
from vukery.shows import sound

from .scenes import danger, danger_danger, tilted


class GrandPrixTilt(Tilt):
    settle_time = 5
    multiple_hit_window = 0.5
    look = Tilt.Look(
        warnings=(
            Moment(danger, 0.75, show=sound("tilt1")),
            Moment(danger_danger, 1.5, show=sound("tilt2")),
        ),
        tilt=Moment(tilted, show=sound("tilt3")),
    )
```

| Setting | Default | MPF |
|---|---|---|
| `warnings_to_tilt` | `3`: the default of the operator setting of the same name | `warnings_to_tilt` |
| `multiple_hit_window` | `0.3` (seconds) | `multiple_hit_window` |
| `settle_time` | `5` (seconds) | `settle_time` |
| `reset_warnings_events` | `("ball_will_end",)` | `reset_warnings_events` |
| `warning_switch_tag`, `switch_tag`, `slam_switch_tag` | `tilt_warning`, `tilt`, `slam_tilt` | `tilt_warning_switch_tag`, `tilt_switch_tag`, `slam_tilt_switch_tag` |
| `warnings_player_var` | `tilt_warnings` | `tilt_warnings_player_var` |

**An operator setting:** the mode adds `warnings_to_tilt` (1 to 5) to the
[settings](../../running/settings-and-audits.md), so an operator changes it
in [maintenance](maintenance.md#adjustments). The class's `warnings_to_tilt`
is its default.
| `look` | vukery's screens | `slide_player`, `sound_player` |

**The look** is a `Moment` for each warning in turn (the last one repeats)
and one for the tilt: a scene, how many seconds it stays (MPF's `expire`;
none: until the tilt clears), and a [show](../../media/shows.md): a sound
(`sound("tilt1")`), the backbox tilt light blinking, or both in one. For anything
else at those moments, override [its steps](#its-steps) (`warning()`, `tilt()`),
calling `super()`.

## Events

| Event | |
|---|---|
| `tilt_warning` | `warnings`, `warnings_remaining` |
| `tilt_warning_<n>` | the warning's number: `tilt_warning_1`, `tilt_warning_2`… |
| `tilt` | the ball is tilted (`game.is_tilted` is true until it clears) |
| `slam_tilt` | (`game.is_slam_tilted` is true) |
| `tilt_clear` | the balls are in and the bob has settled |

## Its steps

Override any of these in the mode's subclass (see [changing a built-in mode](index.md#changing-one)). A step keeps the events it runs on; call `super()` to keep what it does.

| Step | When |
|---|---|
| `bob()` | the tilt bob hit: a warning, unless one came just now |
| `warning()` | a warning for the player: the one that reaches `warnings_to_tilt` tilts |
| `tilt()` | the ball tilted: it ends |
| `slam_tilt()` | the slam tilt switch: the game is over |
| `reset_warnings()` | the player's warnings back to 0 |
| `clear()` | the balls are in and the bob is still: the tilt is over |
| `show(moment)` / `hide()` | a warning's or the tilt's look, and taking it away |

| Decision | Returns |
|---|---|
| `warnings()` | how many warnings tilt |
| `is_playing()` | whether a warning counts now |

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../../getting-started/coming-from-mpf.md).

The `tilt:` settings become class attributes on a subclass, with MPF's names
and seconds instead of `500ms`. The `tilt_warning_1`, `tilt_warning_2` and
`tilt` slides become the `look`; `show_player` and `sound_player` entries on
the tilt events can go in the look (sounds) or a mode of your own.
