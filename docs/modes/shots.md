# Shots

A shot is lit by a rule, then hit while it's lit: a jackpot on a ramp, a hurry-up at a hole, a
lit target. Declared on its mode, as a [bank](groups.md) is, with its event scored:

```python
from vukery import Mode, Score, Shot
from vukery.shows import flash


class Hurry(Mode):
    start_on = "ball_started"
    scoring = {"jackpot_hit": Score(50_000)}

    jackpot = Shot("s_ramp", lit_on="lanes_complete", lasts=20, show=flash("l_jackpot"))
```

- **Lit:** one of `lit_on`'s events, or `self.jackpot.light()`: `<name>_lit`. Its `show` plays
  while it's lit.
- **Hit:** one of `hit_by`, switches or events, while it's lit: `<name>_hit`, and it goes out.
  With `will_block`, nothing else scores that switch: not its own mode's scoring, nor a
  lower-priority mode's. Unlit, the switch scores as it always does.
- **Missed:** it was lit for `lasts` seconds (`None`, the default: until it's hit), or one of
  `unlit_on`'s events came first: `<name>_missed`.
- **Each player's own,** with `is_persistent=True`: lit or not is kept in the player variable
  `<name>_lit`, ball to ball. Otherwise it goes out with the ball.

The name is the attribute's, or `name=`.

## From code

| | |
|---|---|
| `is_lit` | lit, to hit |
| `light()` | light it, for its time from now, if it can be: whether it's lit |
| `unlight()` | put it out, as a hit or a miss does, without either's event |
| `can_light()` | whether `light()` would: it's enabled (and there's a player, if it's persistent) |
| `disable()` | put it out, and keep it out until `enable()` |
| `enable()` | it can be lit again |
| `is_enabled` | not disabled |

## A shot of your own

What a shot does as it's lit, hit or missed is a subclass's to change: `lit(shot)`, `hit(shot)`
and `missed(shot)` post its events by default. [Skill shots](skill-shots.md) and
[extra balls](extra-balls.md) are shots: a skill shot is lit by the ball's launch, and an extra
ball's hit is an extra ball.

```python
class Jackpot(Shot):
    def hit(self, shot):
        super().hit(shot)                       # jackpot_hit, scored by the mode
        shot.mode.post("jackpot_callout")
```

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery | Why |
|---|---|---|
| `shots:` with a `switch:`, scored by `<shot>_hit` | `@on.switch` and `scoring`, with no shot | a switch that's always worth the same is already a rule |
| a shot whose profile has a lit and an unlit state | a `Shot` | lit, then hit, is what most profiles say |
| a profile's `show` for each state | `show`, played while it's lit | the unlit state is the mode's own lights |
| `advance_events`, `reset_events` | `lit_on`, `unlit_on`, or `light()` and `unlight()` | named for what they do to it |
| a profile with more states | a [state machine's recipe](groups.md#state-machines), or a `Ladder` on one light | |
| `persist_enable` | `is_persistent` | |
| `shot_groups:` | a [`Bank`](groups.md#banks) | |
