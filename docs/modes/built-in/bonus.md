# Bonus

!!! note "What works"
    Built: entries (points, or a function of the mode, times a player
    variable), skipping, resetting, rounding, the multiplier, hurry-up, an
    end event, the look. As MPF's `bonus` mode, and specced with MPF's bonus
    scenarios.

An optional [built-in mode](index.md): the end-of-ball bonus, counted up
entry by entry. List `bonus` in `modes:`, and give it its entries in a
subclass, in `modes/bonus/mode.py`:

```python
from vukery.modes import Bonus, Entry


class FuturamaBonus(Bonus):
    entries = (
        Entry("bonus_ramps", 1000, player_variable="ramps", label="RAMPS", will_reset=True),
        Entry("bonus_caps", lambda mode: mode.player.slurm_caps_total * 25, label="SLURM CAPS"),
        Entry("bonus_lit", 5000, label="ALL LIT"),     # no player variable: counted once
    )
```

As each ball ends (it holds `ball_ending` until it's done), once the ball's
modes have stopped, unless the ball was tilted:

1. `bonus_start`;
2. each entry, `display_seconds` apart: its score times its player variable,
   posting its event with `score`, `bonus_score` (the running total) and
   `hits`. An entry worth 0 is skipped (`is_skipped_if_zero=True`), and so is a
   negative one with `is_skipped_if_negative=True`. `will_reset=True` sets the player
   variable back to 0;
3. with a `bonus_multiplier` player variable other than 1: `bonus_subtotal`,
   then `bonus_multiplier` (`multiplier`);
4. `bonus_total`: the total goes straight to the player's score (no scoring
   rules or adjusters, as in MPF), and `bonus_multiplier` goes back to 1
   unless `will_keep_multiplier`.

After a tilt, there's no bonus, but entries with `will_reset=True` are still
reset.

## Its settings

| Setting | Default | |
|---|---|---|
| `entries` | (required) | `Entry(event, score, player_variable=None, label="", will_reset=False, is_skipped_if_zero=True, is_skipped_if_negative=False)` |
| `display_seconds` | `2.0` | between steps |
| `is_skipped_if_zero` | `False` | no bonus at all when every entry is worth nothing |
| `hurry_up_event` | `"flipper_cancel"` | speeds the rest up… (posted by both flippers pressed together, during a game) |
| `hurry_up_seconds` | `0.5` | …to this |
| `end_event` | `None` | wait for this event to end, instead of `display_seconds` after the total |
| `will_keep_multiplier` | `False` | or a function of the mode |
| `rounding_value` | `None` | round each entry to a multiple of this… |
| `rounding_direction` | `"up"` | …`up` or `down` |
| `look` | `Bonus.Look(scene=bonus, music=None)` | |

**Scenes** read `{bonus.label}`, `{bonus.score}`, `{bonus.hits}` and
`{bonus.total}`. vukery's scene shows "BONUS", the label and the score.

## Its steps

Override any of these in the mode's subclass (see [changing a built-in mode](index.md#changing-one)). A step keeps the events it runs on; call `super()` to keep what it does.

| Step | When |
|---|---|
| `begin()` | the bonus begins: not tilted, and something's earned. Posts `bonus_start`, shows the look |
| `count(entry, score, hits)` | each entry counted out: adds it, posts its event, publishes it, resets its player variable |
| `subtotal()` | the entries are counted, with a multiplier other than 1 |
| `multiply()` | after the subtotal |
| `total()` | the total goes to the score |
| `finish()` | the multiplier goes back to 1, and the ball goes on to end |
| `hurry_up()` | the flippers (`hurry_up_event`): the rest goes by faster |

| Decision | Returns |
|---|---|
| `worth(entry)` | what an entry pays now, and how many times over: `(score, hits)` |
| `multiplier()` | what the bonus is multiplied by (the `bonus_multiplier` player variable) |
| `rounded(score)` | a score rounded by `rounding_value` and `rounding_direction` |

`running_total` is the bonus so far.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../../getting-started/coming-from-mpf.md).

- `mode_settings: bonus_entries:` become `entries = (Entry(...), ...)`:
  `player_score_entry` is `player_variable`, `reset_player_score_entry` is
  `will_reset`. A template score (`(current_player.caps * 25)`) is a function.
- `display_delay_ms` and `hurry_up_delay_ms` are `display_seconds` and
  `hurry_up_seconds`.
- Slides per entry event are scenes, reading what the bonus publishes.
