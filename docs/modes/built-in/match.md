# Match

!!! note "What works"
    Built: the match number, its events, the `match_percentage` setting, the
    screen. With the [credits](credits.md) mode, each player who matched gets a
    credit. On free play, a match is for show.

An optional [built-in mode](index.md), as MPF's `match`. List it in `modes:`
to use it:

```yaml
modes:
  - match
```

When a game ends, it holds the end (MPF's `use_wait_queue`) while it draws a
number:

- **Each player's number** is the last two digits of their score.
- **The match:** each different player number has a `match_percentage`
  chance of coming up. Otherwise the number is one nobody has, a multiple of
  `non_match_step` (10, since scores usually end in 0).
- **The screen** shows `MATCH`, the number and every player's number for
  `seconds`. The game ends once that time has passed and every handler
  of the match event has let it go.
- With the [high score](high-score.md) mode too, initials come first, then
  the match, as in MPF.
- A slam-tilted game ends with no match.

## Events

MPF's, both queue events, so a show or a sound can hold the end of the game
until it's done (`queue.wait()`, then `queue.clear()`):

| Event | When | Arguments |
|---|---|---|
| `match_has_match` | at least one player matched | `winner_number`, `winners` (how many matched), `match_number0` … `match_number<max_players - 1>` (each player's number, or `""`) |
| `match_no_match` | nobody did | the same, with `winners` 0 |

The `match_number` machine variable holds the number drawn.

## The match percentage

An operator [setting](../../running/settings-and-audits.md) the mode adds, as
in MPF: `match_percentage`, with the values 0 (Never), 2, 5, 10 (the default),
15, 30 and 50 percent. A game's own `settings: match_percentage:` takes its
place.

## Its settings

```python
# modes/match/mode.py
from vukery.modes import Match
from vukery.shows import sound

from .scenes import match


class CombatMatch(Match):
    seconds = 4
    look = Match.Look(scene=match, show=sound("match_spin"))
```

| Setting | Default | MPF |
|---|---|---|
| `non_match_step` | `10` | `mode_settings: non_match_number_step` |
| `seconds` | `3` | (MPF shows it with slides) |
| `look` | `Match.Look(scene=match, show=None)`: `show` plays as the number is drawn | slides and sounds on the events |

Scenes read `{match.number}` (two digits), `{match.numbers}` (every
player's, two digits each, spaced) and `{match.winners}`.

**In specs,** [`game.random(...)`](../../testing/writing-specs.md#fixing-what-chance-picks)
fixes the draw: `game.random(True, 37)` is a match on 37, and
`game.random(False, 50)` is no match, with 50 drawn.

## Its steps

Override any of these in the mode's subclass (see [changing a built-in mode](index.md#changing-one)). A step keeps the events it runs on; call `super()` to keep what it does.

| Step | When |
|---|---|
| `show_match(number, numbers, winners)` | the number drawn, against each player's |

| Decision | Returns |
|---|---|
| `numbers()` | each player's number: their score's last two digits |
| `winner_number(numbers)` | the match number |

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `modes: - match` | the same |
| `match_percentage` setting | the same setting and values |
| `match_has_match`, `match_no_match` | the same events and arguments |
| `non_match_number_step` | `non_match_step`, a class setting |
| the credits mode awards a credit for a match | the same, with nothing to configure |
