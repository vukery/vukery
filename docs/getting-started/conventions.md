# Conventions

vukery's games are all written the same way, so you (or an LLM) can open any
of them and know where things are. A machine made by `vuk it` starts this way,
with the short version in its `CLAUDE.md`.

## Where things go

| | |
|---|---|
| A rule of the game | Python, in a mode named for what it does: `modes/skill_shots/mode.py` |
| A mode's scenes, shows and tables | `scenes.py`, `shows.py` and the like, next to its `mode.py` |
| What several modes use: colors, shared scenes, helpers | `modes/shared/`, in files named for what's in them: `theme.py`, `scenes.py` |
| A change to one of vukery's own modes | `modes/<its name>/mode.py`: a subclass, named for the game (`CombatTilt`), changing its settings or overriding [its steps](../modes/built-in/index.md#changing-one) with `super()` |
| The hardware, displays, sounds' settings, operator settings | [YAML, in `config/`](writing-a-game.md#which-file-each-section-goes-in) |
| Specs | `tests/`, a file for each feature (`test_multiballs.py`), with what they share in `conftest.py` and `playing.py` |

- **A mode doesn't import from another mode.** What they both need goes in
  `modes/shared/`. To react to another mode, use its events; to ask whether
  it's on, `self.is_running("multiball")`. Modes that something else lists
  together share a [tag](../modes/index.md#tags), and the list goes.
- **Progress toward a mode lives with that mode,** not in base: a small mode
  that's always on during a game (`HuntQualifier`, next to the hunt) counts the
  shots and starts it. Base is for what's true of every ball.
- **Every player variable is declared,** in the
  [`player_vars`](../modes/index.md#player-variables) of the mode it belongs to.
  Any other is an error.
- **Multiballs, ball saves, ball holds, player variables and shows are
  Python,** declared on the mode they belong to. MPF's YAML for them works, so a
  game can move over a piece at a time, but new ones aren't written that way.

## How a mode is written

```python
"""Spinner frenzy: the spinner's worth 1,000 a spin for 15 seconds, from the last hole."""

from vukery import Mode, Score, on

from ..shared.theme import GOLD

LASTS = 15


class SpinnerFrenzy(Mode):
    priority = 200
    start_on = "frenzy_lit"

    scoring = {"s_spinner": Score(1000, block=True)}

    def mode_start(self):
        self.light("l_spinner", GOLD)
        self.start_clock()

    @on.switch("s_left_hole", "s_right_hole")
    def start_clock(self):
        self.delay("over", LASTS, self.stop)
```

- **It starts by saying what the rule is,** as you'd tell a player.
- **Numbers have names,** at the top of the file: `LASTS = 15`.
- **What it scores is its [`scoring`](../modes/scoring.md) table,** unless the
  points depend on what just happened.
- **A method takes only the arguments it uses:** `def start_clock(self)`, not
  `def start_clock(self, **_)`.
- **One decorator for several names:** `@on.switch("s_left_hole", "s_right_hole")`.
- **No type hints.** Game code reads better without them, and nothing in a
  game checks them.
- **A number is written once.** A comment says why, or what the rule is; it
  doesn't repeat a value (`LASTS = 15   # 15 seconds`), which is wrong the day
  the value changes.
- **The second copy is shared code.** When another mode needs the same steps,
  they move to `modes/shared/`, as a function or a base class.
- **What a scene says is published,** with
  [`self.publish`](../media/scenes.md#values-from-modes), not kept in player
  variables. Those are for what a player has: progress, counts, awards.
- **A mode shows its own ending,** with
  [`outlasts_mode=True`](../media/scenes.md#a-modes-last-scene).
- **Music that plays all through a mode is a [`Music`](../media/sound.md#a-modes-music),**
  `music = Music("groove_thing")`: the highest running mode's is heard, and no
  mode stops another's.
- **Leave the cleaning up to vukery.** A mode's lights (`self.light`), segment
  display texts (`self.segment_display`), shows, scenes and delays end with it,
  and a looping sound stops at the end of the pass it's on (or as its
  [`mode_end_action`](../media/sound.md) says). Many modes need no `mode_stop`.
- **Say how long a scene stays** as you show it:
  `self.show_scene(jackpot, seconds=3)`.
- **An [elevated](../modes/index.md#elevated-modes) mode has a
  [`cue`](../modes/index.md#cues),** the way a player gets there, so it can be
  clicked in `vuk me` and its specs start with `game.cue("name")`.
  [`vuk what smells`](../tools/smells.md) lists the ones without.

## Before you commit

```console
vuk you               # the specs
vuk what smells       # what's unused, misspelled, copied or too big
uv run ruff check     # the layout
```

[`vuk what smells`](../tools/smells.md) lists what to look at, not errors. Fix
what it's right about, and mark what's on purpose with `# smells fine`.

Hardware that's planned but not installed is
[`wired: false`](../devices/switches.md#not-wired-yet), never a made-up number.

## Code layout

vukery's own code, its examples and [COMBAT](https://github.com/deathsave/combat) follow one layout, and a machine
made by `vuk it` is set up for it:

- **Name the parts.** Build a scene, or anything nested, a step at a time
  in named variables, then put them together:

  ```python
  @scene
  def attenzione():
      warning = Scene(
          Text("Attenzione,", y=0.7, size=0.4, color=RED),
          Text("pericolo!", y=0.3, size=0.4, color=RED),
      ).placed(height=0.5)

      return Scene(warning.blinks(every=0.25, fade=True))
  ```

  rather than one nested expression with calls chained across lines.
- **One argument per line, with a trailing comma,** once a call doesn't fit
  on a line or holds another call.
- **A blank line between the steps** of a function.
- **Lines of 100 at most.** `uv run ruff check` checks it (and sorts the
  imports). A comment that would go past it goes on its own line above.
  Aligned comments at the end of lines are fine.
