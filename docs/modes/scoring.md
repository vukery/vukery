# Scoring and blocking

A mode scores with its `scoring` table, a class attribute, as MPF's
`variable_player:` does. Modes run highest [priority](index.md#priority)
first, so a higher mode can block what lower ones score, and score adjusters
(a multiplier, say) change every score.

## Scoring

A `scoring` table lists what a mode scores. It's the Python equivalent of
MPF's `variable_player`:

```python
from vukery import Award, Mode, Score


class Base(Mode):
    scoring = {
        "s_target": 1000,                                    # a switch: points when it's hit
        "sw_pops": 100,                                      # a switch tag (any switch tagged pops)
        "playfield_switches": 10,                            # a switch group: each of its switches
        "ramp_made": 2500,                                   # any event
        "s_spinner": lambda mode: 10 * mode.player.lanes,    # computed when it's hit
        "s_hole": Score(5000, will_block=True),                   # blocks lower modes (see below)
        "s_lane": Award(lanes=1),                            # another player variable
        "s_bumper": (Score(1000, will_block=True), Award(mb_score=1000)),   # several at once
    }
```

- **Keys** are switch names (scoring when the switch goes active), switch
  tag events (`sw_<tag>`), [switch groups](../devices/switches.md#switch-groups) or any event
  name. vukery warns if a key looks like a switch (`s_…`) but isn't one.
- **A switch group** scores each of its switches, except one with its own entry in the table,
  by its name or one of its tags (`sw_<tag>`): that entry is what it scores, and what a higher
  mode's entry for it blocks. An entry of `0` leaves a switch out. The source an
  [adjuster](#score-adjusters) sees is the switch's name, not the group's.
- **Values:**
  - a number of points;
  - a function that gets the mode and returns points;
  - `Score(points, block=…)`;
  - `Award(variable=amount, …, block=…)`;
  - a tuple of them, to change several variables (MPF's `variable_player`
    with several under one event).
- **Only while the mode runs:** the table is active from the time the mode
  starts until it starts stopping.
- **One entry per key, per mode.** For more on the same switch, add a
  handler (see [Reacting to things](index.md#reacting-to-things)).
- **To score from code,** call `self.score(points)`. It goes through the
  same adjusters.

**Reusing a table:** a subclass can build on its parent's.

```python
class HardBase(Base):
    scoring = Base.scoring | {"s_target": 2500}
```

## Blocking

There are two ways a mode can change what lower-priority modes do.

### `Score(..., will_block=True)`: replace their points for one switch

A higher-priority mode's value replaces a lower one's, instead of adding to
it. This is MPF's `|block`.

```python
class Base(Mode):            # priority 100
    scoring = {"s_target": 1000, "s_left_sling": 10}

class Frenzy(Mode):          # priority 200
    scoring = {
        "s_target": Score(5000, will_block=True),  # 5000, not 6000
        "s_left_sling": 100,                  # no block: 100 + 10 = 110
    }
```

- **It only blocks scoring** of that variable. The lower mode's other
  handlers for the same switch, such as a sound or a light, still run. In
  `examples/basic`, Base keeps counting targets with an ordinary handler
  while Frenzy blocks its points.
- **Blocking is per variable.** Blocking `score` doesn't block an
  `Award(lanes=1)` on the same switch.
- **Equal priorities aren't blocked,** as in MPF.

**Only when a condition holds:**

```python
scoring = {
    "s_hole": Score(5000, will_block=lambda mode: mode.player.hole_lit),
}
```

### `return BLOCK`: stop everything below

A handler that returns `BLOCK` stops every lower-priority mode's handlers
for that switch or event, scoring and everything else:

```python
from vukery import BLOCK

@on.switch("s_hole")
def captured(self):
    self.start_hole_award()
    return BLOCK
```

## Score adjusters

A mode can change **every** score while it runs by overriding
`adjust_score`. Points pass through every running mode's adjuster, highest
priority first, then get rounded to a whole number.

```python
class Multiplier(Mode):      # playfield X, written once instead of on every scoring line
    def adjust_score(self, points, source):
        return points * self.player.multiplier

class RedLine(Mode):         # at the red line, only the target still scores
    def adjust_score(self, points, source):
        return points if source == "s_target" else 0
```

- `source` is the switch or event that scored (from a scoring table), or
  whatever was passed to `self.score(points, source)`.
- `Award` variables don't go through adjusters; only the score does.
- **Each adjuster gets the one before's result,** so two modes that double the score make it
  four times. Multipliers meant to add up (2x and 3x making 5x) are one adjuster that adds the
  players' multipliers and multiplies once.

**Block or adjust?** Use `will_block` when one switch is worth something different
while a mode runs. Use `adjust_score` when a rule changes all scoring
(multipliers, "nothing scores at the red line").

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `variable_player: s_target_active: score: 1000` | `scoring = {"s_target": 1000}` |
| `score: 5000\|block` | `Score(5000, will_block=True)` |
| `variable_player: s_lane_active: lanes: 1` | `Award(lanes=1)` |
| `score: 50 * current_player.multiplier` on every line | one `adjust_score` in a multiplier mode |
| `score: (1 - current_player.red_line) * …` | `adjust_score` returning 0 |
| conditional events (`event{condition}`) | an `if` in a handler, or a function in the scoring table |
