# High score

!!! note "What works"
    Built: categories, initials with the flippers and start, the award
    screens, saved tables. With the [match](match.md) mode too, the
    high scores come first, then the match.

An optional [built-in mode](../index.md#built-in-modes), as MPF's
`high_score`. List it in `modes:` to use it:

```yaml
modes:
  - high_score      # vukery's, as it is (or customized in modes/high_score/)
```

When a game ends, it holds the end (MPF's `use_wait_queue`) while every
player who beat an entry, in turn:

1. **enters initials:** the flipper buttons (switches tagged `left_flipper`
   and `right_flipper`) choose a letter, start (`start`) takes it. After the
   letters come **BACK**, which takes the last letter off (and chooses it
   again), and **END**, which finishes, as on MPF-MC's `text_input`. Once
   three letters are in, only BACK and END are left, on END, so a wrong
   letter can still be undone. Or until time runs out (`???` if nothing was
   taken);
2. **sees each award** for a few seconds.

Then the tables are saved in `data/high_scores.yaml` in the machine folder
(new machines keep `data/` out of git) and the game ends. In specs, the rig
keeps them in a temporary folder instead, so a spec run never changes them. A score that ties
an entry doesn't beat it.

## Its settings

In `modes/high_score/mode.py`, a subclass changes what it declares, and
nothing else:

```python
from vukery.modes import HighScore

from .scenes import award, initials


class CombatHighScore(HighScore):
    categories = {                      # player variable: its labels, best first
        "score": [
            "AMMIRAGLIO",
            "PUNTEGGIO ELEVATO 1",
            "PUNTEGGIO ELEVATO 2",
            "PUNTEGGIO ELEVATO 3",
            "PUNTEGGIO ELEVATO 4",
        ],
        "multiball_score": ["DUE PALLE CAMPIONE", "SECONDO DUE PALLE"],
    }
    defaults = {                        # the starting tables
        "score": [
            ("ZAC", 240_000),
            ("CAR", 200_000),
            ("RIA", 150_000),
            ("COM", 100_000),
            ("BAT", 50_000),
        ],
        "multiball_score": [("ZAC", 1_000), ("CAR", 500)],
    }
    enter_initials_seconds = 45
    award_seconds = 4
    look = HighScore.Look(enter_initials=initials, award=award, music="high_score_bgm")
```

| Setting | Default | MPF |
|---|---|---|
| `categories` | `score`: GRAND CHAMPION, HIGH SCORE 1 to 4 | `categories` |
| `defaults` | VUK, ERY, PIN, BAL, LZZ | `defaults` |
| `reverse_sort` | none | `reverse_sort` |
| `formats` | none: values read with thousands commas | none |
| `enter_initials_seconds` | `20` | `enter_initials_timeout` |
| `award_seconds` | `4` | `award_slide_display_time` |
| `look` | vukery's two scenes, no music | `slide_player`, `sound_player` |

### Where the lowest wins

A lap time or a time to a goal is best when it's lowest. List its category
in `reverse_sort`, as MPF does, and say how it reads in `formats`. The player
variable starts at 0, which means none yet:

```python
class GrandPrixHighScore(HighScore):
    categories = {
        "score": ["Grand Champion", "1st Place", "2nd Place", "3rd Place"],
        "best_lap": ["Lap Record"],                 # milliseconds
    }
    reverse_sort = {"best_lap"}
    formats = {"best_lap": lambda ms: f"{ms / 1000:.1f} s"}
```

To do more, override [its steps](#its-steps); or replace it with a
`high_score` mode of your own that isn't a subclass.

## Its scenes and events

Scenes read what it publishes (see [publishing values](../../media/scenes.md#values-from-modes)):

| Value | |
|---|---|
| `{high_score.player}` | the player entering initials |
| `{high_score.award}` | the award's label |
| `{high_score.initials}`, `{high_score.letter}` | the letters taken, and the choice: a letter, `BACK` or `END` |
| `{high_score.seconds_left}` | the time left to enter them, counting down each second |
| `{high_score.name}`, `{high_score.value}` | the award being shown |
| `{high_score.formatted}` | its value as its category's `formats` reads it (`7.9 s`), or with thousands commas |
| `{high_score.score1_name}`, `…_value`, `…_label`, `…_formatted` | the tables, as MPF's machine variables (`score1` to `score5`, `multiball_score1`…) |

**Mid-game,** another mode reads a table's places, best first, with
`entries()`: each a `HighScore.Entry`, with a `label`, a `name` and a `value`. Passing a high
score, or a lap record to beat:

```python
for entry in self.machine.modes["high_score"].entries("score"):
    ...                     # entry.label: GRAND CHAMPION, entry.name: VUK, entry.value: 50000
```

**Passing one:** when a player's score (or any category's player variable) gets past a place
on a table, as the table stood when the game started, it posts `high_score_passed`:

| | |
|---|---|
| `category` | the table: `score`, `best_lap`… |
| `place` | 1 is the best |
| `label`, `name`, `value` | the place passed |
| `player_num` | who passed it |

Each player passes each place once, and several at once post only the best of them. A tie
doesn't pass, as it doesn't beat the place at the end; where the lowest wins (`reverse_sort`), a
lower value passes.

```python
@on.event("high_score_passed")
def passed(self, place, player_num, **entry):
    self.publish(name=entry["name"], player=player_num)
    self.show_scene(passed_them, seconds=2)
```

Events, with MPF's names: `high_score_enter_initials` (`player_num`,
`award`), `high_score_award_display` (`player_name`, `award`, `value`),
`high_score_complete`. vukery's: `high_score_passed`.

## Its steps

Override any of these in the mode's subclass (see [changing a built-in mode](index.md#changing-one)). A step keeps the events it runs on; call `super()` to keep what it does.

| Step | When |
|---|---|
| `ask_initials(player, award)` | a player is asked for their initials, for their best award |
| `letter_left()` / `letter_right()` | the flippers change the choice |
| `take_letter()` | start takes it: a letter, BACK (the last letter off) or END (done) |
| `finish_initials()` | a player's initials are in, or their time ran out |
| `record()` | the awards go in the tables, which are saved |
| `show_award(award, name)` | each award shown, for `award_seconds` |
| `reset()` | the tables back to their defaults |

An `Award` (from `vukery.modes.high_score`) is one place won: its `player`
(the number), `category` (`score`), `label` (`GRAND CHAMPION`) and `value`.
`file` is where the tables are saved (`high_scores.yaml`, in the machine's
data folder).

| Decision | Returns |
|---|---|
| `awards()` | who beat which entry, best first in each category |
| `better(category, value)` | a sort key that puts the best first |
| `formatted(category, value)` | a value as its category's `formats` reads it |
| `entries(category)` | a table's places, best first |

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `high_score:` in the mode's config | settings on a subclass of `HighScore` |
| the `high_score` mode in `modes:` | `high_score` in `modes:` |
| machine variables `score1_name`… | `{high_score.score1_name}`… in scenes; `data/high_scores.yaml` |
| `text_input` widget, `high_score_enter_initials` slide | the `enter_initials` scene in its `look` |
