# Built-in modes

vukery ships the modes every pinball machine needs. Today that's **attract**,
**game**, **[bonus](bonus.md)**, **[credits](credits.md)**, **[high score](high-score.md)**, **[match](match.md)**,
**[replay](replay.md)**, **[tilt](tilt.md)** and **[maintenance](maintenance.md)** (turned on
with `maintenance: enabled`, not `modes:`). (Ball saves and ball search are
[devices](../../devices/ball-saves.md), as in MPF.) Core modes always run;
optional ones run when the game lists them in `modes:`. A game changes a
built-in mode only in the ways it declares, never by copying its code and
editing it.

**Customizing:** a built-in mode lists what can change (its
`customizable`), in three kinds:

- **settings:** class attributes, such as high score's categories;
- **look:** the scene, sound or show for each moment, such as the
  initials screen;
- **hooks:** a few methods with a fixed signature that return a
  decision.

Change them in a subclass, in the mode's folder (`modes/high_score/`). A
folder for an optional built-in mode needs the mode listed in `modes:` too,
since that's what turns it on. Attract and game always run, so their folders
are picked up on their own:

```python
# modes/high_score/mode.py
from vukery.modes import HighScore


class CombatHighScore(HighScore):   # still the high_score mode
    enter_initials_seconds = 45
```

**Anything else is refused** when the class is defined: overriding another
method (`mode_start`, say) or setting, or adding an `@on` handler. The error
says what the mode can change. For more behavior, react to the built-in
mode's events in a mode of your own.

**Replacing:** the *optional* built-in modes (high score, replay, match and
the like) can be replaced outright. A mode of the game's own with the same
name, not a subclass, runs instead. The *core* ones, attract and game, can't
be replaced, only customized.

| Built-in mode | Kind | Can change |
|---|---|---|
| `attract` | core | nothing yet |
| `game` | core | nothing yet (balls and players are in `game:`) |
| [`bonus`](bonus.md) | optional | `entries`, `display_seconds`, `hurry_up_event`, `hurry_up_seconds`, `end_bonus_event`, `keep_multiplier`, `skip_if_zero`, `rounding_value`, `rounding_direction`, `look` |
| [`credits`](credits.md) | optional | `coins`, `pricing`, `max_credits`, `look` |
| [`high_score`](high-score.md) | optional | `categories`, `defaults`, `enter_initials_seconds`, `award_seconds`, `look` |
| [`match`](match.md) | optional | `non_match_number_step`, `match_seconds`, `look` |
| [`replay`](replay.md) | optional | `replay_score`, `levels`, `adjust`, `never_below`, `rounded_to`, `award_seconds`, `look`, `priority` |
| [`maintenance`](maintenance.md) | core, on with `maintenance: enabled` | `message_seconds`, `items`, `switch_sound`, `look` |
| [`tilt`](tilt.md) | optional | `warnings_to_tilt`, `multiple_hit_window`, `settle_time`, `reset_warnings_events`, the switch tags, `tilt_warnings_player_var`, `look` |
