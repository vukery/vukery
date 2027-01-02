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
(see [Fonts](#fonts)).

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

### `Text`

| Setting | Default | |
|---|---|---|
| `text` | (required) | May include live values, see below. A `\n` starts a new line |
| `x`, `y` | `0.5`, `0.5` | Where its anchor point goes, as a fraction of its scene (0,0 is bottom-left); with several lines, `y` is the middle of them all |
| `size` | `0.1` | Height as a fraction of its scene's height: the font's em, from the top of the tallest letter to the bottom of the lowest. In a scene 468 pixels high, `0.1` is 46.8 pixels (35 points) |
| `line_height` | `1.2` | How far apart its lines are, in its sizes |
| `color` | `"ffffff"` | Six hex digits, eight to [see through it](#see-through-colors), or a color name as lights take them (`white`, `orange`) |
| `anchor` | `"center"` | `left`, `center` or `right` |
| `font` | its scene's | A font's name: see [Fonts](#fonts) |
| `outline_width` | `0` | A border around each letter, this many of the display's pixels wide, so it reads over a busy picture |
| `outline_color` | `"000000"` | The border's color |
| `shadow_offset` | `0` | A copy of it under it (and its outline), this many of the display's pixels down and to the right, so it stands out over a picture of many colors |
| `shadow_color` | `"000000"` | The shadow's color |
| `opacity` | `1` | How visible it is, from 0 (not at all) to 1 |

```python
Text("{green_flag.countdown}", size=0.6, color="ff003b", outline_width=5)   # black around it
Text("Laps: {player.lap_count}", size=0.08, shadow_offset=2)                # black under it
Text("SHOOT THE\nLEFT RAMP", size=0.06, line_height=1.0)                    # two lines
```

### `Image`

`Image("attract")` shows `assets/images/attract.png` (or `.jpg`), named by
file name without the extension. Folders inside `assets/images/` are read too
(`assets/images/drivers/ace.png` is `Image("ace")`), and two files of
one name are refused:

```python
@scene
def attract():
    return Scene(
        Image("attract"),                         # listed first: behind everything else
        Image("logo", y=0.75, width=0.4),         # 40% of the scene wide, in proportion
        Text("PRESS START", y=0.2).blinks(every=0.5),
    )
```

| Setting | Default | |
|---|---|---|
| `image` | (required) | A file in `assets/images/`, by name; it may hold [live values](#values-from-modes) |
| `x`, `y` | `0.5`, `0.5` | Where its center goes, as a fraction of its scene |
| `width`, `height` | as big as fits | Fractions of its scene. Give one and the other follows the image's proportions; give both to stretch it |
| `crossfade` | none | Seconds: when its name changes (it holds a live value), the new picture fades in over the old one instead of taking its place at once |
| `opacity` | `1` | How visible it is, from 0 (not at all) to 1 |
| `rotation` | `0` | Degrees, counterclockwise, about its `pivot` |
| `pivot` | `(0.5, 0.5)` | The point it turns about, as fractions of it from its bottom left: `(0.5, 0)` is the middle of its bottom edge |
| `tint` | `"ffffff"` | A color its own are multiplied by: white leaves them be, `"ff8080"` reddens it. A color name or a [value](#values-from-modes) too |
| `shown` | `1` | How much of it is shown, from 0 to 1: a meter |
| `shown_from` | `"left"` | The side it's shown from: `left`, `right`, `top` or `bottom` |

Any of its numbers (`x`, `y`, `width`, `height`, `opacity`, `rotation`, `shown`) can be a
[live number](#numbers-from-values), so a mode moves, turns, fills and fades it:

```python
Image("health-fill", x=0.3, y=0.9, width=0.4, shown="{battle.health}")   # a meter
Image("arm", x="{knight.x}", y=0.4, rotation="{knight.swing}", pivot=(0.5, 0.0))
```

A meter keeps its picture where it is and shows less of it: its `shown_from` end stays put, and
the picture isn't squashed. A bar of one color is a meter too: a one-color picture, or a
placed scene with a `background` whose `width` is a value. One drawn in steps (21 pictures of a
gauge) is a [sprite sheet](#sprite-sheets) holding the `frame` a value names.

#### Sprite sheets

`.plays()` shows the pictures side by side in an image's file one after another, as a
flipbook does: an explosion, a bird flapping, a wipe from one scene to the next.

```python
Image("puff", x=0.8, width=0.2).plays(columns=6, rate=24)                     # once, then the last
Image("bird", x=0.3, y=0.7, width=0.1).plays(columns=4, rows=2, will_repeat=True)
```

| Option | Default | |
|---|---|---|
| `columns` | (required) | Pictures across the file |
| `rows` | `1` | Pictures down it: they're read left to right, then top to bottom |
| `frames` | all of them | How many there are, when the last row isn't full |
| `rate` | `24` | Pictures a second |
| `will_repeat` | `False` | Play again and again (without it, it plays once and stays on its last picture) |
| `will_return` | `False` | Play there and back again |
| `frame` | none | Hold this picture instead of playing them, counted from 0: usually a [value](#numbers-from-values) |

```python
Image("fuel_meter", x=0.2, y=0.1, width=0.3).plays(columns=21, frame="{pit.fuel}")
```

**An animated GIF** becomes a sprite sheet: ImageMagick's `magick meter.gif -coalesce +append
meter.png` puts its frames side by side, one column each (`plays(columns=21)`). A sheet plays at
one `rate`, so a frame a GIF held longer (its last, say) is a `.plays(frame=...)` held by a
value, or a scene shown after it.

It starts once its actor has appeared and entered, as a move does, and its `width` and
`height` are one picture's. To take it away once it's played, give it
`.appears(seconds=...)`. It moves, turns, fades and tints as any image does.

`Image("flag-{green_flag.countdown}", crossfade=0.8)` fades each flag into the
next as the countdown goes. A scene that comes up starts with the picture it has
then, with no fade.

- With no size, an image is as big as it can be in its scene without being
  cut off or stretched. A picture the same shape as the display fills it.
- Actors are drawn in order, so an image listed first is a backdrop.
- An image enters, exits, moves and blinks like any actor.
- vukery reads each image's size when the machine starts. A scene that
  shows an image that isn't a PNG or JPEG it can read stops the machine with a
  message saying which. One that isn't in `assets/images/` does too in
  production; in development and test it's a warning, and nothing is drawn
  in its place (see [Environments](../running/index.md#environments)).
- The display decodes pictures with Pillow, which comes with vukery, so PNG
  and JPEG work the same on Linux and macOS.

### `Video`

`Video("intro")` plays `assets/videos/intro.mp4` (or `.mov`, and in a folder inside it too), named by file
name without the extension:

```python
@scene
def intro():
    return Scene(Video("intro"))
```

- It plays once, from the beginning, each time its scene is shown, and stays
  on its last picture. Show the next scene when it's over:
  `self.delay("intro", 12, self.show_high_scores)`.
- `Video("waves", will_repeat=True)` plays it again and again: a background that
  loops. The next play starts as one ends; on a small computer its first picture
  can be a moment late.
- It takes `x`, `y`, `width`, `height` and `opacity` as an image does, and is sized the
  same way. It enters, exits, moves and blinks like any actor.
- **Its own sound isn't played.** Play a sound as you show the scene: the film's
  soundtrack, saved as a sound of its own, at the volume it needs
  (`self.play_sound("intro_film", volume=0.4)`, or `volume:` in `sounds.yaml`).
- The media controller decodes it with the `ffmpeg` command, as it does
  sounds. H.264 is a good choice.
- Its first pictures are ready before the machine starts, and again after each
  showing, so it starts the moment its scene does. Each video keeps an
  `ffmpeg` waiting for that, so leave out the ones a game doesn't show.

### `Shader`

`Shader("rays")` draws `assets/shaders/rays.frag` (or `.glsl`), a GLSL shader
written as [Shadertoy](https://www.shadertoy.com)'s are: a `mainImage` that
colors each pixel of its box. Storm clouds, fire, a glow over a picture: the
graphics card draws them, and they move by themselves.

```glsl
uniform float rays = 12.0;                       // a default, for when values leaves it out
uniform vec3 color = vec3(1.0, 0.4, 0.0);

void mainImage(out vec4 fragColor, in vec2 fragCoord) {
    vec2 centered = (fragCoord - 0.5 * iResolution.xy) / iResolution.y;
    float angle = atan(centered.y, centered.x) + iTime * 0.5;
    float ray = smoothstep(0.0, 0.2, sin(angle * rays));

    fragColor = vec4(color, ray * 0.6);          // alpha: how solid, over what's under it
}
```

```python
@scene
def hurry_up():
    rays = Shader("rays", values={"rays": 16, "color": [1.0, 0.8, 0.0]})
    worth = Text("{hurry_up.worth}", size=0.25)

    return Scene(rays, worth)                    # the first actor is under the rest
```

- **Shadertoy's uniforms are there:** `iTime` (seconds since its scene was
  shown), `iResolution` (its box, in pixels), `iTimeDelta`, `iFrame`,
  `iFrameRate`, `iDate`, `iChannel0` to `iChannel3`, `iChannelResolution` and
  `iChannelTime`. `iMouse` is always 0. `fragCoord` counts from its box's bottom
  left. A shader copied from Shadertoy runs as it is; one that declares those
  uniforms itself, or starts with `#version`, has those lines left out.
- **`values=`** sets the shader's own uniforms, by name: a number, 2 to 4
  numbers for a vector, or a [live value](#live-values) that holds a number
  (`{"flash": "{radstorm.flash}"}`, from a mode's
  [published values](#values-from-modes)). One that doesn't hold a number yet
  leaves the shader's own default, and so does one `values=` leaves out, even
  when another actor drawn with the same shader set it. GLSL allows defaults on
  uniforms (`uniform float flash = 0.0;`).
- **`picture=`** is an image from `assets/images/` the shader reads as
  `iChannel0`, the right way up: `texture(iChannel0, fragCoord / iResolution.xy)`
  is the picture. Its name can hold live values, as an image's can; while it
  names no image (`""`), the shader isn't drawn, as an image isn't. The other
  channels are empty.
- It fills its scene unless it's given `x`, `y`, `width` and `height`
  (fractions of the scene, as a picture's are; each can be a [live
  number](#numbers-from-values)). It enters, exits, moves and blinks like any actor, and its
  alpha is multiplied by its opacity (`opacity=`, and its blinking and fading).
- **Before writing one, look at what images do:** a picture placed, moved, turned, faded or
  tinted by a mode's values, a meter and a sprite sheet are all an [`Image`](#image). A shader
  is for what's drawn pixel by pixel: fire, ripples, light.
- vukery checks each shader a scene shows is in `assets/shaders/` and has a
  `mainImage` when the machine starts. The graphics card compiles it the first
  time it's shown: one that doesn't compile is logged under `mc.shaders`, with
  what the card said (its lines are counted from the file's first), and isn't
  drawn. The display goes on.
- The media controller draws it with OpenGL 3.3, through pyglet, as it draws
  everything else: nothing more to install.

**Porting a Godot shader** (`shader_type canvas_item;`): `fragment()` becomes
`mainImage`, `TIME` is `iTime` and `COLOR` is `fragColor`. Godot's `UV`
counts from the top, so start with it flipped:

```glsl
vec2 UV = fragCoord / iResolution.xy;
UV.y = 1.0 - UV.y;
```

`TEXTURE` is `iChannel0` (pass the picture as `picture=`), read with its `y`
flipped back: `texture(iChannel0, vec2(uv.x, 1.0 - uv.y))`. Hints
(`: hint_range(...)`, `: source_color`) go; the uniforms and their defaults
stay. A `vertex()` that only passes the node's modulate on goes too: the
actor's opacity is multiplied in.

### Shapes: `Line`, `Polygon`, `Circle`, `Arc`

Shapes are drawn, not pictures: a bolt of lightning, a target reticle, a
gauge, a spark. They're named after Godot's drawing calls, so a GMC game's
`_draw()` comes over call for call.

```python
from vukery.media.scenes import Arc, Circle, Line, Polygon

Line((0.1, 0.9), (0.3, 0.5), (0.2, 0.1), color="96ff3c", width=0.01)  # draw_polyline
Polygon((0, 0), (1, 0), (1, 1), (0, 1), color="ffffff38")            # draw_colored_polygon
Circle(0.5, 0.5, radius=0.1, color="ffdc1a")                          # draw_circle
Arc(0.5, 0.5, radius=0.3, start=0, end=360, width=0.01)               # draw_arc: a ring
```

- **Points are fractions of the scene,** from its bottom left, as an actor's
  `x` and `y` are. Sizes (a line's or an arc's `width`, a circle's or an arc's
  `radius`) are fractions of the scene's height, as a text's `size` is.
- **A color is 6 hex digits, or 8 to see through it:** `96ff3c40` is a quarter
  solid (Godot: `Color(color, 0.25)`). A color name works as for lights (`white`,
  `orange`: MPF's, the web's), and so does a [published value](#values-from-modes).
- **`Line`** goes through two points or more (Godot's `draw_line` and
  `draw_polyline`). Its corners are mitred, so a thick zigzag stays whole.
  **`Polygon`** is filled, through three points or more, and can be concave.
  **`Arc`** runs from `start` to `end` in degrees, counterclockwise from the
  right (Godot's are radians, clockwise: its `y` points down).
- **A glow** is the same line drawn wide and faint, then thinner, then a thin
  bright core.
- **Sizes and angles can be [values](#numbers-from-values):** `Arc(radius=0.3,
  start=90, end="{mission.left}")` runs down as a mode publishes what's left, in degrees.
- They enter, exit, move, blink and appear like any actor. A shape moves by as
  much as `.moves()` takes it from where it's placed (`x`, `y`: the middle for
  a line or a polygon). Put shapes that go together in a scene, so they
  appear, blink and fade as one.
- **A scene function runs once,** when the machine starts, so what it picks at
  random (a bolt's zigzag) is picked then. For a new look each time, make a few
  scenes and show one of them at random.

`examples/display` strikes lightning over the score on the right sling: three
forked bolts, one after another, each a scene of glowing lines that flashes,
flickers and fades. It's `hit_fx.gd`'s lightning from a GMC game, ported.

### Fonts

A font is a **name**, either of these:

- **a font of the machine's own**, in `assets/fonts/`, by its file name
  without the extension: `assets/fonts/stencil.ttf` is `"stencil"`. `.ttf`,
  `.otf` and `.ttc` files work. It wins over a system font of the same name;
- **a font installed on the computer**, by its family name: `"DejaVu Sans"`,
  `"Helvetica"`.

`vuk what fonts` lists both, one name per line, ready to copy. The
machine's own come first.

**A machine's own font is drawn with its file's weight and slant,** read from the file (its
`OS/2` table): `assets/fonts/CaslonAntique-Bold.ttf` is drawn bold, on macOS and Linux alike. A
text can't ask for bold or italic itself: put each style you want in its own file, and name the
file.

**Where a text gets its font**, the first one given:

1. the text's own: `Text("TILT", font="stencil")`;
2. its scene's: `Scene(..., font="stencil")`, or the scene around that;
3. its mode's: `font = "stencil"` on the mode class (a built-in mode's
   subclass can set it too);
4. the machine's: `media: font:` in the config (`vuk it --font NAME` sets it);
5. the media controller's default.

`"default"` names the last one, skipping the machine's: plain text, however
fancy the game's own font is. [Maintenance](../modes/built-in/maintenance.md#its-settings)
uses it.

```yaml
media:
  font: DejaVu Sans
```

```python
class Tilt(vukery.modes.Tilt):
    font = "stencil"     # every tilt scene's texts
```

A name that's neither in `assets/fonts/` nor on the computer falls back down
the list, with a warning in the log. The machine's display computer is the
one that counts: install the fonts your scenes use there (or put them in
`assets/fonts/`, which travels with the game).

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

### Animations: moves, blinks and appearing

Any actor (a text, or a placed scene with everything in it) can move,
blink, and appear for a while. Moves and blinks start once it has appeared
and made its entrance, and both keep going while it exits.

**`.moves(x=, y=, seconds=1.0, will_repeat=False, will_return=False, arch=0.0, will_turn=False)`**
moves it from where it's placed to `x`, `y` (fractions of its scene; leave one
out to keep it). Moves are in a straight line, at the same speed all the way,
unless you give them an `arch`.

```python
# A scroll: from off the right edge to off the left edge, every 4 seconds
Text("SHOOT THE GUN", x=1.5, y=0.5, size=0.2).moves(x=-0.5, seconds=4, will_repeat=True)

# A bob: up a little and back down, forever
Text("vukery", y=0.45).moves(y=0.55, seconds=2, will_repeat=True, will_return=True)
```

| `will_repeat` | `will_return` | |
|---|---|---|
| `False` | `False` | moves once and stays there |
| `False` | `True` | goes there and comes back once |
| `True` | `False` | moves, jumps back to the start, moves again |
| `True` | `True` | goes there and back, forever |

**`arch`** curves it up and over, as something thrown: it's how far above the
straight line it gets halfway, as a fraction of its scene's height (below 0,
it dips under). **`will_turn=True`** points an image the way it's going. Draw the
picture pointing right.

```python
# A missile: in from the left, over the top, and down off the right
Image("missile", x=-0.15, y=0.1, height=0.3).moves(x=1.15, seconds=1.8, arch=0.7, will_turn=True)
```

**`.blinks(every=0.5, times=None, will_fade=False)`** shows it for `every` seconds,
then hides it for `every` seconds. With `times`, it blinks that many times
and then stays on; without it, it blinks forever. With `will_fade=True`, it fades
out and back in instead.

```python
Text("PRESS START", y=0.3).blinks(every=0.5)
Text("{player.score:,}", y=0.6, size=0.3).blinks(every=0.25, will_fade=True)   # MPF: pulsate_fast
Text("JACKPOT").blinks(every=0.1, times=5)
```

A blinking scene blinks everything in it. `game.screen()` in specs lists only
what you'd see at that moment, so a text that's blinked off isn't in it.

**`.appears(after=0.0, seconds=None, fade=0.0)`** shows it `after` seconds into
its scene, for `seconds` (without them, from then on), fading out over the
last `fade` of them (MPF: a widget's `expire`). Its
moves and blinks count from when it appears, and so does everything inside a
scene that appears: their own `appears()` too.

```python
# A bolt strikes 0.2 seconds in: a flash, then the bolt flickers once and fades
bolt = Scene(flash.appears(seconds=0.06), *lines)
bolt.appears(after=0.2, seconds=0.64, fade=0.55).blinks(every=0.04, times=1)
```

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
[`values=`](#shader) say.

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
| `line`, `triangle`, `quad` and (round) `ellipse` widgets | `Line(...)`, `Polygon(...)`, `Circle(...)`, `Arc(...)`: [shapes](#shapes-line-polygon-circle-arc) |
| a widget's `expire:` | `.appears(seconds=...)` |
| a GMC (Godot) node's `_draw()` | the same calls as [shapes](#shapes-line-polygon-circle-arc) |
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
| an `image` widget of an animated picture (`fps`, `loops`) | an image `.plays(columns=..., rate=..., will_repeat=...)` from a [sprite sheet](#sprite-sheets) |
| an animated GIF | a [sprite sheet](#sprite-sheets) made from it (`magick x.gif -coalesce +append x.png`) |
| an animated picture held at a frame (`start_frame`, `end_frame`, a frame from a value) | `.plays(columns=..., frame="{mode.key}")` |
| a `rectangle` or bar whose `width` or `height` follows a value | a meter: an `Image(..., shown=)` of one color, or a placed scene with a `background`, its `width=` a value |
| a `video` widget's `loops`, `end_behavior: loop` | `Video(..., will_repeat=True)` |
| a meter: a picture shown up to a value (a `rectangle` grown by `animations:` on `width`) | `Image(..., shown="{mode.fill}")` |
| `(player\|score)` placeholders | `{player.score}` |
| `(player2\|score)` | `{players[2].score}` |
| the machine variables `player1_score`… (the last game's scores, in attract) | `{players[1].score}`…: the last game's until the next starts; code reads the machine variables, which are kept across restarts |
| widget `font_name:`, `widget_styles:` | `font=` on a text or scene, a mode's `font`, `media: font:` |
