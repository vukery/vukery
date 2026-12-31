# Conventions

vukery's games are all written the same way, so you (or an LLM) can open any
of them and know where things are. A machine made by `vuk it` starts this way,
with the short version in its `AGENTS.md`.

## Where things go

| | |
|---|---|
| A rule of the game | Python, in a mode named for what it does: `modes/skill_shots/mode.py` |
| A mode's scenes, shows and tables | `scenes.py`, `shows.py` and the like, next to its `mode.py` |
| What several modes use: colors, shared scenes, helpers | `modes/shared/`, in files named for what's in them: `theme.py`, `scenes.py` |
| A change to one of vukery's own modes | `modes/<its name>/mode.py`: a subclass, named for the game (`CombatTilt`), changing its settings or overriding [its steps](../modes/built-in/index.md#changing-one) with `super()` |
| A display effect (storm clouds, fire, a glow, a shader from another engine) | GLSL in `assets/shaders/`, written as Shadertoy's are, shown by a [`Shader`](../media/scenes.md#shader) actor |
| Something drawn (lightning, a reticle, sparks, Godot's `_draw()`) | [shapes](../media/scenes.md#shapes-line-polygon-circle-arc) in the mode's `scenes.py`, timed with `.appears()` |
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
  game can move over a piece at a time, but new ones aren't written that way, and a
  migration converts it: [`vuk what smells`](../tools/smells.md) lists what's left.
- **A game builds from vukery's parts,** and MPF's logic blocks, timers and shot
  profiles from them ([Rules from parts](../modes/rules.md)), never from a copy of
  MPF's engines.
- **A game uses vukery's public names only:** nothing that starts with `_`
  (`machine._…`), and no function of its own put in place of one of vukery's. When a
  game can't do without that, vukery is missing something: say so, and write it down.

## How a mode is written

```python
"""Spinner frenzy: the spinner's worth 1,000 a spin for 15 seconds, from the last hole."""

from vukery import Mode, Score, on

from ..shared.theme import GOLD

LASTS = 15


class SpinnerFrenzy(Mode):
    priority = 200
    start_on = "frenzy_lit"

    scoring = {"s_spinner": Score(1000, will_block=True)}

    def mode_start(self):
        self.light("l_spinner", GOLD)
        self.start_clock()

    @on.switch("s_left_hole", "s_right_hole")
    def start_clock(self):
        self.delay("over", LASTS, self.stop)
```

- **It starts by saying what the rule is,** as you'd tell a player.
- **Numbers have names,** at the top of the file: `LASTS = 15`.
- **A class is named for what it is,** never something-`Mode`: every mode is one. A change to one
  of vukery's built-ins is named for the game (`CombatTilt`).
- **What it scores is its [`scoring`](../modes/scoring.md) table,** unless the
  points depend on what just happened.
- **A method takes only the arguments it uses:** `def start_clock(self)`, not
  `def start_clock(self, **_)`.
- **One decorator for several names:** `@on.switch("s_left_hole", "s_right_hole")`.
- **A yes or no reads like a question,** as vukery's do: `is_`, `will_`, `can_`
  or `has_`, never `does_` (`def is_lit(self)`, `Score(5000, will_block=True)`).
- **No type hints.** Game code reads better without them, and nothing in a
  game checks them.
- **A number is written once.** A comment says why, or what the rule is; it
  doesn't repeat a value (`LASTS = 15   # 15 seconds`), which is wrong the day
  the value changes.
- **The second copy is shared code.** When another mode needs the same steps,
  they move to `modes/shared/`, as a function or a base class.
- **What a scene says is published,** with
  [`self.publish`](../media/scenes.md#values-from-modes), not kept in player
  variables. Those are for what a player has: progress, counts, awards. A
  number that counts is published with
  [`count_from`](#a-hurry-up).
- **Switches scored alike are a switch group,** and its name is their key in
  the `scoring` table: [see below](#scoring-many-switches-alike).
- **A mode shows its own ending,** with
  [`will_outlast_mode=True`](../media/scenes.md#a-modes-last-scene).
- **A sound on a switch or an event is an entry in the mode's
  [`sounds`](../media/sound.md#what-things-sound-like) table,**
  `"sw_tag_slings": "boing"`, not a handler: the highest running mode's is
  heard, so a mode with sounds of its own quiets the ones under it with `None`,
  not an `is_running` check. See [what things sound like](#what-things-sound-like).
- **A mode's music is a [`Music`](../media/sound.md#a-modes-music),**
  `music = Music("groove_thing")`: the highest running mode's is heard, and no
  mode stops another's. See [a multiball](#a-multiball).
- **Leave the cleaning up to vukery.** A mode's lights (`self.light`), segment
  display texts (`self.segment_display`), shows, scenes and delays end with it,
  and a looping sound stops at the end of the pass it's on (or as its
  [`mode_end_action`](../media/sound.md) says). Many modes need no `mode_stop`.
- **Light everything again on each change,** from what the game says: a light
  lit the same way again is left alone, and a flashing one
  [keeps its beat](../devices/lights.md#lighting-one-from-a-mode).
- **Ask the game where the ball is,**
  [`game.is_ball_in_play`](../modes/built-in/attract-and-game.md) and
  `game.is_ball_ending`, rather than keeping a flag from `ball_will_end`.
- **A saucer that keeps the ball a moment** says so on its hold:
  `BallHold("bd_missile", release_after=1)`, not a delay of its own.
- **Say how long a scene stays** as you show it:
  `self.show_scene(jackpot, seconds=3)`.
- **An [elevated](../modes/index.md#elevated-modes) mode has a
  [`cue`](../modes/index.md#cues),** the way a player gets there, so it can be
  clicked in `vuk me` and its specs start with `game.cue("name")`.
  [`vuk what smells`](../tools/smells.md) lists the ones without.

### Words for switches

The same few words, in code, docs, specs and comments, in vukery and the games:

| Word | For | |
|---|---|---|
| **hit** | the ball, or the game: a target, a lane, a shot | `<bank>_hit`, a skill shot's `hit_by`; "hit the lit lane" |
| **tap** | a switch active a moment, then inactive | `game.switch("s_target")`, a cue's `cue.switch(...)`, a quick click in `vuk me` |
| **hold** | a switch kept active until it's let go | `game.switch("s_hole", state="active")`, a long click, a key in `vuk me` |
| **press** | a person's button or key, as in everyday English | start, the flipper buttons, a key |
| **active**, **inactive** | the switch's state, and its events | `s_target_active`, `is_active` |

A switch goes **active**; it doesn't "close". An NC switch (an opto) opens when a ball's there, and
vukery inverts it, so only "active" is true of both. "Closed" and "open" are kept for the contact
itself, as a board reads it.

## Common patterns

Most of a game is made of a few patterns. Each has its page; this is how each
one looks when a game uses it.

### Progress toward a mode

A small mode, on all game, counts the shots and lights the inserts, and its
count is the player's: it comes back on their next ball.

```python
# modes/hunt_qualifier/mode.py
"""Three targets light the hunt."""

from vukery import Ladder, Mode, on


class HuntQualifier(Mode):
    start_on = "ball_started"

    tracks = Ladder("l_tracks")            # player.tracks is the step, lit from the bottom

    @on.switch("hunt_targets")             # a switch group: any of them
    def tracked(self):
        self.tracks.advance()

    @on.event("tracks_complete")
    def light_the_hunt(self):
        self.post("hunt_lit")              # the hunt's start_on
        self.tracks.reset()
```

See [Banks and ladders](../modes/groups.md). A row of lanes that the flippers
rotate is a `Bank`.

### A multiball

What a multiball adds, its balls, ball save and music, it declares, and they
end with it. It ends as its multiball does:

```python
# modes/hunt/mode.py
"""The hunt: two balls, and the scoop's a jackpot until one drains."""

from vukery import Mode, Multiball, Music, Score

JACKPOT = 50_000


class Hunt(Mode):
    priority = 300
    start_on = "hunt_lit"

    multiball = Multiball(balls=2, shoot_again=15)   # 15 seconds of ball save
    music = Music("hunt")                                  # over the base's, while it runs

    scoring = {"s_scoop": Score(JACKPOT, will_block=True)}
```

See [Multiballs](../devices/multiballs.md) and
[A mode's music](../media/sound.md#a-modes-music).

### A hurry-up

A value that counts down until it's collected or runs out. `count_from`
publishes it for the scene, and its `value` is what to pay:

```python
# modes/gun_hurry_up/mode.py
"""The gun: from 100,000 down to 10,000 over 20 seconds. The kicker collects it."""

from vukery import Mode, on

from .scenes import gun

WORTH = 100_000
LEAST = 10_000
LASTS = 20


class GunHurryUp(Mode):
    priority = 400
    start_on = "gun_lit"
    scenes = (gun,)                        # the scenes it shows, from its scenes.py

    def mode_start(self):
        # {gun_hurry_up.worth}, for the scene
        self.worth = self.count_from("worth", WORTH, to=LEAST, seconds=LASTS)
        self.show_scene(gun)
        self.stop(after=LASTS)

    @on.switch("s_kicker_gun")
    def collected(self):
        self.score(self.worth.value)
        self.stop()
```

See [Counting](../media/scenes.md#counting).

### Scoring many switches alike

A switch group's name is a key in a scoring table, for each of its switches.
One that pays something else has its own entry:

```python
class Base(Mode):
    scoring = {
        "playfield_switches": 10,     # every switch in the group
        "s_scoop": 1000,              # but this one
        "s_outlane_left": 0,          # and nothing here
    }
```

See [Scoring](../modes/scoring.md#scoring).

### What things sound like

```python
class Hunt(Mode):
    priority = 300
    sounds = {
        "s_scoop": "jackpot",                 # a switch
        "sw_pops": "gunshot",                 # a switch tag
        "hunt_targets": "ricochet",           # a switch group
        "s_outlane_left": None,               # quiet: base's drain sound isn't heard
    }
```

The highest running mode's entry is heard. See
[What things sound like](../media/sound.md#what-things-sound-like).

### A scene for a moment

A scene is a function in the mode's `scenes.py`. The mode lists it, and says
how long it's up as it shows it:

```python
# modes/hunt/scenes.py
from vukery.media.scenes import Scene, Text, scene


@scene
def jackpot():
    return Scene(Text("JACKPOT", size=0.4), Text("{hunt.jackpot}", y=0.25))


# modes/hunt/mode.py
from .scenes import jackpot


class Hunt(Mode):
    scenes = (jackpot,)

    @on.switch("s_scoop")
    def jackpot_scored(self):
        self.publish(jackpot=f"{JACKPOT:,}")
        self.show_scene(jackpot, seconds=2)
```

See [Scenes](../media/scenes.md).

### A light show

A show is a function in the mode's `shows.py` that yields its steps:

```python
# modes/hunt/shows.py
from vukery.shows import show, step


@show
def tracks_chase():
    for light in ("l_tracks1", "l_tracks2", "l_tracks3"):
        yield step(0.1, lights={light: "on"})
        yield step(0.1, lights={light: "off"})


# modes/hunt/mode.py
from .shows import tracks_chase


class Hunt(Mode):
    def mode_start(self):
        self.play_show(tracks_chase)      # stops with the mode
```

See [Shows](../media/shows.md).

### A spec for it

A spec gets there by the mode's [cue](../modes/index.md#cues), plays the
shot and says what should happen:

```python
# tests/test_hunt.py
from vukery.testing import expect


def describe_hunt():
    def it_pays_the_jackpot_on_the_scoop(game):
        game.cue("hunt")
        before = game.player.score

        game.switch("s_scoop")

        expect(game.player.score - before).to_equal(50_000)
        expect(game.scene()).to_equal("jackpot")
```

See [Testing a game](../testing/index.md).

## Before you commit

```console
vuk you               # the specs
vuk what smells       # what's unused, misspelled, copied or too big
uv run ruff check     # the layout
```

[`vuk what smells`](../tools/smells.md) lists what to look at, not errors. Fix
what it's right about, and mark what's on purpose with `# smells fine`.

Hardware that's planned but not installed is
[`is_wired: false`](../devices/switches.md#not-wired-yet), never a made-up number.

Every switch and light has its place in `config/dashboard.yaml`, so `vuk me`
shows the whole machine: `[x, y]` from 0 to 1, from the bottom-left of
`assets/images/playfield.jpg` (or of the backbox). Dragging them there in
`vuk me` writes the file, and so does writing it by hand from the picture.

A coding agent sees what `vuk me` shows by running
`print(await machine.media.screenshots())` in it with
[`vuk with`](../tools/cli.md#vuk-with): every window, saved in `data/screenshots/`. Look at
the scenes there, not only at the specs: a scene that's never seen is easy to get wrong.
Where `vuk me` can't open a window, the game hasn't been seen, and isn't done.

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

      return Scene(warning.blinks(every=0.25, will_fade=True))
  ```

  rather than one nested expression with calls chained across lines.
- **One argument per line, with a trailing comma,** once a call doesn't fit
  on a line or holds another call.
- **A blank line between the steps** of a function.
- **Lines of 100 at most.** `uv run ruff check` checks it (and sorts the
  imports). A comment that would go past it goes on its own line above.
  Aligned comments at the end of lines are fine.
