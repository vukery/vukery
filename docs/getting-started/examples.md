# Examples

The [`examples/`](https://github.com/vukery/vukery/tree/main/examples) folder holds complete games,
kept dead simple on purpose. More will be added as vukery grows.

**They're meant to be copied.** Browse them on GitHub and copy whatever you
like: a mode, a config section, a spec. Or start a game from a whole
example:

```console
git clone --depth 1 https://github.com/vukery/vukery.git
cp -r vukery/examples/basic my_game
```

| Example | Displays | Shows |
|---|---|---|
| [`basic`](https://github.com/vukery/vukery/tree/main/examples/basic) | none | the game engine, modes, scoring tables, priority and blocking, tests |
| [`comets`](https://github.com/vukery/vukery/tree/main/examples/comets) | none | a whole table to play in `vuk me` with balls: its own art and maps, a ramp a level up, painted slingshots, pops, targets, drop targets, rollovers and a gate; a multiball, a ladder and a timed mode |
| [`display`](https://github.com/vukery/vukery/tree/main/examples/display) | one | scenes with live values, an image, an entrance and a blink; a sound; a hurry-up counting down over a shader; lightning drawn with shapes; a switch group's scoring |
| [`dual_display`](https://github.com/vukery/vukery/tree/main/examples/dual_display) | two | a media controller per display, scenes per display, a move and a fade |
| [`lanes`](https://github.com/vukery/vukery/tree/main/examples/lanes) | none | switch and light groups, a bank with lane change, a ladder, each kept per player |
| [`reference`](https://github.com/vukery/vukery/tree/main/examples/reference) | one | every config setting vukery supports, with its default and choices: the [configuration reference](../reference/config.md) |

## `examples/basic`

[Browse it on GitHub](https://github.com/vukery/vukery/tree/main/examples/basic)

The smallest complete vukery game, with no display or sound:

- a trough with three balls;
- a start button;
- two flippers and two slingshots;
- one target;
- a `base` mode that scores 1000 for the target and 10 for each slingshot,
  and lights Frenzy on every third target;
- a `frenzy` mode (higher priority, 10 seconds) that shows priority and
  scoring blocks. Its target scores 5000 *instead of* Base's 1000, and its
  slingshots score 100 *as well as* Base's 10.

Its specs cover:
- attract;
- starting a game, and refusing to start unless every ball is home;
- scoring, draining and game over;
- Frenzy's blocking, timing and ending with the ball;
- two players taking turns.

The config, modes and specs are commented, as a starting point for your own
game.

```console
cd examples/basic
uv run vuk me          # click s_start, then s_target, s_left_sling…
uv run vuk you         # the specs
```

The files:

| File | What's in it |
|---|---|
| [`config/machine.yaml`](https://github.com/vukery/vukery/blob/main/examples/basic/config/machine.yaml) | switches, coils, a light, the trough, flippers, slingshots, `game:` and `modes:` |
| [`config/dashboard.yaml`](https://github.com/vukery/vukery/blob/main/examples/basic/config/dashboard.yaml) | `vuk me`'s pane sizes and playfield positions |
| [`config/environments/development.yaml`](https://github.com/vukery/vukery/blob/main/examples/basic/config/environments/development.yaml) | logging for development |
| [`modes/base/mode.py`](https://github.com/vukery/vukery/blob/main/examples/basic/modes/base/mode.py) | the scoring table, and lighting Frenzy |
| [`modes/frenzy/mode.py`](https://github.com/vukery/vukery/blob/main/examples/basic/modes/frenzy/mode.py) | priority, `Score(will_block=True)`, a timed mode, a light |
| [`tests/test_basic.py`](https://github.com/vukery/vukery/blob/main/examples/basic/tests/test_basic.py) | the specs |

## `examples/comets`

[Browse it on GitHub](https://github.com/vukery/vukery/tree/main/examples/comets)

Comet Chasers: a whole table, with [balls on the playfield](../tools/table.md) in `vuk me`.
Plunge, flip with left and right shift, and nudge with the arrow keys. Its rules:

- the three top lanes score 10,000 together, and the flipper buttons move the lit ones;
- knocking down the three meteors (drop targets) lights the comet and opens the scope's
  shutter, and the scope then starts **Comet Storm**, a two-ball multiball: every ramp and the
  star target are jackpots, and the meteors down again add a ball. The comet is a
  [state machine](../modes/groups.md#state-machines): dark, lit, then storming;
- each ramp up the observatory lights an arrow; with all three lit, the next starts **Super
  Spinner**: 20 seconds of the spinner scoring 1,000 a spin.

Its table is drawn by one script, `scripts/draw_table.py`, from one set of places, so the art
and the maps always line up. Its map uses every paint: blue slingshots and pop bumpers, a
yellow star target, magenta meteors, cyan rollovers in the top lanes, a green-and-red gate at
the top of the shooter lane, and the scope's shutter in red, a gate its coil opens.

Its specs play each rule with switches, and its table with balls: a plunge round the top, a
ramp up and over, a meteor knocked down, the scope catching a ball and kicking it out, the
gate, and a ball drained from anywhere.

```console
cd examples/comets
uv run vuk me          # enter plunges; F2 shows the maps, F3 edits the table, F4 hides the plastics
uv run vuk you
uv run python scripts/draw_table.py   # draw its pictures and maps again
```

| File | What's in it |
|---|---|
| [`config/machine.yaml`](https://github.com/vukery/vukery/blob/main/examples/comets/config/machine.yaml) | the machine: drop targets and their bank, autofire coils, a saucer, a shooter lane |
| [`config/environments/development.yaml`](https://github.com/vukery/vukery/blob/main/examples/comets/config/environments/development.yaml) | the `table:` section: levels, portals, flippers, devices |
| [`modes/`](https://github.com/vukery/vukery/tree/main/examples/comets/modes) | one small mode for each rule: `Multiball` with add-a-ball, `Ladder`, `Bank`, `stop_after`, a state machine |
| [`tests/test_the_table.py`](https://github.com/vukery/vukery/blob/main/examples/comets/tests/test_the_table.py) | specs that play the table with balls |

## `examples/display`

[Browse it on GitHub](https://github.com/vukery/vukery/tree/main/examples/display)

`examples/basic` plus one 800×480 display, drawn by the pyglet media
controller:

- a `start_screen` mode shows "PRESS START" between games;
- the `base` mode shows the score, player and ball during a game, and scores
  both slingshots by their switch group;
- the `hurry_up` mode, lit by the left sling, counts its worth down on the
  display (`count_from`) until the target collects it, over rays drawn by a
  shader (`assets/shaders/rays.frag`);
- the `storm` mode, lit by the right sling, strikes lightning over the score:
  forked bolts of glowing lines, each appearing, flickering and fading.

Its specs check what's on screen from game start to game over, including
two players taking turns, the hurry-up counting down, and the storm's lightning.

```console
cd examples/display
uv run vuk me          # the display gets its own pane on the dashboard
uv run vuk you
```

| File | What's in it |
|---|---|
| [`config/machine.yaml`](https://github.com/vukery/vukery/blob/main/examples/display/config/machine.yaml) | `examples/basic`'s machine, plus `displays:` and a `slingshots` switch group |
| [`modes/start_screen/mode.py`](https://github.com/vukery/vukery/blob/main/examples/display/modes/start_screen/mode.py), [`scenes.py`](https://github.com/vukery/vukery/blob/main/examples/display/modes/start_screen/scenes.py) | the scene shown between games, over a picture (`assets/images/stars.png`) |
| [`modes/base/mode.py`](https://github.com/vukery/vukery/blob/main/examples/display/modes/base/mode.py), [`scenes.py`](https://github.com/vukery/vukery/blob/main/examples/display/modes/base/scenes.py) | the mode and its scoring table; its score scene in a file next to it |
| [`modes/hurry_up/mode.py`](https://github.com/vukery/vukery/blob/main/examples/display/modes/hurry_up/mode.py), [`scenes.py`](https://github.com/vukery/vukery/blob/main/examples/display/modes/hurry_up/scenes.py) | a hurry-up: its worth counting down, published for its scene, over a shader |
| [`assets/shaders/rays.frag`](https://github.com/vukery/vukery/blob/main/examples/display/assets/shaders/rays.frag) | the hurry-up's turning rays, in GLSL as Shadertoy writes it |
| [`modes/storm/mode.py`](https://github.com/vukery/vukery/blob/main/examples/display/modes/storm/mode.py), [`scenes.py`](https://github.com/vukery/vukery/blob/main/examples/display/modes/storm/scenes.py) | lightning, drawn: zigzag lines that glow, timed with `.appears()` |
| [`tests/test_display.py`](https://github.com/vukery/vukery/blob/main/examples/display/tests/test_display.py) | the specs |

## `examples/dual_display`

[Browse it on GitHub](https://github.com/vukery/vukery/tree/main/examples/dual_display)

`examples/basic` with two displays: an 800×480 main screen and a 480×272
apron screen. `vuk us` opens two full-screen windows, one media controller
process each; `vuk me` shows each in its own pane.

| Display | Between games | During a game |
|---|---|---|
| `main` | the title | the score |
| `apron` | "PRESS START" | the player and ball |

Each mode shows its scenes on specific displays:

```python
def mode_start(self):
    self.show_scene(score, display="main")
    self.show_scene(ball_info, display="apron")
```

Its specs check that a media controller loads for each display and what
each display shows, from the title screen through a two-player game and back.

```console
cd examples/dual_display
uv run vuk me
uv run vuk you
```

## `examples/lanes`

[Browse it on GitHub](https://github.com/vukery/vukery/tree/main/examples/lanes)

Three rollover lanes at the top, each with a light, and a bonus multiplier
ladder (2X to 5X):

- rolling through a lane lights it, and the flipper buttons move the lit
  lanes left and right (lane change);
- all three lit scores 5000, starts them over, and lights the next bonus X;
- each player keeps their own lanes and bonus X from ball to ball.

Its specs cover the bank, lane change, completing it, two players, the
ladder and the switch group.

```console
cd examples/lanes
uv run vuk me          # press a, b and c for the lanes, z and / for lane change
uv run vuk you
```

| File | What's in it |
|---|---|
| [`config/machine.yaml`](https://github.com/vukery/vukery/blob/main/examples/lanes/config/machine.yaml) | `switch_groups:` and `light_groups:` |
| [`modes/base/mode.py`](https://github.com/vukery/vukery/blob/main/examples/lanes/modes/base/mode.py) | a `Bank`, a `Ladder`, `@on.switch` on a group |
| [`tests/test_lanes.py`](https://github.com/vukery/vukery/blob/main/examples/lanes/tests/test_lanes.py) | the specs, with the light matchers |

## `examples/reference`

[Browse it on GitHub](https://github.com/vukery/vukery/tree/main/examples/reference)

A machine whose config uses every setting vukery supports, each with its
default and choices in a comment. It's what the
[configuration reference](../reference/config.md) shows. Its specs
check that every setting vukery lists is in it, that every fixed choice is
named, and that the machine starts and plays a game with it. Its game side
is a single scoring mode; learn that from the examples above.
