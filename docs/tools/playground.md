# Designing the table (vuk playground)

`vuk playground` opens a game's table design (`assets/table/design.yaml`, whose format is on
[Balls on the playfield](table.md#drawing-the-maps-from-a-design-vuk-out)) in vukery-pg, an
editor that draws the table in 3D over the playfield picture. You add and shape its walls,
slingshots, posts, pop bumpers, targets, gates and ramps; place the game's flippers, ball start
and drain; plunge a ball and flip to try it; and save, which draws the maps `vuk me` plays on.

vukery-pg is a package of its own, [on GitHub](https://github.com/vukery/vukery-pg). Install it
into the game, and `vuk playground` finds it. Without it, `vuk playground` says how to get it.

```console
uv add --dev "vukery-pg @ git+https://github.com/vukery/vukery-pg@main"
uv run vuk playground
```

The editor is young, and its controls still change. To get the latest:
`uv sync --upgrade-package vukery-pg`.

## The window

- **Down the left, the palette:** the tools, then the parts, then the game's flipper, ball
  start and drain, then **ⓘ**. Hover a button for its name and key. The chosen one is lit
  orange.
- **Along the top, how to use what's chosen:** one line for the tool, or for the part being
  added.
- **Down the right, the views:** Front, Player (low, the player's eye), Top, Left, Right and
  Back. The one the camera is at is lit, until the camera moves. Under them, **Plunge** and
  **Stop**.
- **Along the bottom, the status:** what's picked, whether it's saved, and what just happened.
- **ⓘ, or I,** opens a panel with the keys, the camera and saving. Click anywhere, or press Esc,
  to close it.

## Tools

| Tool | Key | What it does |
|---|---|---|
| Move | M | Drag a part to move it. Pick a wall, slingshot, ramp or gate, then drag one of its points to move just that point. |
| Rotate | R | Drag a part round its middle, 5° at a time while snapping. |
| Scale | S | Drag away from a part's middle to grow it, toward it to shrink it. |
| Smooth corners | O | Click, or brush, over a sharp corner of a wall to round it, 0.03 widths round. Again to round it more. |
| Erase | E | Click a wall between two of its points: that stretch goes, and only that. |
| Rubber | U | Click a wall or a post to put a rubber on it, or again to take it off. |

### Smoothing

Smoothing rounds a corner, where two straight sides meet, into an arc. Choose **O**, then click
right on the corner, or drag over several. It works on:

- a **solid wall's** corners (one you closed, or placed with the wall button's click);
- a **drawn wall's** bends, and a **ramp's** bends (not their ends).

A corner that's already round, or nearly straight, is left alone. A slingshot doesn't need it:
its rubber already wraps round its posts.

### Erasing

Choose **E**, and the stretch of wall under the mouse, between two of its points, is lit. Click,
and that stretch goes, and only it: one stretch a click. Undo puts it back.

- **An open wall** is left in two pieces, or one if the stretch was at an end. The first keeps
  the wall's name; the other gets the next free one (`walls_2`…).
- **A closed wall** (one you closed, or placed) opens where it's clicked, and becomes a line
  round where its outline was, 0.012 thick.
- **A wall drawn as an outline round its line** (as older designs have them) is its line again,
  as thick as it was, and loses the stretch clicked.
- A slingshot is never erased.

### Rubbers

A wall or a post with a rubber on it is drawn dark, and `vuk out` paints it navy (0, 0, 128). A
ball comes off a rubber livelier: at 0.8 of the speed it hit with, to a bare wall's 0.45. A
slingshot's or a pop bumper's kicking blue counts as rubber too.

Choose **U**, then click a wall (drawn, solid, or a rail) or a post; click again to take the
rubber off. The status line says which it is now, and the part's name says `rubber` while it's
picked. A copy keeps its rubber. In the design, it's `rubber: true`.

## Parts

| Key | Part | |
|---|---|---|
| 1 | Wall | drawn |
| 2 | Slingshot | placed |
| 3 | Pop bumper | placed |
| 4 | Target | placed |
| 5 | Drop target | placed |
| 6 | Rollover | placed |
| 7 | Spinner | placed |
| 8 | Gate | placed |
| 9 | Ramp | drawn |
| 0 | Post | placed |

- **Walls and ramps are drawn.** Click to put down each point, then press **Enter** to finish.
  Delete takes back the last point; Esc throws the drawing away. A point lands on a nearby
  corner of another part, else on the grid.
  - A wall finished with Enter is a **drawn wall**: a rail 0.012 widths thick along its points.
  - Clicking a wall's first point again closes it into a **solid wall**: its points are its
    outline, filled.
- **The others are placed.** They follow the mouse, and a click puts them down.
- **A slingshot** stands on three posts, ¾" across (0.0185 widths' radius), its rubber wrapped
  round them. Its points are the posts' middles: drag one to move that post, and the rubber
  follows. Scaling moves the posts apart and keeps them their size. Its kicking face runs from
  its first post to its last.
- **A post** is bare metal, ¾" across (0.0185 widths' radius). Scale it for a bigger one, and
  put a rubber on it with the Rubber tool.
- **A gate** is drawn as its map paints it. A one-way gate is green on the side a ball comes
  through from, and red on the side it can't come back through: rotate it to turn which way it
  lets a ball through. A gate shut both ways is red alone.

New parts are named for their kind (`pops_1`). Name a switch's part for its switch in the file,
so you can tell which is which.

## The game's flippers, ball start and drain

At the foot of the palette are **Flipper**, **Ball start** and **Drain**. They aren't in the
design: they're in the game's own `table:` section (see
[Balls on the playfield](table.md#table-in-configenvironmentsdevelopmentyaml)), the one
`vuk me` plays from and its F3 saves. Set them here or in `vuk me`, and they're set in both.

- **A flipper** goes where you click. It's the machine's next flipper not placed yet: left of
  the middle, it rests pointing right and down; right of it, left and down. Once they're all
  placed, it's one more that follows the machine's flipper on that side. Drag it to move it,
  turn it with Rotate and lengthen it with Scale; Delete takes it away.
- **The ball start** is the shooter lane's ball (the game's mechanical-eject device): click to
  move it there.
- **The drain** is the trough's mouth (the device tagged `trough` or `drain`): click to move
  it, and scale it to make it bigger or smaller.
- They need the game's config (`config/`). Without one, they say so.
- ⌘S saves them with the design. Undo doesn't cover them yet.

## Playing

The table can be played as `vuk me` plays it, from the design as it is now (saved or not),
with no game running: every flipper is on, and every slingshot and pop bumper kicks.

- **Space:** hold it to pull the plunger back (all the way in 0.6 seconds), and let go to
  plunge. A ball is put at the ball start first, if there's none there. **Plunge**, down the
  right, plunges all the way.
- **The game's flipper keys** flip, from its `keyboard:` config; or left and right shift, if it
  gives the flippers none.
- A ball into the drain leaves the table, and the status says "drained". Into another device's
  mouth, it says which device. A device doesn't kick its ball back out, since no game is
  running.
- **Esc** or **Stop** stops playing. Plunging with no ball on the table plays the design as it
  is then, so edits show at the next plunge.

## Editing

| Keys | |
|---|---|
| Delete | removes the picked part (drawing, takes back the last point) |
| ⌘C, ⌘X, ⌘V | copy, cut, and paste at the mouse |
| ⇧H, ⇧V | flip the picked part left for right, top for bottom |
| ⌘Z, ⇧⌘Z | undo, redo |
| G | snaps to the grid (0.005 widths), or stops |
| Esc | closes the info panel; stops playing; stops adding, and lets go of the picked part |

Ctrl stands in for ⌘ on Linux.

## The camera

- **The views** down the right, or **F** (front) and **T** (top).
- **Drag** where there's no part to orbit. **Shift-drag**, or drag with the middle button, to
  pan. **Scroll** to zoom. A trackpad needs no second button.
- **The arrows** orbit 10° at a time.

## Saving

- **⌘S** saves `assets/table/design.yaml`, and draws the maps `vuk me` plays on from it, as
  `vuk out` does: `playfield.png`, and one for each ramp's level.
- **The first save,** in a game with no design yet, keeps each map already there beside it, as
  `playfield.hand.png` (or `.hand.2.png`, if that's taken), and the status line says so.
- **P** saves, and plays the game in `vuk me` beside the editor.
- Closing with changes not saved asks again: close a second time, soon, to lose them.

It writes the design over, one line a part, so comments you add to it by hand are lost. Not
yet: heights, and the switch and coil names from your config. Plastics (`<level>_over.png`) and
the playfield's picture are still yours to make.
