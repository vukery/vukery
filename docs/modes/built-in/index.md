# Built-in modes

vukery ships the modes every pinball machine needs. Today that's **[attract](attract-and-game.md)**,
**[game](attract-and-game.md)**, **[final scores](attract-and-game.md#final-scores)**, **[bonus](bonus.md)**, **[credits](credits.md)**, **[high score](high-score.md)**, **[info lights](info-lights.md)**, **[match](match.md)**,
**[replay](replay.md)**, **[tilt](tilt.md)** and **[maintenance](maintenance.md)** (turned on
with `maintenance: enabled`, not `modes:`). (Ball saves and ball search are
[devices](../../devices/ball-saves.md), as in MPF.) Core modes always run;
optional ones run when the game lists them in `modes:`. A game changes a
built-in mode with a subclass, never by copying its code and editing it. Each is a `BuiltIn`, a
[Mode](../index.md) with what makes it one of vukery's.

## Changing one

A built-in mode is a Python class like any of the game's, and a game changes
it the way it would any class: a subclass, in the mode's folder
(`modes/bonus/mode.py`). A folder for an optional built-in mode needs the
mode listed in `modes:` too, since that's what turns it on. Attract and game
always run, so their folders are picked up on their own.

Every built-in mode has the same three kinds of things to change:

- **settings:** class attributes, such as high score's categories or the
  bonus's `display_seconds`, and its **look** (the scene, sound or show for
  each moment);
- **steps:** what it does, one public method each (the bonus's
  `count(entry, score, hits)`, tilt's `tilt()`). Override one and call
  `super()` to keep what it did, before or after your own. A step keeps the
  events it ran on: the override needs no `@on`;
- **decisions:** methods that work something out and return it (the
  bonus's `worth(entry)`, match's `winner_number(numbers)`). Override one to
  decide differently.

```python
# modes/bonus/mode.py
from vukery.modes import Bonus, Entry


class CombatBonus(Bonus):           # still the bonus mode
    entries = (Entry("bonus_esplosione", 1000, player_variable="explosion_bonus"),)
    display_seconds = 1.2

    def count(self, entry, score, hits):
        super().count(entry, score, hits)       # it's counted, posted and published…
        self.play_sound("explosion_pool")       # …and sounds like COMBAT
```

A subclass can also add `@on` handlers, override `mode_start` and
`mode_stop` (call `super()`), and have helpers of its own. Each mode's page
lists its steps and decisions: they're the interface, and they keep working
from one version to the next.

**What's private is refused.** Names that start with `_` are vukery's own
and may change in any version: a subclass that defines one the mode already
has is refused as the class is defined, so a helper of the game's can't
quietly replace one of vukery's. Give yours another name.

**Replacing:** the *optional* built-in modes (high score, replay, match and
the like) can be replaced outright. A mode of the game's own with the same
name, not a subclass, runs instead. The *core* ones, attract, game and final scores, can't
be replaced, only changed with a subclass.

| Built-in mode | Kind | Steps and decisions |
|---|---|---|
| [`attract`](attract-and-game.md#attract) | core | `start_pressed`, `start_released` |
| [`final_scores`](attract-and-game.md#final-scores) | core | `shown`; `scores_for` |
| [`game`](attract-and-game.md#game) | core | `start_pressed`, `start_released`, `flipper_pressed`, `ball_drained`, `end_ball`, `end`; `balls_per_game`, `max_players` |
| [`bonus`](bonus.md#its-steps) | optional | `begin`, `count`, `subtotal`, `multiply`, `total`, `finish`, `hurry_up`; `worth`, `multiplier`, `rounded` |
| [`credits`](credits.md#its-steps) | optional | `coin`, `award`, `matched`, `replayed`, `player_joins`, `clear`, `reset_earnings`, `show`, `hide`; `can_play` |
| [`high_score`](high-score.md#its-steps) | optional | `ask_initials`, `letter_left`, `letter_right`, `take_letter`, `finish_initials`, `record`, `show_award`, `reset`; `awards`, `better`, `formatted`, `entries` |
| [`match`](match.md#its-steps) | optional | `show_match`; `numbers`, `winner_number` |
| [`replay`](replay.md#its-steps) | optional | `scored`, `award`, `readjust`; `current_score`, `rounded` |
| [`maintenance`](maintenance.md#its-steps) | core, on with `maintenance: enabled` | `exit`, `start_update`, `switch_changed`; `menu`, `cells` |
| [`tilt`](tilt.md#its-steps) | optional | `bob`, `warning`, `tilt`, `slam_tilt`, `reset_warnings`, `clear`, `show`, `hide`; `warnings`, `is_playing` |

Settings and looks are on each mode's page.
