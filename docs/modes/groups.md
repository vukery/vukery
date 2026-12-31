# Groups, banks and ladders

!!! note "What works"
    Built: switch groups, light groups, banks (with lane change and in-order
    banks) and ladders, each kept per player. Planned: ordering a group by
    where its switches and lights sit on the playfield.

Games keep lighting inserts one after another: a lane lights when the ball
rolls through it, the bonus multiplier goes up a step. vukery's groups give
those inserts an order, and banks and ladders keep track of what each player
has lit. [`examples/lanes`](../getting-started/examples.md#exampleslanes) is
a whole game built on them.

## Groups

A group is an ordered set of switches or lights that acts like one. The order
means something: top to bottom, left to right, or the order a ladder fills.

```yaml
switch_groups:
  lanes:
    - s_lane_a
    - s_lane_b
    - s_lane_c

light_groups:
  l_lanes:
    - l_lane_a
    - l_lane_b
    - l_lane_c
```

- **A switch group works wherever a switch does** in `@on.switch`. The
  method runs when any of the group's switches changes. If it takes them, it's
  told `index` (its place in the group, from 0) and `switch` (its name):

  ```python
  @on.switch("lanes")
  def lane(self, index):
      ...
  ```

  `hold=` and `state=` work as for one switch.
- **A light group** does what a light does (`color`, `on`, `off`, `remove`)
  to every light in it, and it's a show's columns. See
  [Shows](../media/shows.md#light-groups).
- **A light's tags are light groups too** (MPF's light tags): every light with
  `tags: gi` is in the group `gi`, in the order the lights are in the config, so a
  tag works wherever a light group does (`self.light("gi", "white")`, a show's
  columns). A tag can't share a name with a light or a group in `light_groups:`.
- Each name is used only once, across switches, lights and groups.

## Banks

A bank pairs a switch group with a light group of the same length: hitting a
switch lights its light, and once every light is lit, the bank is complete
(MPF's shot groups). It's declared on a mode, like its `scoring`:

```python
from vukery import Bank, Mode


class Base(Mode):
    start_on = "ball_started"

    lanes = Bank(
        "lanes",
        "l_lanes",
        rotate_left_on="s_left_flipper",
        rotate_right_on="s_right_flipper",
    )
```

| Option | Default | |
|---|---|---|
| `switches`, `lights` | required | a group's name, or a list of names |
| `color` | `white` | the lit color, or a list of them, one for each light in order (`["purple", "blue", "red", "orange"]`) |
| `is_in_order` | `False` | only the next unlit one, from the left, lights (MPF's sequences) |
| `rotate_left_on`, `rotate_right_on` | none | switches or events that shift what's lit, wrapping around (lane change) |
| `will_reset_on_complete` | `True` | start over unlit once complete |
| `is_persistent` | `True` | keep each player's (see below) |
| `name` | the attribute's | its events and its player variable |

| Event | Arguments |
|---|---|
| `<name>_hit` | `index`, `switch`, `lit` (whether this hit lit it) |
| `<name>_lit` | `index` |
| `<name>_complete` | |

From code: `self.lanes.light(index)` lights one as if it was hit (without
`_hit`), `self.lanes.rotate(steps)`, `self.lanes.reset()`, and
`self.lanes.pattern` (`"x.x"`) and `self.lanes.is_complete` to read it.
A scoring table can score its events: `scoring = {"lanes_complete": 5000}`.

## Ladders

A ladder counts steps on a light group, a light a step: bonus X, a mystery
ladder, a countdown. By default it lights them from the bottom up.

```python
from vukery import Ladder, Mode, on


class Base(Mode):
    bonus_x = Ladder("l_bonus_x", color="orange")   # bottom step first

    @on.event("lanes_complete")
    def raise_bonus_x(self):
        self.bonus_x.advance()
```

- `advance(steps=1)` takes the next steps, posting `<name>_advanced`
  (`step`, from 1, and `left`, the steps still to go) for each. The last one
  also posts `<name>_complete`. Past it, it does nothing until `reset()`.
- `step`, `left`, `is_complete` and `name_of(step)` read it.
- Options: `color`, `is_persistent`, `name`, as a bank's, and the two below.

Which way it goes, and whether a step lights or puts out, are two settings,
used together or apart:

| | lights each step (default) | puts out each step (`will_unlight=True`) |
|---|---|---|
| **up** (default) | dark, then lit from the bottom up | all lit, then out from the bottom up |
| **down** (`is_going_down=True`) | dark, then lit from the top down | all lit, then out from the top down |

```python
class Hurry(Mode):
    # five inserts, all lit as it starts, one going out from the top each tick
    fuel = Ladder("l_fuel", is_going_down=True, will_unlight=True)
```

Once complete, a ladder that lights is all lit, and one that puts out is all
dark.

## Counters

A counter is a ladder with no lights: it counts its steps, posts the same
events, and keeps each player's count, for a game to show however it likes.

```python
from vukery import Counter, Mode


class Base(Mode):
    bombs = Counter(5)                        # or a name for each step:
    letters = Counter(["B", "O", "M", "B", "S"])
```

## Step names, and a game's own look

`steps` names each step (`Counter` takes the names in place of a number, a
`Ladder` as `steps=`, one per light). `<name>_advanced` then says the step's
`step_name` too, and `counter.name_of(step)` reads it.

How a counter or ladder shows its progress is the game's: subclass it, and
override what it needs.

- `shown(counter)` runs after each change, and as it starts: a slide, a sound.
  `counter.step`, `counter.left` and `counter.name_of(step)` say how far it's got.
- A ladder's `color_of(step, name, ladder)` is the color a lit step shows in
  (`color` unless it says otherwise).

```python
TIERS = {"small": "green", "big": "pink", "huge": "yellow", "jackpot": "orange"}


class MissileLane(Ladder):
    def color_of(self, step, name, ladder):
        return TIERS[name]

    def shown(self, counter):
        counter.mode.show_progress(counter.step)      # the game's own slide


class Missile(Mode):
    lane = MissileLane(
        "l_missile_lane",
        steps=["small"] * 3 + ["big"] * 3 + ["huge"] * 3 + ["jackpot"],
    )
```

## State machines

vukery has no state machine of its own: what one does is built from parts.

**States in a line** (a meter, levels to climb) are a `Ladder`, or a `Counter` shown its own way.
Each step is a state, kept for the player, with its lights; `reset()` starts it over. Fallout's
radiation meter, ten states each lighting one more insert, is one line:

```python
class Base(Mode):
    rads = Ladder("l_rads", color="red")      # rads1 … rads10, kept ball to ball

    @on.event("rad_spins_complete")
    def irradiate(self):
        self.rads.advance()
```

**States that branch** are a player variable holding the state, `match` in the handlers that
move it, and one method that shows each state (a keyed show replaces the one before). Comet
Chasers' comet is one, with its specs
([`modes/meteors/mode.py`](https://github.com/vukery/vukery/blob/main/examples/comets/modes/meteors/mode.py));
timers, combos, spinners and MPF's other logic blocks are on [Rules from parts](rules.md).

```python
from .shows import CHARGING, READY, SPENT

SHOWN = {"charging": CHARGING, "ready": READY, "spent": SPENT}


class Cannon(Mode):
    player_vars = {"cannon": "charging"}

    def mode_start(self):
        self.shown()                                  # each ball: the player's state

    @on.switch("s_cannon_target")
    def target(self):
        match self.player.cannon:
            case "charging":
                self.go("ready")
            case "spent":
                self.go("charging")

    @on.switch("s_cannon_hole")
    def hole(self):
        if self.player.cannon == "ready":
            self.go("spent")

    def go(self, state):
        self.player.cannon = state
        self.shown()
        self.post(f"cannon_{state}_started")

    def shown(self):
        self.play_show(SHOWN[self.player.cannon], key="cannon")
```

## Each player keeps their own

A bank's or ladder's state is the player variable named after it, there from
the player's first ball: `player.lanes` is `"x.x"` (`"..."` before any is lit),
and `player.bonus_x` is the step (`0` before the first). So a half-lit
bank comes back on that player's next ball, and a scene can show it
(`{player.bonus_x}`). With `is_persistent=False`, it starts over every time the
mode starts. A counter's or ladder's variable is its count: whatever sets it (a
spec, a cue: `cue.player(bonus_x=4)`) moves it there, lights and all.

While the mode runs, the lit lights show at its priority. Unlit lights show
whatever is under them, a show or off. When the mode stops, it gives its
lights back.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| switch tags and `sw_<tag>` events | `switch_groups:` and `@on.switch("<group>")`, with `index` |
| `shot_groups:` and `shot_profiles:` (lit or unlit) | a `Bank` |
| `rotate_left_events`, `rotate_right_events` | `rotate_left_on`, `rotate_right_on` |
| `<shot_group>_complete` | `<bank>_complete` |
| `sequences:`, `sequence_shots:` | `Bank(..., is_in_order=True)` |
| a `counter` with `light_player` and show tokens | a `Ladder` |
| a `counter` with no lights | a `Counter` |
| a counter's `direction: down` | its `left`, and a `Ladder`'s `will_unlight=True` to show it |
| shot state saved per player (`persist_enable`) | the bank's player variable (`is_persistent=True`) |
| `state_machines:` in a line | a `Ladder`, or a `Counter` |
| `state_machines:` that branch, `persist_state`, `show_when_active` | a player variable, `match`, and a keyed `play_show` ([State machines](#state-machines)) |

### Counters and ladders

A `Counter` or `Ladder` does what MPF's `counters:` logic block does, often with
`light_player` and show tokens beside it, differently in these ways:

| MPF | vukery | Why |
|---|---|---|
| `counters:` in a mode's config, its `count_events` | a `Counter` or `Ladder` on the mode, and `advance()` from the code that counts | the rule that counts is Python already (`@on.switch`), so it says `advance()` where it decides; a counter doesn't need its own list of events |
| `count_complete_value`, `starting_count`, `count_interval` | `steps` (how many, or their names), from 0, `advance(steps)` | it always counts steps from none; where it starts and by how much is the caller's |
| `direction: down` | `left`, in its events and on it; a ladder's `will_unlight` and `is_going_down` | the count is one number either way, the steps taken. Which way it's shown is the display's: a countdown says `left`, lights going out are `will_unlight` |
| `control_events` (add, subtract, set) | set its player variable | the variable is the count, so setting it (from a spec, a cue or a rule) moves it, lights and all |
| `multiple_hit_window` | (none) | not needed yet: a switch's debounce, or the rule, does it |
| `logicblock_<name>_hit` (`count`, `remaining`, `hits`), `logicblock_<name>_complete` | `<name>_advanced` (`step`, `left`, `step_name`), `<name>_complete` | named like a bank's events, by the counter's own name; `step_name` for named steps |
| `reset_on_complete: true`, `disable_on_complete: true` | it stays complete until `reset()` | a full ladder (bonus X, a chain) stays lit until the rule empties it; starting over is a rule too |
| `persist_state` (`false`), saved as `<name>_state` | `is_persistent=True`, the count in `player.<name>` | most progress is the player's, ball to ball, and a scene or spec reads it there |
| `enable_events`, `disable_events`, `start_enabled` | it runs with its mode | as every part on a mode |
| `light_player` and show tokens for the lights | a `Ladder` lights them, in `color`, or a subclass's `color_of` | one place for the count and its lights; a game's own look is a subclass, not a show per step |
