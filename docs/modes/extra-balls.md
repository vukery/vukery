# Extra balls

An extra ball is lit by a rule, collected at a shot, and had so many times a game. Declared on its
mode:

```python
from vukery import ExtraBall, Mode
from vukery.shows import flash


class Lanes(Mode):
    start_on = "ball_started"

    extra_ball = ExtraBall("s_scoop", lit_on="lanes_complete", show=flash("l_extra_ball"))
```

- **Lit:** one of `lit_on`'s events, or `self.extra_ball.light()`. It stays lit for that player,
  ball to ball, until it's collected, and its `show` plays while it is.
- **Collected:** one of `hit_by`'s switches or events, or `self.extra_ball.collect()`,
  while it's lit. The player has an extra ball, and it goes out.
- **Awarded** outright: `self.extra_ball.award()`, lit or not (a special, a mystery prize).
- **So many a game:** `max_per_game`, 1 by default (0: any number). Once the player has had
  them, it doesn't light again, and `award()` gives nothing.

Each player has their own, in the player variables `<name>_lit` and `<name>_awarded` (the name
is the attribute's, or `name=`). The game plays the extra ball when the ball ends, and
`player.extra_balls` counts the ones still to come.

An extra ball is a [shot](shots.md), kept for the player, whose hit is an extra ball: it takes a
shot's options, and `enable()` and `disable()`.

## From code

| | |
|---|---|
| `is_lit` | lit, for the player up |
| `awarded` | how many the player's had this game |
| `can_award()` | whether the player can have another |
| `light()` | light it, if they can: whether it's lit |
| `unlight()` | put it out |
| `collect()` | the lit one: whether there was one |
| `award()` | one, lit or not: whether they got it |

## Events

MPF's: `extra_ball_<name>_lit`, `extra_ball_<name>_awarded` and `extra_ball_awarded`, and
`extra_ball_<name>_award_disabled` and `extra_ball_award_disabled` for one the player couldn't have.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery | Why |
|---|---|---|
| `extra_balls:` on a mode | `ExtraBall(...)` on its class | declared where its rule is, as a bank or a skill shot |
| `award_events` | `hit_by`, which needs it lit; `award()` for one that doesn't | most extra balls are lit first, then collected at a shot |
| lit only through `extra_ball_groups:` (`lit_memory`) | lit on the extra ball itself, kept for the player | lighting one is the rule a game writes most |
| `extra_ball_<name>_num_awarded` | `<name>_awarded` | the place is already in the name |
| `extra_ball_groups:` (`max_per_ball`, `max_lit`) | not yet | |
