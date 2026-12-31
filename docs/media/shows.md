# Shows

!!! note "What works"
    Shows drive lights, coils, events, sounds, scenes and other shows over time,
    in Python. YAML shows have lights, coils and events.

A show is a Python function marked `@show`, in `shows.py` next to the mode
it belongs to, as scenes are in `scenes.py`. It yields its steps:

```python
# modes/grand_prix/shows.py
from vukery.shows import HOLD, frames, show, step


@show
def spell_grand(color):
    """GRAND, a letter at a time, with a chime for each."""
    yield step(0.5, lights={"grand_letters": "off"})
    for letter in ("l_grand1", "l_grand2", "l_grand3", "l_grand4", "l_grand5"):
        yield step(0.2, lights={letter: color}, coils="c_chime1")
    yield step(HOLD)
```

The mode plays it, with what it takes, and stops it by its function:

```python
from .shows import spell_grand


class GrandPrix(Mode):
    def mode_start(self):
        self.play_show(spell_grand("00e9ff"), speed=2)

    @on.switch("s_hole")
    def hole(self):
        self.stop_show(spell_grand)
```

A show that takes nothing doesn't need the call: `self.play_show(sweep)`.

### A step

`step(seconds=1.0, lights=None, coils=(), events=(), fade=0, sounds=(), scenes=(), shows=())`:

| | |
|---|---|
| `seconds` | how long until the next step. `HOLD` lasts until the show is stopped |
| `lights` | each light's (or light group's) color: `{"l_match": "ffcc00"}`, or `"on"` or `"off"`, or `"stop"` to let it go (MPF's), so what's under the show shows again |
| `fade` | seconds its lights take to get there |
| `coils` | one to pulse, several, or each with how many ms: `{"c_shaker": 60}`. `"enable"` and `"disable"` work too. Coils keep their limits: a show can't pulse longer than the coil allows |
| `events` | an event or several, posted as the step runs |
| `sounds` | a sound or several, played as the step runs. Each plays out, as a coil's pulse does |
| `scenes` | one of the mode's scenes, or several: up until a later step shows its own, or the show stops |
| `shows` | another show, or several, played until this one stops: a `@show` function, called if it takes something (`flash("l_jackpot", RED)`) |

### Sounds, scenes and other shows

One show can say everything a moment does: its lights, its sound, its scene, and the shows
playing under it. A mode, or a part with a `show` (a [shot](../modes/shots.md), a
[ball save](../devices/ball-saves.md), a [carousel](../modes/carousels.md), a
[mystery](../modes/mystery.md) and its prizes), then plays just that.

```python
# modes/jackpot/shows.py
from vukery.shows import HOLD, flash, show, step

from .scenes import jackpot


@show
def jackpot_lit():
    yield step(1, sounds="jackpot_lit", scenes=jackpot, shows=flash("l_jackpot", "ffcc00"))
    yield step(HOLD)              # the scene and the flashing last until it's stopped
```

A scene in a show is one the mode has in its `scenes`, as for `show_scene`: vukery stops with a
message naming the mode if it isn't. A step's scenes stay up through the steps after it until
one shows scenes of its own, which take their place, as MPF's slides in a show do: so a
slideshow is a step for each scene, and a scene under a light show is shown once, in the first
step. The scenes and shows a show starts end with it: when it's stopped, replaced by another
under its key, or its mode stops.

```python
@show
def attract_slides():
    yield step(5, scenes=stand_by)
    yield step(5, scenes=high_scores)             # in stand_by's place
    yield step(5, scenes=last_game)
```

### Frames: a grid over lights

A picture is often clearer than a loop. `frames` makes the steps from a
grid: a row for each moment, and a column for each light.

```python
@show
def lane_sweep():
    return frames(
        """
        R.........
        RR........
        RRO.......
        RROO......
        """,
        lights="hole_score_lanes",      # a light group, a light, or a list of them
        every=0.15,
        colors={"R": "ff0000", "O": "ff8000"},
    )
```

| In a row | Means |
|---|---|
| a letter | on, in that letter's color from `colors` |
| `.` | off |
| `-` | leave this light alone |
| a space | nothing: use spaces to line columns up |

Columns follow the order of the lights, and a light group stands for its
lights in the group's order. To hold a frame longer, repeat the row.

### For everyday use

| | |
|---|---|
| `flash(lights, color="on", every=0.25)` | on, then off, over and over |
| `lit(lights, color="on")` | on while it plays |
| `unlit(lights)` | off, over whatever is below it |
| `sound(name)` | a sound, once, as it starts: a part's `show` that's only a sound |

```python
from vukery.shows import flash

self.play_show(flash("l_multiball"))
self.play_show(flash("shoot_again", "ff8000", every=0.1), key="hurry")   # a key, for a second one
```

## Playing a show

`self.play_show(show, ...)` takes MPF's `show_player` options:

| Option | Default | |
|---|---|---|
| `priority` | `0` | added to the mode's priority |
| `speed` | `1.0` | `2` plays twice as fast |
| `loops` | `-1` | how many times to repeat; `-1` forever, `0` plays once |
| `start_step` | `1` | where to start; negative counts from the end |
| `tokens` | none | values for a YAML show's [tokens](#tokens) (MPF's `show_tokens`) |
| `key` | the show's name | playing again under the same key replaces the running show |
| `will_outlast_mode` | `False` | `True` plays it to its end even if the mode stops first. It needs an end: `loops` from 0 up, and no step that holds |
| `events_when_played`, `events_when_stopped`, `events_when_looped`, `events_when_completed` | none | events to post |

It returns the running show: `stop()`, `pause()`, `resume()` and
`advance()`. `self.stop_show(lane_sweep)` stops one of the mode's shows
(`self.stop_show("hurry")` if you gave it a `key`), and `self.stop_show()`
stops them all.

**A show only borrows its lights.** Each light keeps a stack of colors by
priority, as in MPF. A show puts its colors on that stack under its own
key, so:
- a higher-priority show covers a lower one, and the lower one shows again
  when it stops;
- when a show stops, its lights go back to whatever was there before;
- **a mode's shows stop when the mode stops,** but for one played with
  `will_outlast_mode=True`.

## Light groups

Shows (and modes) work on **light groups**: ordered lists of lights in
`lights.yaml`.

```yaml
light_groups:
  hole_score_lanes: l_lane_1, l_lane_2, l_lane_3   # or a list
```

A group does what a light does: `self.machine.light_groups["hole_score_lanes"].color("ff0000")`.
Switch groups, and banks and ladders that light a group's lights for each
player, are in [Groups, banks and ladders](../modes/groups.md).

## Checked as the machine starts

vukery checks every show a mode uses when the machine starts (one that takes
arguments, as it's played), and stops with a clear message for:
- a light, group or coil that doesn't exist;
- a frame row with the wrong number of columns, or a letter with no color;
- a time it can't read;
- a section a YAML show doesn't support (`sounds:`, `slides:`, `widgets:`,
  `shows:`): that's a show in Python.

## MPF's YAML shows

**Moving a game from MPF, convert each YAML show to an `@show`.** A `.yaml` file
in a mode's folder still plays, so an MPF game's shows work while you move it,
and only for that: a vukery game never has new YAML shows, and
[`vuk what smells`](../tools/smells.md) names every one left. The chimes below,
converted (each step lasts until the next one's `time`):

```python
# modes/match/shows.py
@show
def match_chimes():
    yield step(0.25, coils="c_chime1")
    yield step(0.4, coils="c_chime3", lights={"l_match": "ffcc00"}, fade=0.2)
    yield step(0, events="match_chimed")
```

A light a step doesn't name keeps the color an earlier step gave it, until the
show stops. MPF's `stop` lets it go sooner, so what's under the show shows again:
`lights={"l_match": "stop"}` (in YAML, `l_match: stop`).

A `.yaml` file in a mode's folder is a show too, so an MPF game's shows work
while you move them to Python. `modes/flash_score/bumper_flash.yaml` is
`self.play_show("bumper_flash")` in its own mode, and
`"flash_score.bumper_flash"` in another.

```yaml
# modes/match/match_chimes.yaml
- time: 0
  coils: c_chime1
- time: +0.25s                # relative to the step before
  coils: c_chime3
  lights:
    l_match:
      color: ffcc00
      fade: 200ms
- time: +0.4s
  events: match_chimed
```

- **Timing:** `time:` is absolute, or relative with `+`; `duration:` is the
  step's length. `duration: -1` holds until the show is stopped. Times take
  `0.5`, `500ms` or `0.5s`. As in MPF, a step with neither lasts until the next
  step's `time`, and the last step 1 second; a last step that's only a `time`
  is where the show ends, not a step. In an `@show`, each `step(seconds)` says
  its own length.
- **`lights:`** takes a light or a group, and a color (`ff8800`), `on`, `off`,
  `stop` (let it go), or a mapping with `color:` and `fade:`.
- **`coils:`** takes a coil or a list (each is pulsed), or a coil with an
  `action:` (`pulse`, `enable`, `disable`). Coils keep their
  limits: a show can't pulse harder or longer than the coil allows.
- **`events:`** takes an event or a list, posted when the step runs.

### Tokens

`(name)` anywhere in a show is a **token**, filled in when the show plays.
That works in names and in values:

```yaml
# modes/base/lit.yaml
- duration: -1
  lights:
    (lights): (color)
```

```python
self.play_show("lit", tokens={"lights": "hole_score_lanes", "color": "00ff00"})
```

A token can be a whole light group. Playing a show with a token it doesn't
have is an error. In Python, a token is an argument.

MPF's `on`, `off`, `led_color`, `flash` and `flash_color` work by name, with
the tokens `lights` and `color`.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `shows/bumper_flash.yaml` | a `@show` function in `modes/<mode>/shows.py`: a show belongs to a mode |
| `show_player: event: show_name` | `self.play_show(show_name)` in a handler |
| `show_player` options | the same names on `play_show`, but `show_tokens` is `tokens` |
| `show_tokens` | the function's arguments, which can be whole light groups |
| `(light1)` … `(light5)` tokens for a list of lights | one argument naming a light group |
| a light listed in every step | a `frames` grid over a light group |
| light tags in shows | light groups |
| `light_player` | a show, or `light.color(...)` in Python |
| a show step's `sounds:`, `slides:`, `shows:` | `step(sounds=..., scenes=..., shows=...)` |
| `segment_display_player` | `self.segment_display(...)` in a mode: see [Segment displays](../devices/segment-displays.md) |
