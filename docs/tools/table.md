# Balls on the playfield

In `vuk me`, balls roll on your playfield picture. The flippers flip them, they bounce off the
walls, they hit the switches they roll over, and they drain into the trough. You play a
whole game with the flipper keys, without clicking a switch.

![Comet Chasers' playfield in vuk me, a ball between the pop bumpers and one on the ramp over it](../images/table/playing.webp){ width="300" }

*Comet Chasers (`examples/comets`): a ball between the pop bumpers, and one on the
observatory ramp, a level up, over the playfield.*

It isn't a pinball simulator. It's there so you can try a rule by playing it. The balls are
2D, rolling on a slope, with flippers that hit like flippers. Plastics and ramps give the
illusion of depth.

It's only there on the simulated platforms. Watching a real machine with `vuk me --from`
shows no balls, since the machine has its own.

## Playing

| | |
|---|---|
| Flippers | the flipper keys from your `keyboard:` section, or left and right shift if it gives the flipper buttons (tagged `left_flipper` and `right_flipper`) none; they flip while the game has them on |
| Drag a ball | anywhere on the playfield; it's thrown at the speed you let go |
| Shift-click | a new ball, there |
| Enter, held | pulls the plunger back: the longer, the harder the shot |
| ← → ↑ | nudge the table; two nudges within a second swing the tilt bob |
| F2 | each level's map over the picture in turn, its walls in red, then none; with each device's mouth (blue) and portal (violet) as a ring |
| F4 | hides the plastics, or shows them again: to line a mouth or a flipper up with the picture under them |
| F5 | each level's map as you painted it, half see-through over the picture, in turn, then none: the switches are drawn over it, to drag each one onto its paint (F2 and F5 swap on the level that's showing) |
| F3 | editing the table (below) |

A click with no ball near it still taps a switch, as before.

When a device ejects to the playfield, its ball comes out where its switch is placed, going down
the table, unless its `eject:` aims it. A shooter lane's ball (a mechanical eject) waits in the lane for the plunger.

![F2: the map's walls in red and its paint in colour over the playfield](../images/table/f2.webp){ width="240" }
![F5: the map as it's painted, half see-through, the switches over it](../images/table/f5.webp){ width="240" }

*F2 (left): the walls in red, the paint in its colours, and the mouths and portals as rings.
F5 (right): the map as it's painted, half see-through, with the switches drawn over it, to
drag each onto its paint.*

## Making a table

A table is a **map** for each level, in `assets/table/`. It's a black and white picture of the
whole playfield: white rolls, black is a wall. It's the same shape as your playfield picture
(1:2), and covers the same area. vukery reads it at 400 pixels across, and any size it scales
is fine.

![Comet Chasers' playfield art beside its map](../images/table/painted.webp){ width="480" }

*Comet Chasers' art, and its map: black walls, blue slingshots and pop bumpers, a yellow star
target, magenta meteors (drop targets), cyan rollovers in the top lanes, the scope's spinner
in green alone, a one-way gate at
the top of the shooter lane, through from green to red, and the scope's shutter in red alone,
which its coil opens while the comet's lit. `examples/comets/scripts/draw_table.py`
draws both.*

```
assets/table/playfield.png        the map: white rolls, black is a wall
assets/table/playfield_over.png   the plastics, see-through elsewhere, drawn over the ball
assets/table/ramp.png             a level up, if the game has one
assets/table/ramp_over.png
```

- **One-way gates** are painted in the map as a stripe of pure green beside pure red, a few
  pixels of each: a ball comes through from the green side, and from the red side the gate's
  a wall it bounces off. Paint them at any angle, across the opening they close; the stripe
  rolls, like white. F2 shows them in their colours, over the walls in red.

  A stripe of red alone is a gate shut both ways. A gate the game opens with a coil (a loop
  gate, a diverter) is painted as it is while shut, and the section's `gates:` names its coil
  and a place near it. While the coil's on, the gate lets a ball through both ways.
- **Switches** are painted too, and a ball on each patch of paint hits the switch placed nearest it.
  Blue and yellow are walls; magenta, cyan and green alone roll:
  - **blue** (0, 0, 255) is a rubber that kicks: a slingshot's kicking face, or a pop bumper.
    It belongs to the nearest slingshot or pop bumper (an autofire coil's switch), and a ball
    against it is kicked straight off it. A ball against a slingshot's black sides hits
    nothing.
  - **yellow** (255, 255, 0) is a target: a stand-up target, as wide and at whatever angle it's
    painted, or a bank of them side by side. It belongs to the nearest other switch, and a ball
    bounces off it as off any wall.
  - **magenta** (255, 0, 255) is a drop target, as wide and at whatever angle it's painted: a
    wall while it's up, floor once it's down. It belongs to the drop target whose switch is
    placed nearest; a ball knocks it down, and its reset and knockdown coils raise and drop it.
    A drop target with no magenta keeps the `angle` and `width` its section gives it. Its face
    is the front of the paint, on the side with the more floor, so paint it where the target
    stands and the wall behind it black.
  - **cyan** (0, 255, 255) is a rollover: floor, and a ball rolling over it hits the nearest
    other switch. Paint a lane's, an inlane's or a star rollover's patch where its wire is.
  - **green alone** (0, 255, 0), with no red touching it, is a spinner: floor, painted as its
    blade lies across the lane. It belongs to the nearest other switch, and a ball going
    through spins it as fast as it crosses the blade (a glancing ball, slower), slowing to a
    stop: its switch goes active once a spin, each a little later than the last. A hard shot spins
    it twenty-five times or so, a soft one once or twice, and a ball rolling back down spins it
    again. Green beside red is still a one-way gate.

  Those are every colour with each channel all on or all off: black, white, red, green, blue,
  yellow, magenta and cyan. One more is a wall: **navy** (0, 0, 128) is a rubber that doesn't
  kick, a post or a wall with a rubber on it. A ball comes off navy, and off blue, livelier than
  off black: at 0.8 of its speed into it, to black's 0.45. Anything else in between is a soft
  edge: a wall if it's dark, floor if it's light.

  Paint at full opacity, a few pixels thick. F2 shows them in their colours.
- **Levels** are the heights a ball rolls on: the playfield, then a ramp, a habitrail or an
  upper playfield, each with its own walls. A ball going under a plastic doesn't change level.
  The plastic is just drawn over it.
- **Plastics** (`<level>_over.png`) are drawn over that level's balls and under the next
  level's. A ball rolls under a plastic and is hidden behind it. Cut them out of your
  playfield photo, so they line up.
- **The sprites** for balls and flippers are vukery's own. Put a `ball.png`,
  `ball_shadow.png` or `flipper.png` in your `assets/table/` to use yours. A flipper points
  right, its pivot at the middle of its round end.

A game on vukery's own playfield picture, with no section, uses vukery's map, flippers and
drain, so every example in vukery has balls; `examples/comets` draws its own table, with a
ramp a level up.

A section that places no flippers gets vukery's two, near the bottom: drag them onto your
picture's flippers with F3, and the section's saved with them.

## Drawing the maps from a design: `vuk out`

Instead of painting each map, you can list the table's parts in `assets/table/design.yaml`,
and `vuk out` paints every level's map from them, in the colours above. It draws each map
again, over the one there, so once a game has a design, change the design, not the maps.

```console
$ vuk out
drew assets/table/playfield.png
drew assets/table/observatory.png
```

```yaml
design: 1                         # the format it's written in
outline: {edge: 0.02, arch: 0.45} # the outer wall, its top corners rounded
walls:                            # black: a polygon, 3 points or more
  left_inlane_guide: {points: [[0.08, 0.36], [0.095, 0.37], [0.095, 0.185], [0.255, 0.11]]}
  left_lane_rail: {points: [[0.05, 0.3], [0.05, 0.5], [0.1, 0.55]], width: 0.012}  # a rail
  left_rubber: {points: [[0.1, 0.6], [0.2, 0.65]], width: 0.015, rubber: true}   # navy
posts:                            # black, or navy with a rubber
  top_post: {at: [0.5, 0.75]}
  lane_post: {at: [0.4, 0.8], radius: 0.025, rubber: true}
slingshots:                       # black, its kicking face blue, from its first point to its last
  s_left_sling: {points: [[0.17, 0.32], [0.17, 0.215], [0.25, 0.175]]}
  s_right_sling: {points: [[0.73, 0.32], [0.73, 0.215], [0.65, 0.175]], posts: 0.0185}
pops:                             # blue
  s_pop_left: {at: [0.33, 0.69], radius: 0.04}
targets:                          # yellow
  s_star: {at: [0.246, 0.51], width: 0.16, depth: 0.012, angle: 0}
drop_targets:                     # magenta
  s_meteor_1: {at: [0.58, 0.47], width: 0.055, depth: 0.028}
rollovers:                        # cyan
  s_lane_1: {at: [0.33, 0.79]}
spinners:                         # green alone
  s_spinner: {at: [0.45, 0.54], width: 0.08}
gates:
  shooter_lane: {ends: [[0.87, 0.787], [0.99, 0.84]], way: 135}   # one way: green, then red
  c_shutter: {ends: [[0.405, 0.49], [0.495, 0.49]]}               # red alone: shut both ways
ramps:                            # floor on a level up, named for the ramp
  observatory: {points: [[0.16, 0.46], [0.16, 0.83], [0.7, 0.9], [0.76, 0.4]], width: 0.11}
```

Places, sizes and angles are as in the `table:` section below: places are fractions of the
playfield, sizes are in playfield widths and angles are in degrees.

- **Each part is named.** Name a switch's part for its switch (`s_pop_left`) and a gate a coil
  opens for its coil (`c_shutter`), so you can tell which is which. The table still gives each
  patch of paint to the switch placed nearest it, so place the switches on the dashboard as
  before.
- **The playfield** is floor inside its `outline`, with the walls on it. **A level up** is
  wall, with its ramps' floor on it, `width` wide along their `points`. A ramp is on the level
  named for it, unless it says `level:`. Any other part goes on a level up with `level:`.
- **A wall with `width`** is a rail: black, that wide, along its points (two or more).
- **A post** is a disc, `radius` 0.0185 (a ¾" post) unless it says.
- **A wall or a post with `rubber: true`** is painted navy: a rubber, livelier than bare.
- **A slingshot with `posts`** has its points at its posts' middles, `posts` their radius
  (0.0185 is a ¾" post on a 20¼" playfield): its rubber wraps round each post and runs
  straight between them, and its kicking face is the rubber's outside, from its first post to
  its last. Without `posts`, it's the outline its points make, corners and all.
- **Targets, drop targets, rollovers and spinners** are boxes: `width` across their front,
  `depth` front to back, their front looking `angle` (default 270: down the table). Left out,
  a drop target or target is 0.05 by 0.012, a rollover 0.024 by 0.048, and a spinner 0.08 by
  0.012.
- **A one-way gate** gives the `way` a ball goes through it: green is painted on the side it
  comes from, red on the side it goes to. A gate with no `way` is red alone, shut both ways
  until its coil (in the section's `gates:`) opens it. `thickness` defaults to 0.01.
- Walls go down first, then what's painted on them, so paint is never covered.

### Editing the design in 3D: `vuk playground`

`vuk playground` opens the design in vukery-pg, an editor that draws the table in 3D over your
playfield picture. It's a package of its own, [on GitHub](https://github.com/vukery/vukery-pg):
install it into the game, and `vuk playground` finds it. Without it, `vuk playground` says how
to get it.

```console
uv add --dev "vukery-pg @ git+https://github.com/vukery/vukery-pg@main"
uv run vuk playground
```

| | |
|---|---|
| Drag | a part, to move it; a point of the picked wall, slingshot, ramp or gate, to move just that point. It snaps to a grid, 0.025 widths apart, shown while it moves |
| The palette, or 1 to 9 | chooses a part to add: a wall, a slingshot, a pop bumper, a target, a drop target, a rollover, a spinner, a gate or a ramp. It follows the mouse over the playfield |
| Click | places the chosen part there |
| R, ⇧R | turns the picked part anticlockwise, clockwise: 15° at a time, or 1° not snapping |
| =, - | makes the picked part bigger, smaller |
| Delete | removes the picked part |
| G | snaps to the grid, or stops |
| Drag where there's no part, or right-drag | orbits the table; with shift (or the middle button), pans. A trackpad needs no second button |
| Scroll, arrows | zooms; orbits |
| F, T | looks from the front; from straight above |
| Esc | stops adding; lets go of the picked part |
| ⌘Z, ⇧⌘Z | undoes and redoes (Ctrl on Linux) |
| ⌘S | saves the design and draws its maps, as `vuk out` does |
| P | saves, and plays the game in `vuk me` |
| H | hides the help |

It writes the design over, one line a part, so comments you add to it by hand are lost. New
parts are named for their kind (`pops_1`): rename them in the file for now. Not yet: heights,
flippers and devices, and the switch and coil names from your config.

A setting `vuk out` doesn't know is an error, and it says which. The design draws only the
maps, for now: plastics (`<level>_over.png`), the playfield's picture and the `table:` section
are still yours to make.

## `table:` in `config/environments/development.yaml`

Only a simulated machine has balls on its playfield, so the section lives in the development
environment's config (`development/dashboard.yaml`, for an environment kept as a folder).
Specs in the test environment play it too. A real machine never reads it: a `table:` in
production's config is an error.

```yaml
dashboard:
  table:
    levels:                       # from the bottom up (default: just playfield)
      playfield: {slope: 6.5}     # degrees (default: 6.5)
      ramp: {slope: 6.5}
    portals:                      # where a ball goes from one level to another
      ramp_up: {at: [0.3, 0.55], to: ramp, heading: 90}
      ramp_down: {from: ramp, at: [0.3, 0.54], to: playfield, heading: 270}
      ramp_off: {from: ramp, at: [0.1, 0.85], to: playfield, out: [0.08, 0.4]}
    flippers:
      left_flipper: {pivot: [0.24, 0.215], length: 0.17, rest: -34, up: 28}
      right_flipper: {pivot: [0.72, 0.215], length: 0.17, rest: 214, up: 152}
      upper_left: {follows: left_flipper, pivot: [0.08, 0.6], length: 0.1, rest: -20, up: 30}
    devices:
      bd_trough: {mouth: [0.48, 0.04], radius: 0.06}
      bd_saucer: {eject: {angle: 300, speed: 1.0}}
    switches:
      s_target: {radius: 0.03}
      s_left_sling: {radius: 0.07, kick: 3.0}
      s_spinner: {is_spinner: true}
      s_ramp_made: {level: ramp}
      s_coin: false
    drop_targets:
      dt_left: {angle: 270, width: 0.05}
    banks:                        # drop targets with one switch for them all
      s_bombs: {targets: 5, all_down: s_bombs_down, reset_coil: c_bombs_reset}
    gates:                        # gates a coil opens: a place near the painted gate
      c_loop_gate: [0.73, 0.47]
      c_diverter: {at: [0.4, 0.8], level: ramp}
    plunger: {speed: 4.5}
    pace: 0.8                     # of real time vuk me plays the table at (default: 0.8)
    keys: {plunger: enter, nudge_left: left, nudge_right: right, nudge_up: up,
           flip_left: lshift, flip_right: rshift}
```

The balls roll and the flippers swing as they would on a real table, but `vuk me` plays it at
`pace`, 0.8 of real time by default: real pinball is too quick to follow on a screen. Specs
play it at real time.

Places are `[x, y]`: fractions of the playfield from its bottom left, as the dashboard's
positions are. Sizes are in playfield widths: the ball is 0.044 across, a little under a
1 1/16 inch ball on a 45 inch playfield (which the table's two widths long stand for). Angles are in degrees, counterclockwise from
pointing right, so 90 is up the table. A switch, flipper, device or drop target is on the
playfield unless it says `level:`.

| Part | What it does |
|---|---|
| **Flippers** | Each follows the machine's flipper by its name, or `follows:` another name, so several can flip on one button. `pivot`, `length`, `base` and `tip` (its radii), `rest` and `up` (its angles). |
| **Devices** | A ball device's **mouth** is where its first switch is placed, unless it says (`mouth`, `radius`). A ball rolling in makes its next switch active, or taps its entrance switch. One that ejects to the playfield puts the ball out at its mouth (or `eject: at`), going `angle` at `speed` (by default 270, down the table, at 1 width a second: drag its arrow with F3 to aim it). A shooter lane's ball waits for the plunger; one with an `eject_coil` (an auto-kicker) launches it too when the game ejects it, unless it says `is_auto_launch: false`. |
| **Switches** | Every switch placed on the playfield goes active as a ball rolls over it, within `radius`. Flipper buttons and the start, tilt, coin and service switches don't, and nor does one that says `false`. |
| **Slingshots and pop bumpers** | An autofire coil's switch is a rubber. Paint its kicking face blue in your map, and place the switch nearest it: a ball against the blue hits it. Without blue for it, a ball against any wall within the switch's `radius` hits it. While the game has the coil on, the ball's kicked off at `kick` widths a second, as the coil's hardware rule would, without waiting for the game. |
| **Spinners** | painted green alone, or `is_spinner: true` on a switch with no paint. A ball going through spins it, its switch going active once a spin as it slows to a stop. The faster the ball, the faster and longer it spins. |
| **Drop targets** | Where its switch is placed, a wall while it's up, its face looking `angle` (270: down the table), `width` across. A ball knocks it down, and its switch goes active. Its reset coils (its own, its bank's) raise it, and its knockdown coil drops it. Pressing its switch in vuk me drops it too. |
| **Banks with one switch** | Some older games' banks ([COMBAT](https://github.com/deathsave/combat)'s B.O.M.B.S.) have one switch for all their targets, under `banks:`. Each patch of magenta painted nearest that switch is a target, or one long patch is cut into `targets` side by side (without paint, they stand where the switch is placed, each `width` across, facing `angle`). Each target that drops makes the switch active a moment; the last makes `all_down` active, until `reset_coil` raises them. If the game's reset is an autofire coil on `all_down`, the bank rises by itself, as the coil's hardware rule would. |
| **Gates a coil opens** | The painted gate nearest the place under its coil's name in `gates:` (on its `level:`) is open both ways while the coil's on, and shut, as painted, while it's off. |
| **Portals** | A ball that comes into one on level `from` (default: playfield), going within 90 degrees of `heading` (if it has one), carries on from `out` (default: `at`) on level `to`. A ramp's entrance takes balls going up onto it. Another takes one that rolls back down, and its end puts the ball back on the playfield. |

Every level needs a map. A section naming a level with no map stops the game as it starts,
saying which.

## Editing the table

**F3** shows handles on the playfield:

![F3: handles on the flippers, the scope's eject and its shutter's gate](../images/table/f3.webp){ width="300" }

- **A flipper's pivot** (yellow): drag it to move the flipper.
- **Its tip at rest** (pink): drag it to aim the flipper at rest, and to make it longer or
  shorter.
- **Its tip up** (blue): drag it with shift held to aim the flipper up.
- **An eject's arrow** (green): drag it to aim the eject. The arrow's length is how fast the
  ball goes.
- **A gate's dot** (white), with a line to the painted gate its coil opens: drag it to the
  gate it should open. With F2 or F3 on, that gate is drawn bright while it's shut and faint
  while it's open.

The table changes as you drag, and letting go saves it to `config/environments/development.yaml`,
keeping that file's comments and other settings. On
vukery's own picture, the first save writes vukery's table out, so there's a section to edit.
Mouths, rubbers, spinners and drop targets are where their switches are placed, so you move
them by dragging the switch, as always.

## Status (0.2.x)

Works: levels, plastics, portals, any number of flippers, devices, painted rollovers, targets,
drop targets, slingshots and pop bumpers, spinners, one-way gates and gates a coil opens
(diverters, loop gates), the plunger, nudging and the tilt bob, dragging balls, and editing
flippers, ejects and gates in vuk me. Not yet: magnets, posts that rise while their coil's on,
VUKs and kickbacks.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

MPF Monitor shows the playfield and lets you click its switches, which vuk me does too. Balls
on it are vukery's own idea. It's meant for trying a rule quickly, where
[Visual Pinball](https://github.com/vpinball/vpinball) is the real simulator, as a game.
