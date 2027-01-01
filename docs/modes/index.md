# Modes

Game logic lives in modes. A mode is a Python class that extends `Mode`, in
`modes/<name>/mode.py`. Name it for what it does (`HoleScore`, `Frenzy`).
vukery has no `CustomCode`: anything that hooks into the machine is a mode.

**Every folder in `modes/` is a mode,** loaded without a config entry.
The exceptions are `modes/shared/`, for
[code that several modes use](#shared-code), and `modes/vukery/`, for overrides. A folder without a
`mode.py` stops the machine with a message. To turn a mode off, remove its
folder. The config's `modes:` lists only vukery's
[optional built-in modes](#built-in-modes) that run.

```python
from vukery import Mode, Score, on


class Frenzy(Mode):
    priority = 200
    start_on = "frenzy_lit"

    scoring = {
        "s_target": Score(5000, will_block=True),
        "s_left_sling": 100,
    }

    def mode_start(self):
        self.delay("over", 10, self.stop)
```

The complete, commented example is `examples/basic` (its `base` and `frenzy`
modes).

## Tags

Modes that have something in common can say so, with `tags`:

```python
class GreatWar(Mode):
    tags = "multiballs"          # or several: ("multiballs", "wizard")
```

Others ask about the tag instead of listing the modes, so a new one joins by
tagging itself, and no list falls behind:

```python
    @on.switch("s_ramp")
    def light_locks(self):
        if not self.is_running("multiballs"):      # any mode with the tag
            self.light("l_lock", "red")
```

- **Each start and stop posts the tag's event too,** right after the mode's
  own: `mode_multiballs_started` and `mode_multiballs_stopped`, with which
  one it was as `mode`. They're posted for each mode, so another of them can
  still be running.
- **A name that's neither a mode nor a tag is an error,** and a tag can't have a
  mode's name.

## A mode's files

A mode is a folder, and its main file is always `mode.py`.

- **`mode.py` holds the class and everything that configures the mode:**
  its settings (priority, `start_on`…) and its scoring table.
- **Bigger parts go in files next to it,** imported with a relative import:
  - its scenes in `scenes.py`;
  - its shows in `shows.py` (see [Shows](../media/shows.md));
  - helper code in a module of its own.

```text
modes/base/
  mode.py       the Mode class: settings, scoring table, rules
  scenes.py     @scene functions
  shows.py      @show functions
```

```python
# modes/base/mode.py
from vukery import Mode

from .scenes import score   # a file next to this one


class Base(Mode):
    priority = 100
    start_on = "ball_started"
    scoring = {"s_target": 1000, "s_left_sling": 10}
    scenes = (score,)
```

- **Any Python file name works;** `scenes.py` and `shows.py` are conventions.
- **A small mode can stay in one file,** as in `examples/basic`. Both ways
  load the same.
- **Every folder in `modes/` is a mode**, so each needs a `mode.py`; vukery
  checks when the machine starts. The exceptions are `modes/shared/`,
  `modes/vukery/` (reserved for overrides) and folders inside a mode.

### Shared code

What several modes use goes in `modes/shared/`: the game's colors, scenes
they're all built on, helpers. Its files are named for what's in them, and
modes import them like their own:

```python
from ..shared.theme import GOLD, backdrop
```

## Settings

Settings are class attributes:

| Setting | Default | What it does | MPF |
|---|---|---|---|
| `priority` | `100` | Higher runs first and can block lower (see [Priority](#priority)) | `mode: priority` |
| `start_on` | none | Event name, or a tuple of names, that start the mode | `start_events` |
| `stop_on` | none | Event name(s) that stop it | `stop_events` |
| `start_priority` | `0` | Added to its priority for when it starts among an event's handlers. `ball_ending` stops the ball's modes at 0, so a mode that starts below that comes after them | `start_priority` |
| `is_game` | `True` | Only runs during a game, and stops when it ends | `game_mode` |
| `will_stop_on_ball_end` | as `is_game` | Stops at the end of each ball | `stop_on_ball_end` |
| `stop_after` | none | Seconds it runs for, from its start, unless something stops it sooner: a hurry-up. `self.stop(after=…)` starts the clock over | a `timers:` device that stops the mode |
| `will_use_wait_queue` | `False` | Started by a queue event (such as `game_ending`), holds it until the mode stops: the game ends after it | `use_wait_queue` |
| `scoring` | `{}` | What the mode scores (see [Scoring](#scoring)) | `variable_player` |
| `player_vars` | `{}` | The player variables it keeps, and what each starts a game as: `{"ramps": 0}` | `player_vars` |
| `scenes` | `()` | The `@scene` functions the mode can show (see [Displays and scenes](../media/scenes.md)) | `slides` / `slide_player` |
| `name` | from the class | `HoleScore` → `hole_score` | the mode's folder name |

For code that runs the whole time the machine is on, set `is_game = False`
and `start_on = "reset_complete"`. It stays on from ball to ball, too.

## Priority

**Where it's set:** `priority` on the mode class. It isn't in YAML.

**What it decides:**
- **Order:** when a switch is hit or an event is posted, every running
  mode's handlers run highest priority first.
- **Blocking:** a mode can stop lower-priority modes' scoring for the same
  hit (see [Blocking](scoring.md#blocking)). It can never block a mode above it.
- **Scenes:** a scene's priority is its mode's priority plus the
  `priority=` passed to `show_scene()`, and each display shows its highest.
- **Shows:** a show's priority is its mode's priority plus the `priority=`
  passed to `play_show()`, and each light shows its highest.

**The built-in modes:** attract is `10` and game is `20`, as in MPF. Use
`100` and up for your own game modes.

A single handler can be nudged within its mode:
`@on.switch("s_hole", priority=5)` runs at the mode's priority plus 5.

## Scoring

What a mode scores is its `scoring` table: switches and events, points and
other player variables, blocking lower modes, and score adjusters such as
multipliers. See [Scoring and blocking](scoring.md).

## Reacting to things

| Decorator | Runs when |
|---|---|
| `@on.switch("s_target")` | the switch goes active |
| `@on.switch("s_target", state="inactive")` | it goes inactive |
| `@on.switch("s_hole", hold=2)` | it has stayed active for 2 seconds |
| `@on.switch("lanes")` | any switch in a [switch group](groups.md) does |
| `@on.switch("s_left_inlane", "s_right_inlane")` | any of them does |
| `@on.event("ball_started")` | the event is posted |
| `@on.event("ball_started", "extra_ball_awarded")` | any of them is |

**A method gets only the arguments it names.** An event can be posted with
several, and most methods want none of them:

```python
@on.event("player_score")
def scored(self):                    # nothing: it only wants to know
    self.play_sound("ding")

@on.event("player_score")
def big_score(self, change):         # one of the event's: value, prev_value, change, player_num
    if change >= 100_000:
        self.play_sound("crowd")
```

`mode_start` and `mode_stop` work the same way, with the arguments of the
event that started or stopped the mode. `**args` gets them all.

**Which one was it?** With several names, a method can ask: `event` is the
event's name; `switch` is the switch's name, and `index` its place in the
group (or among the names), from 0:

```python
@on.event("fuel_low", "tires_low")
def low(self, event):
    self.play_sound(event)
```

### Holding a queue event

Some events wait for their handlers before going on: they're *queue events*, marked
"(queue)" where they're listed, such as `ball_ending`, `mode_<name>_starting` and
`balldevice_<name>_ball_eject_attempt`. A handler that takes `queue` can hold one with
`queue.wait()`, and lets it go on with `queue.clear()`, then or later. This is MPF's
`queue_relay_player`: a store open while a ball is waiting to be served keeps it in the
trough until the store closes:

```python
class Store(Mode):
    start_on = "store_open"
    stop_on = "store_closed"
    held = None

    @on.event("balldevice_bd_trough_ball_eject_attempt")
    def hold_the_ball(self, queue):
        queue.wait()                      # the trough waits, ball and all...
        self.held = queue

    def mode_stop(self):
        if self.held:
            self.held.clear()             # ...until the store closes
```

A held event stays held after the mode's handlers are gone, so the mode that holds it
lets it go as it stops. `queue.is_waiting` says whether it's still held. To post a
queue event of your own (MPF's `queue_event_player`), use
`self.machine.events.post_queue(name, callback=...)`: the callback runs once every
handler has let it go.

A method that runs on both events and switches takes a decorator of each. A switch can have a handler and a
scoring entry in the same mode. [Banks and ladders](groups.md),
declared on a mode like its `scoring`, light inserts for each player, and its
[`sounds`](../media/sound.md#what-things-sound-like) table says what switches and
events sound like.

### A mode built on another

A mode can be a subclass of another: a base class in `modes/shared/` that
several modes share, or one of vukery's [built-in modes](built-in/index.md#changing-one).
Its methods override the base's like any Python class's, and **an overridden
handler keeps the base's decorators:** it runs on the same switches and
events with no `@on` of its own. Call `super()` to keep what the base did.
A decorator on the override adds to the base's.

```python
# modes/shared/hurry_up.py
from vukery import Mode, on


class HurryUp(Mode):
    @on.switch("s_kicker_gun")
    def collected(self):
        self.score(50_000)
        self.stop()


# modes/gun_hurry_up/mode.py
from ..shared.hurry_up import HurryUp


class GunHurryUp(HurryUp):
    def collected(self):                  # still on s_kicker_gun
        super().collected()
        self.play_sound("gun_explosion_sfx")
```

## Multiballs, ball saves and ball holds

A mode declares its own, like its `scoring`, and each runs with it:

```python
from vukery import Mode, Multiball


class Grooveline(Mode):
    start_on = "grooveline_lit"

    multiball = Multiball(balls=2, shoot_again=10)
```

See [Multiballs](../devices/multiballs.md),
[Ball saves](../devices/ball-saves.md) and
[Ball holds](../devices/ball-holds.md). Its music is declared the same way:
see [A mode's music](../media/sound.md#a-modes-music).

## What a mode can do

| | |
|---|---|
| `self.player` | the current player: `score`, `ball`, `number`, and the modes' [player variables](#player-variables) |
| `self.score(points, source=None)` | add points, through the adjusters |
| `self.post("event_name", **args)` | post an event |
| `self.is_running("multiball")` | whether another mode is running; with several names, whether any is; with none, this one. It takes [tags](#tags) too. A mode that's stopping already isn't. A name that's neither a mode nor a tag is an error (MPF says `False`), so a misspelled one can't read as "not running" |
| `self.delay("name", seconds, callback)` | call later; cancelled if the mode stops first |
| `self.every("name", seconds, callback)` | call again and again, the first time after `seconds`, until the mode stops |
| `self.cancel_delay("name")` | cancel either |
| `self.light(lights, color="on", priority=0, fade_ms=None, flash=None, first=None, rest=None, is_exact=False)` | light a light, a group or a list until the mode stops; `"off"` keeps it dark, and `None` gives it back. `flash=0.25` flashes it, `first=3` lights the first of a group, `is_exact=True` gives back everything else it lit: see [Lights](../devices/lights.md#lighting-one-from-a-mode) |
| `self.segment_display(displays, text, priority=0, is_flashing=False)` | show text on a segment display or several until the mode stops; `None` gives it back: see [Segment displays](../devices/segment-displays.md#showing-text-from-a-mode) |
| `self.show_scene(scene, display=None, priority=0, seconds=None, will_outlast_mode=False)` / `self.remove_scene(scene)` | see [Displays and scenes](../media/scenes.md) |
| `self.publish(**values)` | values for scenes, as `{<mode name>.<key>}`: see [values from modes](../media/scenes.md#values-from-modes) |
| `self.count_from("worth", 50_000, to=5_000, seconds=30, every=0.1, step=10)` | publish a number counting from one value to another, with commas: a hurry-up's worth, a bonus counting up. Its `.value` is what it's at now (what to pay), `.finish()` jumps to the end, `.stop()` publishes no more; see [values from modes](../media/scenes.md#counting) |
| `self.play_show(show, ...)` / `self.stop_show(show)` | see [Shows](../media/shows.md) |
| `self.play_sound(name, ...)` / `self.stop_sound(name)` / `self.set_sound_volume(name, volume)` | see [Sound](../media/sound.md) |
| `self.pulse("c_knocker", pulse_ms=None, pulse_power=None)` | pulse a coil: its own pulse unless this one says, within its [limits](../devices/coils.md#limits-are-enforced) |
| `self.take_switches(handler, sharing=())` / `self.give_switches_back()` | hand the machine to something else (another program playing a game on it): every switch change goes to `handler(name, is_active)` until the mode gives them back or stops; see [Handing the machine over](handing-over.md) |
| `self.stop()` / `self.stop(after=15)` | stop the mode; with `after`, in that many seconds from now instead, replacing a stop already on its way (each hit of a hurry-up starts its clock over) |
| `self.machine` | everything else: `switches`, `coils`, `lights`, `light_groups`, `segment_displays`, `switch_groups`, `ball_devices`, `ball_saves`, `ball_holds`, `multiballs`, `drop_targets`, `ball_search`, `playfield`, `events`, `game`, `modes`, `random` ([chance](../testing/writing-specs.md#fixing-what-chance-picks)), `settings`, `variables` and `auditor` ([settings and audits](../running/settings-and-audits.md)) |
| `mode_start()` / `mode_stop()` | override to run code as the mode starts or stops (in a subclass, call `super()`). A mode's lights, segment display texts, shows, scenes and delays end with it, so `mode_stop` is for the rest |

Another mode's methods are on `self.machine.modes["score_displays"]`, for a
mode that's there to do something for the others. That isn't an import, so the
two stay apart.

## Player variables

What each player has of their own, kept from ball to ball. The mode that keeps
them says what each starts a game as, and from then on they're plain
attributes:

```python
class Ramps(Mode):
    player_vars = {"ramps": 0, "ramp_value": 5000}

    @on.switch("s_ramp")
    def ramp_made(self):
        self.player.ramps += 1
```

Each change posts `player_<name>` with `value`, `prev_value`, `change` and
`player_num`.

**A variable nobody declared is an error,** to read or to set, so a misspelled
one is found the first time it runs: `self.player.rmaps = 1` says *There's no
player variable 'rmaps': did you mean 'ramps'?* `score`, `ball` and
`extra_balls` are always there, and so is what vukery keeps itself: a
[bank's or a ladder's](groups.md) state, and the variables a
[scoring](scoring.md) table's `Award` names (from the first one awarded).
MPF's `player_vars:` section declares them too.

## Cues

A mode's `cue` says how to get the machine to where it starts. `vuk me` runs it
when the mode is [clicked in its list](../tools/dashboard.md#cueing-a-mode), and
specs run it with `game.cue("name")`. Every mode has one: by default it starts
a game (for a game mode), shoots the ball from the plunger lane, and starts the
mode. A mode that needs more first says what, with the steps a spec would take:

```python
class Grooveline(Mode):
    start_on = "grooveline_lit"

    def cue(self, cue):
        cue.mode("green_flag")                 # Green Flag's own cue first
        cue.player(grooveline_chain=4)
        cue.switch("s_target_multiball")
```

| Step | |
|---|---|
| `cue.start_game(players=1)` | a game, its first ball started, unless one's on |
| `cue.plunge()` | shoot the ball from the plunger lane, once it's there. It doesn't start a game: `cue.start_game()` does |
| `cue.switch("s_target", state=None, times=1)` | tap a switch, or set it `"active"` or `"inactive"` and leave it |
| `cue.player(ramps=3)` | set the current player's variables |
| `cue.post("event_name", **args)` | post an event |
| `cue.mode("green_flag")` | another mode's cue, unless that mode's running |
| `cue.start("green_flag")` | start a mode by itself, as its `start_on` event would |
| `cue.wait(2)` | let 2 seconds pass |

The steps run one after another, each waiting for what it needs (a game, a ball
in the plunger lane) for up to 10 seconds. A built-in mode's subclass can have
a cue too: it changes nothing in how the mode works.

### Elevated modes

Some modes come with the machine or a game: they start on an event vukery posts
at power-on or as a game and its ball start (`reset_complete`, `game_started`,
`ball_starting`, `ball_started`…), or as another such mode starts
(`mode_pit_started`, when the pit starts on `ball_starting`). Starting a game
gets them going, and the default cue does just that.

The rest are **elevated**: they start on the game's own events
(`grooveline_qualifier_hit`, `bombs_complete`), or the end of a ball or a game,
or code starts them. They make sense only with some state behind them, so the
default cue won't start one by itself: it logs that the mode needs a cue, and
`vuk me` dims it. vukery works out which modes are elevated from their
`start_on` and `tags`; there's nothing to declare.
[`vuk what smells`](../tools/smells.md) lists a game's elevated modes with no cue.

## Built-in modes

vukery ships the modes every pinball machine needs: attract and game, and
optional ones a game turns on by listing them in `modes:` (bonus, credits,
high score, match, replay and tilt). Listing anything else in `modes:` is
refused. A game changes one with a subclass, overriding its public steps:
see [Built-in modes](built-in/index.md#changing-one).

## Lifecycle

Starting and stopping post MPF's events, in this order:

```text
start:  mode_<name>_will_start → mode_will_start() → mode_<name>_starting (queue) → (active) → mode_<name>_started → mode_start()
stop:   mode_<name>_will_stop  (switch handlers and scoring end, delays cancelled, lights and segment display texts given back, shows stopped)
        → mode_<name>_stopping (queue) → mode_<name>_stopped → mode_stop() → (handlers and scenes removed)
```

Other modes' handlers of `mode_<name>_started` run before `mode_start()`, as in MPF, and can
post events the new mode hears. Set up what its handlers need in `mode_will_start()`, which runs
before anything is sent to it:

```python
class Lanes(Mode):
    def mode_will_start(self):
        self.lit = ["left_ramp"]          # ready for a mission's first event
```

A mode's own methods (`start`, `stop`, `light`, `is_running`, `events`…) are vukery's, so a
mode of the game's that defines one of them is refused as it loads, by name. It may define
`mode_will_start`, `mode_start`, `mode_stop`, `cue` and `adjust_score`, and a built-in mode's
subclass its public steps.

A mode stops on its `stop_on` events, at the end of each ball
(`will_stop_on_ball_end`), when the game ends (`is_game`), or when it calls
`self.stop()`, or after its `stop_after` or a `self.stop(after=…)`:

```python
class FlashScore(Mode):
    start_on = "s_kicker_gun_active"
    stop_after = 15                       # a hurry-up: 15 seconds…

    @on.switch("s_kicker_gun")
    def again(self):
        self.stop(after=15)               # …from the last kicker
```

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `mode:` YAML plus `code:` | a `Mode` class in `modes/<name>/mode.py` |
| `modes:` lists every mode | `modes:` lists only optional built-in modes; a game's own are found in `modes/` |
| `mode: priority: 200` | `priority = 200` |
| `start_events` / `stop_events` | `start_on` / `stop_on` |
| `event_player` | `self.post(...)` |
| `queue_relay_player` | a handler that takes `queue` and holds it ([Holding a queue event](#holding-a-queue-event)) |
| `queue_event_player` | `self.machine.events.post_queue(name, callback=...)` |
| `CustomCode` | a `Mode`, often with `is_game = False` |
