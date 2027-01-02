# Displays

!!! note "What works"
    Any number of displays, each full screen on its own monitor or placed on
    a shared one, drawn by the pyglet media controller over vukery's own
    protocol.

vukery's game engine decides what each display shows. A **media
controller**, a separate process, only draws it. The default media
controller uses [pyglet](https://pyglet.org). What goes on a display is a
[scene](scenes.md).

## Displays in the config

```yaml
displays:
  main:
    width: 800
    height: 480
```

**The config decides whether there's a media controller.** With a
`displays:` section, `vuk us` starts one full-screen media controller window
per display. Without one, none is loaded. There's no command-line switch for
it. To run a game without its display in one environment, leave
`displays:` out of the config that environment uses.

**Each display goes full screen on its own monitor**, in config order: the
first display on the first monitor, and so on. To choose, give its monitor
number (from 0):

```yaml
displays:
  main:
    width: 800
    height: 480
    screen: 1    # the second monitor
```

**Two displays on one monitor** (a 1280x480 screen showing a score and a
map side by side) each get `at`: a borderless window of the display's own
size at that place on its monitor, in pixels from the monitor's top left, instead
of full screen. MPF drew both into one window; here they're two, side by side:

```yaml
displays:
  main:
    width: 800
    height: 480
    screen: 0
    at: [0, 0]
  side:
    width: 480
    height: 480
    screen: 0
    at: [800, 0]
```

`width` and `height` give the display's shape; full screen, the scene fills the monitor,
stretched if the monitor's shape is another. **`is_letterboxed: true` keeps its shape
instead:** the scene is as big as the monitor lets it be, centered, with black bars above and
below (or at the sides). A 1280x480 display on a 1920x1080 monitor is drawn 1920x720, as the
`vuk me` dashboard always draws it in its pane.

```yaml
displays:
  main:
    width: 1280
    height: 480
    is_letterboxed: true    # default: false, stretched to fill the monitor
```

A HiDPI monitor, with twice the pixels along each side (Apple's Retina), is
`is_hidpi: true`: its pictures can be twice the display's size, and
[`vuk what weighs`](../tools/weighs.md) won't ask for them smaller.

### As the machine starts

Each display shows vukery's logo (`vuk` and a blinking cursor) over "brace for vukery…" while
the game loads and then while its sounds, pictures and videos load, for a second at least.
`vuk us` opens the windows first, before it loads the game, so the screen is never left black. **Nothing starts until they all have:** `reset_complete`,
which starts attract, waits for every display, so the music and the picture
start together. Under `vuk me` it waits for the dashboard, for as long as
loading takes. A display that never says it's done (it crashed, say) holds the
machine up for 45 seconds at most: then it starts anyway, and the log says
which.

If a display stays there while the engine runs, the media controller couldn't
read what the engine sent it: its log says why.

`vuk us` runs each display as its own process. To restart one, or to look
at one at its configured size in a window, run it by hand:

```console
uv run python -m vukery.mc . --display main --windowed
```

[`vuk me`](../tools/dashboard.md) doesn't open these windows: its dashboard shows each
display in a pane of its own.

## The media protocol

The engine and media controllers talk JSON messages over a local socket
(port `5051`, or `media: port:` in the config). Only one game can have the port: if
another `vuk me` or `vuk us` still holds it, `vuk` stops with one line naming that process
and its folder (found with `lsof`), so you can close it or give this game another port. Anyone
can write a media
controller in any language. Messages it doesn't recognize must be ignored,
so the protocol can grow. The protocol is version 3 (version 2 named a move's and a blink's
yes-or-no fields `repeat`, `back`, `turns` and `fade`; version 1 had slides).

| Message | From | What it says |
|---|---|---|
| `hello` | the media controller | its `version`, the `displays` it draws, and whether it plays sound (`audio`) |
| `welcome` | the engine | every display's size, every scene (as data), what each display shows, the players and their variables, the published values, the fonts, images, videos and shaders by file, the sounds still `playing` (to start them partway), and the game's folder (`game_dir`), which those files are named under |
| `loaded` | the media controller | it has the machine's sounds and pictures |
| `started` | the engine | every media controller has: the waiting screen can go (a `welcome` says whether it has `started` already) |
| `show` | the engine | the scene now on a display, and the side it slides in from, if it does (`enter`) |
| `overlays` | the engine | the scenes drawn over a display's scene, lowest first (the welcome has them too) |
| `player`, `turn` | the engine | a player's variables changed; whose turn it is (`null`: no game) |
| `values` | the engine | a mode published values for scenes (`{<mode>.<key>}`) |
| `sound` | the engine | `play` a sound (its file's name, track, volume, loops, priority, ducking, `simultaneous_limit`…, and an `id`), or `stop` / `stop_looping` one by `id` |
| `sound` | the media controller | a sound played with `report` was heard starting (`played`, with `ends_in`: the seconds until it ends by itself, if it knows), or is over or won't play (`stopped`), by `id` |
| `screenshot` | the engine | save each window as a PNG in `folder`, as it's next drawn (`<display>.png`, the dashboard's `dashboard.png`) |
| `screenshots` | the media controller | the `paths` it saved, in answer to a `screenshot` (an empty list, for one without windows) |
| `bye` | the engine | it's stopping |

The [`vuk me` dashboard](../tools/dashboard.md) is a media controller too: it says
`"dashboard": true` in its hello and also gets the machine's layout and
`state` messages, and it may send `switch` and `event` messages back (on the
simulated platforms only). A dashboard that also says `"watch": true`
([`vuk me --from`](../tools/dashboard.md#watching-a-machine)) only watches: the
engine ignores everything it sends. The message formats are in
`vukery/media/protocol.py`.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `displays:` | `displays:` (`width`, `height`, `screen`, `is_hidpi`, `at`, `is_letterboxed`) |
| `window:` holding several displays, each placed by its slides' frames | each display `at` its place on the monitor, in a window of its own |
| MPF-MC (Kivy) or GMC (Godot) | the pyglet media controller, over vukery's own protocol (no BCP) |
