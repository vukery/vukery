# Scenes

!!! note "What works"
    Scenes with texts, images (and sprite sheets), videos, shaders, shapes and nested
    scenes, entrances and exits, moves and blinks, on one or more displays, drawn by the
    pyglet media controller. Sound in scenes, and shaders reading a display's picture,
    come later. The complete examples are
    [`examples/display` and `examples/dual_display`](../getting-started/examples.md).

A scene is what a display shows: texts, images, videos and other scenes, built in
Python. Which displays a machine has, and the media controller that draws
them, are in [Displays](displays.md).

## Scenes and actors (Python)

A **scene** is what a display shows: a container with a background and the
**actors** in it. An actor is a `Text`, an `Image`, a `Video`, or another
scene placed inside this one. (In MPF terms, a scene on a display is a slide, and a scene inside a
scene is a widget or a group of them: one idea instead of two.)

Scenes are functions marked `@scene`, in a `scenes.py` file next to the
mode's `mode.py`:

```python
# modes/base/scenes.py
from vukery.media.scenes import Scene, Text, scene


@scene
def ball_info():
    return Scene(
        Text("PLAYER {player.number}", y=0.65, size=0.2),
        Text("BALL {player.ball}", y=0.3, size=0.2, color="ffcc00"),
        background="202060",
    )


@scene
def score():
    points = Text("{player.score:,}", y=0.6, size=0.3)
    corner = ball_info().placed(x=0.75, y=0.15, width=0.4, height=0.25)   # a scene in a scene

    return Scene(
        points.enters("left"),
        corner,
    )
```

The mode lists the scenes it can show, and shows them:

```python
# modes/base/mode.py
from vukery import Mode

from .scenes import ball_info, score


class Base(Mode):
    priority = 100
    start_on = "ball_started"
    scenes = (score, ball_info)

    def mode_start(self):
        self.show_scene(score)
```

- **Each display shows its highest-priority scene.** A scene's priority is
  the mode's priority plus the `priority=` you pass, as in MPF's
  `slide_player`. At the same priority, the one shown last wins.
- **A mode's scenes go away when the mode stops.**
- **Scene names are the functions' names, shared by the whole game.** Two
  modes can't define the same name.
- **The functions run once, when the machine starts.** What they return is
  sent to the media controller as data; live values are filled in there.

| Method | |
|---|---|
| `self.show_scene(score)` | Show a scene on the first display (its function, or its name) |
| `self.show_scene(score, display="apron", priority=10)` | On another display (MPF: `target`), a bit higher |
| `self.show_scene(jackpot, seconds=3)` | For 3 seconds, then it goes away. Showing it again starts them over |
| `self.show_scene(won, seconds=3, will_outlast_mode=True)` | For its 3 seconds, even if [the mode stops first](#a-modes-last-scene) |
| `self.show_scene(score, enters="right")` | [Slide it in](#sliding-from-one-scene-to-the-next) (MPF: `transition`) |
| `self.remove_scene(score)` | Take it off (`exits="right"`: [slide it out](#sliding-from-one-scene-to-the-next)) |
| `self.show_scene(hint, is_overlay=True)` | Over whatever the display shows, as it changes: an [overlay](#overlays) |

### Overlays

`show_scene(hint, is_overlay=True)` draws a scene over whatever the display shows,
whichever scene that is, until it's taken off or its mode stops. A hint in a
corner, say, that stays up through every mode's scenes:

```python
@scene
def tip_hint():
    words = Text("Hold right flipper for mode tips.", size=0.5, anchor="right", x=0.94)
    box = Scene(words, background="000000aa", corner_radius=0.4, corners=("bottom_left",))

    return Scene(box.placed(x=0.8, y=0.96, width=0.4, height=0.08))
```

- **It has no background but its own:** a placed scene's, where it's placed. What's
  under it shows everywhere else.
- **It stays put** while the scenes under it push one another out.
- **Overlays go over one another by priority,** and the display's scene doesn't
  change for them (`game.scene()` is the same). They're all over the display's scene, whatever
  its priority: one screen at a time (a store over the HUD) is a scene, not an overlay.
- **Its actors can enter, move and blink,** but it can't push the display's scene
  out: no `enters=`.

### A mode's last scene

A mode's scenes go when it stops, so one that shows how the mode ended would
never be seen. `will_outlast_mode=True` keeps it for its seconds, and the rule stays
in the mode it belongs to:

```python
    @on.event("creature_killed")
    def won(self):
        self.show_scene(killed, seconds=3, will_outlast_mode=True)
        self.stop()
```

It needs `seconds`, as nothing else would take it down, and works in
`mode_stop` too. It keeps the mode's priority while it's up. A
[show](shows.md#playing-a-show) can outlast its mode the same way.

### `Scene`

`Scene(*actors, background=None, font=None)`. Actors are drawn in order. A
scene on a display has a black background unless you give one. `font` is
for every text in it, and in the scenes inside it, that doesn't name its own
(see [Fonts](actors.md#fonts)).

**Rounded corners:** `corner_radius=0.3` rounds the background's corners, this
far in as a fraction of the scene's height (up to `0.5`, a pill). `corners=`
names which: `"bottom_left"`, `"top_left"`, `"top_right"` and `"bottom_right"`
(all four unless you say).

**Placing a scene inside another:**
`ball_info().placed(x=0.75, y=0.15, width=0.4, height=0.25)`. Its center goes
at `x`, `y`, and it's `width` and `height` of its parent, as fractions. Its
actors are placed in it in turn, so everything scales together. `opacity=`
fades it, with everything in it. Each of these can be a [live
number](#numbers-from-values): a scene placed at `x="{quake.x}"` shakes with all it holds.

#### See-through colors

Two more hex digits on a color say how solid it is, from `00` (clear) to `ff` (solid), as in MPF.
A scene with a see-through background dims or tints what's drawn before it:

```python
dimmed = Scene(Text("JACKPOT", size=0.3), background="000000cc")   # cc: 80% black

return Scene(Image("explosion"), dimmed.placed())
```

### The actors

`Text`, `Image`, `Video`, `Shader` and the shapes, fonts, and moves, blinks and appearing, each
with every option it takes, are on the [Actors](actors.md) page.

### Entrances and exits

Every actor (a text, or a placed scene with everything in it) can move:

| | |
|---|---|
| `.enters("left", seconds=0.3)` | slides in from that side when its scene appears |
| `.exits("right", seconds=0.3)` | slides out to that side when its scene goes away |

Sides are `left`, `right`, `top` and `bottom`. Entrances ease out, and exits
ease in. While actors exit, they're drawn over the scene that replaced them;
actors without an exit just disappear.

`"fade"`, instead of a side, fades it in where it stands, or out (MPF: a `fade`
transition). To fade a whole scene in, fade a scene of its actors, as the card
below does. `show_scene(enters=)` only slides: it refuses `"fade"`.

```python
card = Scene(Image("card"), Text("{player.name}", y=0.2))
Scene(card.enters("fade", seconds=2).exits("fade", seconds=0.5))
```

### Sliding from one scene to the next

`enters=` slides a whole scene in from a side, and it pushes the one that was
there out the other way:

```python
self.show_scene(tip, enters="right")                      # in from the right, in 0.3 seconds
self.show_scene(tip, enters="left", enter_seconds=0.5)    # in from the left, slower
```

The side is picked as you show it, so pages can follow the flippers: the next
one from the right, the one before from the left. What's leaving stays as it
looked, so **a scene can push itself out**: show it again, then publish its
new values.

```python
self.show_scene(tip, enters="right")       # the old tip leaves with its own words
self.publish(title="Grooveline Multiball")
```

`exits=` slides one back out, with what's under it right behind it. A scene
that came in from the right goes back the way it came:

```python
self.show_scene(tip, enters="right")       # over the mode's own scene
self.remove_scene(tip, exits="right")      # and back (exit_seconds=, as above)
```

- Without `enters`, a scene that's already there stays put, as ever.
- If another scene comes while they're sliding, they carry on from where they
  were. One shown without `enters` takes the display at once.
- If a scene with a higher priority has the display, nothing slides.

### Live values

Text can include the current player's variables, with Python formatting:

| Text | Shows |
|---|---|
| `{player.score}` | `12340` |
| `{player.score:,}` | `12,340` |
| `{player.ball}` | `2` |
| `{player.number}` | `1` |
| `{player.ramps}` | any player variable |
| `{players[2].score:,}` | player 2's score, whoever's turn it is |

Anything that doesn't exist yet shows as empty: `{players[3].score}` before
there's a third player, say. Once a game is over, `{players[N].score}` is still
the last game's, for attract to show, until the next game's first player.

### Values from modes

A mode can publish values for scenes, read as `{<mode name>.<key>}`:

```python
self.publish(countdown=10)        # in the frenzy mode: {frenzy.countdown}
```

They stay until published again, and a media controller that connects
later gets them. [High score](../modes/built-in/high-score.md) publishes the initials being
entered and its tables this way.

**Colors from values:** a text's `color` or a scene's `background` can be a
published value instead of hex digits, so it changes as the game goes:

```python
Scene(Text("{lanes.label}", color="{lanes.text_color}"), background="{lanes.lit}")
self.publish(lit="00c000", text_color="000000")   # in the lanes mode
```

**Images from values:** an image's name can hold any live value, so the
picture changes with it:

```python
Image("fuel-{player.level_fuel}", x=0.12, y=0.14)   # fuel-0, fuel-1 or fuel-2
```

While there's no image by that name, nothing is drawn there. At startup,
vukery checks that at least one image in `assets/images/` fits the name.

For colors, until the value holds 6 (or 8) hex digits, the text is white and the scene has no
background. The [maintenance mode](../modes/built-in/maintenance.md)'s switch
test colors its slots this way.

#### Numbers from values

An actor's numbers can be published values too: where it is, its size, how visible it is, how
far an image is turned and how much of it is shown. The actor follows them as they're
published, so a mode moves things about the display with `self.publish`:

```python
Image("knight", x="{battle.knight_x}", y=0.3, width=0.2, opacity="{battle.knight_fade}")
self.publish(knight_x=0.25, knight_fade=1.0)        # in the battle mode, as often as it likes
```

| Actor | Numbers that can be values |
|---|---|
| any actor | `x`, `y`, `opacity` |
| `Text` | `size` |
| `Image`, `Video`, `Shader`, a placed `Scene` | `width`, `height` |
| `Image` | `rotation`, `shown`, a sprite sheet's `frame` |
| `Line`, `Arc` | `width` |
| `Circle`, `Arc` | `radius`; an `Arc`'s `start` and `end` |

Until each holds a number, the actor isn't drawn. A value is a whole number, as
`{battle.knight_x}`: no formatting. An actor placed by a value still `.moves()`, from wherever
the value puts it. A shader's own uniforms take values as its
[`values=`](actors.md#shader) say.

#### Counting

A number that counts as the scene shows it (a hurry-up's worth running down,
a bonus counting up) is published with `self.count_from`:

```python
def mode_start(self):
    # {pit_stop.worth}: 50,000 down to 5,000 over 30 seconds, in tens, every 0.1 s
    self.worth = self.count_from("worth", 50_000, to=5_000, seconds=30)

@on.event("mode_green_flag_started")
def made_it(self):
    self.score(self.worth.value)             # what it's at now
```

| Option | | Default |
|---|---|---|
| `to` | where it ends, and stays | |
| `seconds` | how long it takes | |
| `every` | seconds between the values it publishes | `0.1` |
| `step` | it counts in these: `10` is in tens, `1` every number | `10` |

It's published with commas (`50,000`). `finish()` jumps to the end (a bonus
hurried with both flippers), `stop()` publishes no more (to blank it once it's
run out), and counting again under the same name starts over. It stops with
the mode.

### Clipped to the display

Nothing is drawn outside a display, as on real glass: an actor moving past
the edge is cut off there. That holds for the display panes in `vuk me` too.

## Testing what's on screen

The test rig includes a media controller that runs in the same process, on
the specs' virtual clock, so specs can check displays without opening a
window:

```python
def it_shows_the_score(game):
    game.start_game()
    game.switch("s_target")
    expect(game.scene()).to_equal("score")
    expect(game.screen()).to_equal(["1,000", "PLAYER 1   BALL 1"])
    expect(game.images()).to_equal(["playfield_map"])   # the images, by name
```

`game.shaders()` names the shaders on a display, as `game.images()` names
its images, and `game.shapes()` its shapes, by kind (`line`, `polygon`, `circle`,
`arc`).

`game.scene()`, `game.screen()`, `game.images()`, `game.shaders()` and `game.shapes()` look at
the first display. Pass a display name for another one. `game.overlays()` names the
[overlays](#overlays) on it, lowest first; `game.screen()` reads their texts too.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `slides:` | a `@scene` function returning a `Scene` |
| `widgets:` | actors: `Text(...)`, `Image(...)`, or a scene placed in another with `.placed(...)` |
| `type: image` widget, `image:` | `Image("name")`; the file in `assets/images/` or a folder in it (MPF: `images/`), by file name |
| `type: video` widget, `video:` | `Video("name")`; the file in `assets/videos/` (MPF: `videos/`) |
| `line`, `triangle`, `quad` and (round) `ellipse` widgets | `Line(...)`, `Polygon(...)`, `Circle(...)`, `Arc(...)`: [shapes](actors.md#shapes-line-polygon-circle-arc) |
| a widget's `expire:` | `.appears(seconds=...)` |
| a GMC (Godot) node's `_draw()` | the same calls as [shapes](actors.md#shapes-line-polygon-circle-arc) |
| a `display` widget's `effects:` (`dmd`, `colorize`, `glow`…) | a `Shader("name", picture=...)` that reads an image; the GLSL in `assets/shaders/`. A shader doesn't read a display's picture yet |
| a widget per value, shown by condition | `Image("fuel-{player.level_fuel}")` |
| `slide_player: some_event: slide_name` | `self.show_scene(slide_name)` in a handler |
| `slide_player` `target:` | `display=` |
| a slide's `transition:` (`push`, `direction`, `duration`) | `show_scene(..., enters=side, enter_seconds=...)`. MPF's `direction: left` moves left, so it's `enters="right"` |
| `widget_player` | a scene placed inside the scene that's showing |
| a widget that stays over every slide | `show_scene(..., is_overlay=True)`: an [overlay](#overlays) |
| a `text` widget's `outline_width`, `outline_color` | the same on `Text(...)` |
| a `text` widget's `\n` and `line_height` | the same on `Text(...)`: `line_height` is in the text's sizes, where Kivy's is in its font's line, so it reads about 1.2 times as far apart |
| a `rectangle` widget's `corner_radius` | a scene's `background=` with `corner_radius=` (and `corners=`) |
| widget `animations:` (`move_in`, `move_out`) | `.enters(side)`, `.exits(side)` |
| `animations:` on `x` or `y` (scrolls), with `repeat: true` | `.moves(x=..., seconds=..., will_repeat=True)` |
| `animations:` on `x` and `y` together, for a curve | `.moves(..., arch=...)` |
| `animations:` on `opacity` (pulsate, flash) | `.blinks(every=..., will_fade=True)`, or without `will_fade` for on and off |
| a widget's `opacity`, `rotation`, `scale` | `opacity=`, `rotation=` (with `pivot=`), `width=`; each can follow a [value](#numbers-from-values) |
| widget `animations:` a mode drives (a widget moved by events) | [numbers from values](#numbers-from-values), published as it goes |
| an `image` widget of an animated picture (`fps`, `loops`) | an image `.plays(columns=..., rate=..., will_repeat=...)` from a [sprite sheet](actors.md#sprite-sheets) |
| an animated GIF | a [sprite sheet](actors.md#sprite-sheets) made from it (`magick x.gif -coalesce +append x.png`) |
| an animated picture held at a frame (`start_frame`, `end_frame`, a frame from a value) | `.plays(columns=..., frame="{mode.key}")` |
| a `rectangle` or bar whose `width` or `height` follows a value | a meter: an `Image(..., shown=)` of one color, or a placed scene with a `background`, its `width=` a value |
| a `video` widget's `loops`, `end_behavior: loop` | `Video(..., will_repeat=True)` |
| a meter: a picture shown up to a value (a `rectangle` grown by `animations:` on `width`) | `Image(..., shown="{mode.fill}")` |
| `(player\|score)` placeholders | `{player.score}` |
| `(player2\|score)` | `{players[2].score}` |
| the machine variables `player1_score`… (the last game's scores, in attract) | `{players[1].score}`…: the last game's until the next starts; code reads the machine variables, which are kept across restarts |
| widget `font_name:`, `widget_styles:` | `font=` on a text or scene, a mode's `font`, `media: font:` |
