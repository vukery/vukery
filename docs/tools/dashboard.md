# The dashboard: `vuk me`

`vuk me` runs your game on your computer with a dashboard that shows the
whole machine, and lets you play it by clicking switches.

```console
cd my_machine
vuk me              # Esc closes the dashboard and stops the game
```

It opens as a 1280×800 window (twice that many pixels on a Retina display)
that you can resize or make full screen (F11, or [`is_full_screen`](#configdashboardyaml)),
with vukery's `v_` as its icon in the Dock or taskbar. It draws an even 60 frames a second. `vuk us` is how a machine runs:
the game and its displays full screen, with no dashboard. See
[The vuk command](cli.md).

![The dashboard: modes, switches, a backbox, a DMD and a playfield with balls on it](../images/dashboard/combat.webp)

*[COMBAT](https://github.com/deathsave/combat) mid-game: its modes by priority, the switches, its
backglass, its DMD, and its playfield with the lights lit and three balls on its table.*

![The dashboard: modes, a backbox, an apron display and a playfield](../images/dashboard/grand-prix.webp)

*[Grand Prix](https://github.com/deathsave/grand-prix) mid-race, with its own backbox and
playfield art, its apron display, and three balls in play on its table.*

## What's on it

| Pane | What it shows |
|---|---|
| **List** (left, full height, up to half the window) | **Game**: whose turn it is, the ball and every player's score. **Modes**: every mode, highest priority first, with its priority, lit while it runs; click one to [cue it](#cueing-a-mode) (dimmed: it needs a cue first). Then every **switch** (green while active), **light** (in its current color), [**segment display**](../devices/segment-displays.md) (lit while it shows something, if the game has any), **coil** (orange while held, or for a moment after a pulse) and **device** (balls in each trough; whether each flipper and autofire coil is enabled). Each section is in two columns, in large text that stays one size: scroll with the wheel or the scrollbar. |
| **Backbox** | A virtual backbox, with any switches, lights and segment displays you've placed in it |
| **One pane per display** | What each of the game's displays shows, drawn just as `vuk us` draws it, keeping the display's shape |
| **Playfield** | A virtual playfield with the switches and lights you've placed on it. A switch is a square, green while active; a light is a circle in its current color, half see-through so the artwork shows under it, with a thin black ring. A flipper is drawn raised, in orange, while its coil is on; with [balls on the playfield](table.md), the table's own flippers are drawn instead. |

The backbox and playfield are drawn on backgrounds that come with vukery,
and keep their shape: the backbox is square and the playfield twice as tall
as it's wide. The playfield pane is as wide as that shape needs at full
height, but never more than a third of the window; the backbox and displays
take whatever width is left.
Point at a switch, light or segment display on them to see its name.

**[Balls on the playfield](table.md)** roll on it, flipped by the flipper keys, when the game
has a map of its playfield, or is on vukery's own picture: plunge with enter, nudge with the
arrow keys, and drag a ball anywhere. They hit the switches they roll over, so a whole game
plays without a click.

## Playing with switches

- **Click a switch**, in the list, the backbox or on the playfield: a quick
  click taps it, and a long click holds it until you let go.
- **Right-click to lock it on** (a ball sitting in a trough or a hole);
  right-click again to release it.

Switches can only be tapped and held on the simulated platforms (`development` and
`test`). With `--hardware`, the dashboard just shows what the real switches
do.

**The dashboard can never fire a coil.** Coils fire only from the game
running in the engine; the dashboard has no way to ask for one.

## Cueing a mode

**Click a mode** in the list to get the machine to where it starts and start
it: its *cue*. A game mode's cue starts a game (unless one's on), shoots the
ball from the plunger lane, and starts the mode. A mode that needs more first
says how, in its `cue` method, with the steps a spec would take:

```python
class Frenzy(Mode):
    start_on = "frenzy_lit"     # Base posts this on every third target

    def cue(self, cue):
        cue.start_game()
        cue.switch("s_target", times=3)        # the way a player lights it
```

Then clicking Frenzy plays three targets, and Frenzy starts as it would in a
game, with the score to match. See [cues](../modes/index.md#cues) for the steps
a cue can take. Specs run the same cue with `game.cue("frenzy")`.

Cues run on the simulated platforms only, one at a time, since they tap and
hold switches. A mode that's already running isn't cued again, and the log says so
when a cue ends without its mode running: its cue needs more.

A mode that starts on the game's own events is
[elevated](../modes/index.md#elevated-modes): the default cue can't honestly get
there, so until it has a cue of its own it's dimmed in the list, and clicking it
does nothing.

## Keys

The `keyboard:` section (MPF's, so an MPF machine's carries over) gives
keys to switches and events. They work while the `vuk me` window has focus,
on the simulated platforms only, as clicks do.

```yaml
keyboard:
  z:
    switch: s_left_flipper     # active while the key is held
  "/":
    switch: s_right_flipper
  "1":
    switch: s_trough1
    is_toggle: true               # each press flips it
  t:
    switch: s_tilt
    is_inverted: true               # active until the key is pressed
  ctrl+l:
    event: light_all           # posted as the key goes down
    params:
      color: ffffff
```

| Setting | |
|---|---|
| `switch` | the switch the key presses |
| `is_toggle` | each press flips the switch, instead of holding it |
| `is_inverted` | the switch is active until the key is pressed |
| `event` | an event to post instead |
| `params` | the event's arguments |

**Keys** are a character (`z`, `/`, `1`) or a name (`space`, `enter`,
`left`, `escape`, `num_1`…), with `ctrl+`, `shift+` or `alt+` in front as
needed. MPF's names (`slash`, `spacebar`) work too. A section-wide
`is_debugging: true` is accepted.

The window has keys of its own, besides yours:

| Key | |
|---|---|
| Esc | closes the window, and stops the game |
| F11 | full screen, or back (fn+F11 on a Mac) |
| Enter, held | pulls the [table](table.md)'s plunger back: the longer, the harder |
| ← → ↑ | nudge the table; twice within a second swings the tilt bob |
| Left and right shift | the flippers, if your `keyboard:` gives the flipper buttons no keys |
| F2 | each level's map over the playfield, its walls in red, with its mouths, portals and gates |
| F5 | each level's map as it's painted, half see-through, to drag each switch onto its paint |
| F4 | hides the plastics, or shows them again |
| F3 | edits the table: drag its flippers, ejects and gates into place |

The table's keys are its section's to change (`keys:`, in [`table:`](table.md)).

## Placing switches and lights

**Drag a switch, light or segment display from the list** into the backbox
or onto the playfield, and drop it where it is on your machine:
- **To move it,** drag it again.
- **To take it off,** drag it back to the list.
- **Only placed switches, lights and segment displays appear** in those
  panes. The list shows each one's place.
- **A segment display** is drawn as seven-segment digits glowing in its
  [`default_color`](../devices/segment-displays.md#settings), centered where
  you drop it, showing what the game puts on it and blinking while
  it's flashing. It's as wide as its digits, scaled with the backbox.

Positions are saved as fractions of the pane, from its bottom-left corner,
so they move and scale with it when you resize the pane:

```yaml
dashboard:
  backbox:
    l_shoot_again: [0.5, 0.2]
    display1: [0.5, 0.75]   # a segment display: where its middle is
  playfield:
    s_target: [0.5, 0.62]   # [x, y], each from 0 to 1
    l_frenzy: [0.5, 0.54]
```

A switch, light or segment display can be in the backbox or on the
playfield, not both, and the names have to be in the machine config.

## Your own playfield and backbox

`vuk me` draws a wooden playfield and backbox until the machine has its own
pictures. Put either or both in the machine's `assets/images/` folder, named
by what they show:

```text
assets/images/
  playfield.jpg     a photo or scan of the playfield, straight on
  backbox.png       the backglass
```

`.png`, `.jpg` and `.jpeg` all work. There's no setting: the file being
there is the setting, as with any asset, and the machine's own file wins
over vukery's.

- **The playfield pane is 1:2.** A picture of another shape is stretched to
  fit, and positions are fractions of the picture, so they stay where you
  placed them.
- **Flippers:** with [balls on the playfield](table.md), the table's own flippers are drawn,
  where its section places them (F3 drags them into place). Without, on vukery's own
  playfield, `vuk me` draws a flipper going up while its coil is on; that's drawn to match
  vukery's art, so it isn't drawn over yours.
- A picture it can't read is logged, and vukery's is drawn instead.

## Resizing the panes

**Drag the edge between two panes** to resize them: the list's edge (5% to
50% of the window), and the edges between the backbox and each display. The
playfield sizes itself.

## `config/dashboard.yaml`

Whenever you resize a pane or place something, `vuk me` saves the layout to
`config/dashboard.yaml`: the list's width and the heights of the backbox and
display panes, as a percentage of the window to the nearest tenth, and
everything you've placed:

```yaml
# vuk me's dashboard. vuk me rewrites this file when you resize a pane or drag
# a switch or light into place, unless is_arrangement_locked is true. Hand edits are
# fine, too.

dashboard:
  is_arrangement_locked: false  # true: vuk me can't change the layout
  is_full_screen: false  # true: vuk me opens full screen (F11 toggles it)
  # Pane sizes, as a % of the window. The playfield is as wide as its 1:2 shape
  # needs (at most 33%); the backbox and displays take the rest.
  panes:
    list:
      width: 40.0
    backbox:
      height: 55.0
    main:
      height: 22.5
    apron:
      height: 22.5
  playfield:  # switches and lights placed in the playfield: [x, y], each 0 to 1
    s_target: [0.5, 0.62]
```

- **Set `is_arrangement_locked: true`** once the layout is right. Then panes
  can't be resized, and nothing can be placed or moved.
- **Set `is_full_screen: true`** for `vuk me` to open full screen. F11 (fn+F11
  on a Mac) goes full screen or back while it's open. On a Mac it's the green
  button's full screen, a desktop of its own you can swipe away from.
- **Each display has a pane named after it** (`main` and `apron` above).
- **If you edit sizes by hand,** the list's width is 5 to 50, and the
  heights of the backbox and display panes add up to 100. vukery says what
  doesn't fit.
- **Panes left out keep their default size.** Without the file, the list is
  40% wide and the backbox gets 55% of the middle column's height.
- **The positions are where each light and switch physically sits** on
  your machine, whatever it's doing. `vuk me` draws with them, and light
  groups and shows will be able to order lights by them. `vuk it` creates
  the file; it's the `dashboard:` section of the config, merged like any
  other config file.

## Watching a machine

`vuk me --from` opens the dashboard on a machine that's running, from your
computer, instead of running the game itself. It shows the machine's switches,
coils, lights, modes and displays as they are, live: to see which switches
go active while you play, or a ball's way through the playfield, without getting
into [maintenance](../modes/built-in/maintenance.md).

![A laptop watching Grand Prix '86 while it's played: the same modes, switches, backbox, apron and playfield, live](../images/dashboard/watching.webp)

```console
cd grand-prix                       # your copy of the game the machine runs
vuk me --from                       # grand-prix.local: the game folder's name
vuk me --from 192.168.1.87          # or its address
```

- **It only watches.** Clicking a switch, a key or a mode does nothing: the
  machine ignores everything a watching dashboard sends, switches come from
  its hardware, and no dashboard ever fires a coil. It plays no sound (the
  machine does).
- **Nothing is opened on the network.** The machine's media server only
  listens on its own `127.0.0.1`. `vuk me --from` reaches it through `ssh`, as
  the `vukery` user [vukery-os](../running/vukery-os.md) has, forwarding a
  free port on your computer to the machine's `media: port` (from your copy's
  production config). With your SSH key on the machine (`vuk in` sends it),
  nothing asks for a password; otherwise `ssh` asks in the terminal.
- **The displays are drawn from your copy of the game,** so check out the
  machine's release for them to match. A file missing from it is a missing
  picture, nothing worse.
- **There are no balls on its playfield:** the machine has real ones. Its switches light as
  the real balls hit them, and the table's keys (F2 to F5, the plunger, the nudges) do
  nothing.
- Closing the window stops it; the machine plays on. If the machine restarts,
  the dashboard connects again once it's back.

## Status (0.2.x)

Works: everything above, on the simulated platforms, including your own
playfield and backbox pictures, [balls on the playfield](table.md), full screen, and
watching a machine on real hardware with `vuk me --from`. Planned: trying it against real hardware (FAST Nano) with
`--hardware`.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `mpf both` plus `mpf monitor` | `vuk me` |
| MPF Monitor connected to a running machine over BCP | `vuk me --from ADDRESS`, over ssh, watching only |
| MPF-MC's segment display emulator | segment displays placed in the backbox |
| MPF Monitor's `monitor.yaml` positions | `dashboard: playfield:` and `backbox:` in `config/dashboard.yaml`, `[x, 1 - y]`: MPF Monitor measures down from the top, vukery up from the bottom |
| dragging a device onto the playfield image in MPF Monitor | dragging it from the list onto the playfield or backbox |
| MPF Monitor's `playfield.jpg` | `assets/images/playfield.jpg` (positions from `monitor.yaml` line up with it) |
| clicking a switch in MPF Monitor | clicking it on the dashboard (right-click locks it) |
| `keyboard:` in MPF's window | the same `keyboard:` section, in the `vuk me` window |
