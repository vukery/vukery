# Groups, banks and ladders

!!! note "0.2.x"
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
| `color` | `white` | the lit color |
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

A ladder is a light group lit from the bottom up, one step at a time: bonus
X, a mystery ladder.

```python
from vukery import Ladder, Mode, on


class Base(Mode):
    bonus_x = Ladder("l_bonus_x", color="orange")   # bottom step first

    @on.event("lanes_complete")
    def raise_bonus_x(self):
        self.bonus_x.advance()
```

- `advance(steps=1)` lights the next steps, posting `<name>_advanced`
  (`step`, from 1) for each. The top one also posts `<name>_complete`. Past
  the top, it does nothing until `reset()`.
- `step` and `complete` read it.
- Options: `color`, `is_persistent`, `name`, as a bank's.

## Each player keeps their own

A bank's or ladder's state is the player variable named after it:
`player.lanes` is `"x.x"`, and `player.bonus_x` is the step. So a half-lit
bank comes back on that player's next ball, and a scene can show it
(`{player.bonus_x}`). With `is_persistent=False`, it starts over every time the
mode starts.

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
| shot state saved per player (`persist_enable`) | the bank's player variable (`is_persistent=True`) |
