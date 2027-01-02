# Changelog

Every push to `main` bumps the last digit (0.1.1, 0.1.2, …) and is tagged
(`v0.1.1`). A change that breaks games bumps the middle one: **0.1.0** shortened
names that repeated their place, and made every yes or no a question (see
[Coming from MPF](getting-started/coming-from-mpf.md)); **0.2.0** made state a question
too. **0.4.0** breaks nothing: it marks what moving two more games from MPF taught.

The latest is **<!--version-->0.4.26<!--/version-->**. Check yours with `vuk --version`.

## 0.4.26 (2027-01-02)

- **A ball that leaves a plunger lane as it's counted is a shot,** and the launch it got is
  done. A ball back up the lane that went out again just as the lane counted it (Grand Prix's
  shooter lane, 200 ms later) left a launch waiting for the next ball: the player's was kicked
  out for them, and a ball save's after it waited for a plunge.

## 0.4.25 (2027-01-02)

- **Docs: every MPF section, and what it becomes** (Coming from MPF). All 140 of MPF's config
  sections, each with its vukery section, the parts that do its job, or "not in vukery"; a spec
  keeps the table complete. A config with a section vukery doesn't have points there.
- **Docs: an Events page** (Game code): the order handlers run in, the four kinds of event
  (normal, boolean, relay, queue) and what a handler of each can do, holding a queue event,
  `BLOCK`, testing events, and MPF's event players. The API reference's Events page gives each
  event's kind.
- **`vuk what docs`: the docs come with vukery.** Its pages (Markdown) and examples are in the
  package, and `vuk what docs` says where, so an agent reads the docs for the vukery a game has,
  not vukery.com's latest. A new machine's `AGENTS.md` sends agents there first.
- **Docs: Scenes is two pages.** Scenes keeps how a scene is built, shown, slid, filled with
  values and tested; the new Actors page has `Text`, `Image`, `Video`, `Shader`, the shapes,
  fonts, and moves, blinks and appearing. The Modes page sends events to the Events page.
- **`vuk with` closes a connection it couldn't read** before going on, instead of whenever the
  event loop got to it.
- **Docs: Swords of Vengeance runs on vukery-os,** and is on the Machines page.

## 0.4.24 (2027-01-02)

- **Full screen, a display fills the monitor again,** as before 0.4.23: stretched, on a monitor
  of another shape. **`displays:` `is_letterboxed: true`** keeps its shape instead, with black
  bars, as 0.4.23 did for every display (the Swords of Vengeance machine looked better filled,
  once its fonts were right).

## 0.4.23 (2027-01-01)

- **A machine's own fonts are drawn with the weight and slant their files have,** on Linux as on
  macOS. A bold-only font (`CaslonAntique-Bold.ttf`) or a medium one was drawn in Linux's
  default font instead, since fontconfig, asked for a regular weight, picked another family. The
  welcome's `fonts` say each one's `weight` and `is_italic`.
- **A display keeps its shape full screen:** on a monitor of another shape, the scene is as big
  as fits, centered, with black bars, as the `vuk me` dashboard draws it. It used to be stretched
  to fill the monitor, and its texts and pictures came out too big for their places (a 1280x480
  display on a 1920x1080 monitor, half as big again).

## 0.4.22 (2027-01-01)

- **`vuk in` shows how much of the game has gone,** on one line that updates itself
  (`Sending the game: 412 MB of 1.9 GB (21%)`), and tells the installer the game's size first,
  so a vukery-os installer that reads it shows the same on its pairing screen.

## 0.4.21 (2027-01-01)

- **`vuk me` plunges with space,** as vukery-pg does: hold it to pull the plunger back, and let
  go. It was enter. A machine's `table: keys: plunger:` still picks its own.

## 0.4.20 (2027-01-01)

- **The ball being served counts from `ball_starting` on.** A multiball a mode starts on
  `ball_starting` counts its balls on top of it, instead of the game setting the count back
  to 1 as it served: `balls=2, will_add=True` puts 3 balls in play, and `balls=2` 2.
- **Docs: holding a queue event** (Modes): a handler that takes `queue` holds an event such as a
  ball device's `balldevice_<name>_ball_eject_attempt` until it lets go, as MPF's
  `queue_relay_player` did; `queue_event_player` is `events.post_queue`.

## 0.4.19 (2026-12-31)

- **A multiball's `shoot_again=-1` gives every ball back until it's stopped** (MPF's `-1`): the
  mode ending, say. The docs say a mode's multiball is enabled before `mode_start`, so `start()`
  works there.
- **`play_sound(..., mode_end_action="stop")`**: one play's own, as MPF's `sound_player` takes.

## 0.4.18 (2026-12-31)

- **Specs: a flaky failure fixed.** The specs that copy an example machine leave out Python's
  caches, which a parallel worker could be writing as it was copied. A line in the table's docs
  is wrapped, so lint passes again.

## 0.4.17 (2026-12-31)

- **The last game's scores stay as machine variables,** MPF's `player1_score`, `player2_score`…,
  set as a game ends and kept across restarts, for attract to read; a number with no player in
  that game has none. `machine.variables.remove(name)` takes one away.
- **A carousel item can show only sometimes:** `Carousel.Item(..., will_show=lambda mode: ...)`
  is left out while it says no (MPF's conditional items).
- **Docs:** `carousel.show(index)` to jump to an item (the credits, as a coin goes in); a
  sound's `ducking` in the MPF table; `auditor.audit("events", name)` for MPF's `audit_event`.

## 0.4.16 (2026-12-31)

- **A ball save can hold the saved ball until an event,** MPF's `delayed_eject_events`
  (`BallSave(delayed_eject_events="callout_done")`): the callout finishes before the ball comes
  back. If its mode stops first, the ball is served then.
- **Actors fade in and out:** `.enters("fade", seconds=2)` and `.exits("fade")` (MPF: a `fade`
  transition). A scene of actors fades as one; `show_scene(enters=)` still only slides.
- **`self.stop_sound(track="__all__")` stops every sound on every track,** music too (MPF's
  `track_player` `__all__`).
- **Docs:** music that starts on an event is a small mode of its own (the recipe is on the
  sound page), and a film's soundtrack is a sound of its own, played at the volume it needs.

## 0.4.15 (2026-12-31)

- **Docs: [Designing the table (vuk playground)](tools/playground.md),** a page of its own for
  vukery-pg's editor: its tools (move, rotate, scale, smooth corners, erase, rubber), the parts,
  the game's flippers, ball start and drain it places, playing a ball with the plunger and the
  flipper keys, and saving.

## 0.4.14 (2026-12-31)

- **Rubbers bounce livelier than bare walls.** A table's design takes `posts:` (`at`, and
  `radius`, 0.0185 left out: a ¾" post), and a post or a wall that says `rubber: true` is
  painted navy (0, 0, 128) in its map. A ball comes off navy, and off a kicking rubber's blue,
  at 0.8 of its speed into it, and off black at 0.45, as before.

## 0.4.13 (2026-12-31)

- **`play_sound([...])` picks with the media's chance,** as a sound pool does: a spec's
  `game.random(...)` stays for the rules.
- **A lock every player shares:** `MultiballLock(..., locked_ball_counting_strategy=
  "physical_only")` (MPF's) counts what it holds and keeps it until the game ends.
- **The high score publishes `{high_score.seconds_left}`,** the time left to enter initials.
- **`Music(..., volume=0.3)`**: a share of the sound's own volume, as `play_sound`'s `volume` is.
- **`vuk it .` makes the folder you're in a machine,** keeping its files: a game moving from MPF.
  Nothing is written over, and a folder with a `config/` of its own gets no example config.
- **`machine.random.sample` and `.shuffle`** pick one `choice` an item, so a spec fixes them
  with `game.random(...)` and `vuk over` replays them.
- **`vuk what smells` reads `# smells fine` anywhere in a `def` or `class` header,** down to the
  `):` line, where `ruff format` moves it.
- **Docs:** which scene wins at the same priority, overlays over every scene, adjusters that
  multiply each other, `mode_game_started` before there's a player, `cue.plunge()` not starting a
  game, when a player variable's event runs in a spec, and what the rig leaves to a spec (drop
  targets, slingshots' pulses, ball search).

## 0.4.12 (2026-12-31)

- **`mode_will_start()`** (MPF's): a mode sets itself up there, before its handlers are added
  or anything is sent to it. Other modes' handlers of `mode_<name>_started` run before
  `mode_start()`, as in MPF, and can post events the new mode hears.
- **`flipper_cancel` says which flipper made it both:** `side`, `"left"` or `"right"`, the one
  pressed second (MPF's `triggering_switch`). The game mode's `flipper_pressed(side)` takes it.
- **Switches take `ignore_window_ms`** (MPF's): once a change posts its events, the switch's
  next changes post nothing for that long; then, if it's in the other state, that state's
  events. A ramp or orbit no longer needs a mode to keep it from counting twice.
- **A `Text` takes several lines:** a `\n` starts the next, `line_height` sizes below (MPF's
  name, 1.2 by default), and `y` is the middle of them all. The scenes page says how a text's
  `size` becomes pixels.
- **Images and videos in folders:** `assets/images/drivers/ace.png` is `Image("ace")`,
  as MPF found it. Two files of one name are refused, naming both.
- **`self.stop_sound(track="voice")`** stops every sound on a track, whichever mode played it
  (MPF's `track_player` `stop_all_sounds`).
- **A ducking turns down several tracks:** `target: music, levelup`, as MPF lists them.
- **A mode that defines one of Mode's own methods is refused, by name** (`start`, `stop`,
  `light`, `is_running`…): it broke the mode, quietly. The hooks (`mode_will_start`,
  `mode_start`, `mode_stop`, `cue`, `adjust_score`) and a built-in mode's steps are a game's.
- **A missing media file is a warning in development and test:** a sound's file, an image or
  a video that isn't there plays as a moment's silence or draws nothing, so a game whose
  media aren't in its repo (MPF games often leave them out) starts and passes its specs.
  Production still refuses it. `Sounds.load` takes the machine's config.
- **A `BallSave`'s `active_time` can be a function of the mode** (`lambda mode: 20 *
  mode.player.protection`), worked out as its clock starts.
- **Early ball saves:** `early_save_events` (MPF's `early_ball_save_events`) serves the new ball
  on an outlane, before the old one drains. A config still naming MPF's setting is told the new
  name.
- **A sprite sheet holds the frame a value names:** `.plays(columns=21,
  frame="{pit.fuel}")`, a gauge drawn in steps.
- **Shapes take values:** a line's or arc's `width`, a circle's or arc's `radius`, `x` and `y`,
  and an arc's `start` and `end`, so a ring runs down with a timer. The scenes page says how to
  make a meter of one color.
- **`self.play_sound([...])` plays one of a list** at random, `"name|3"` three times as likely:
  MPF's pools with conditions on their sounds, the list built with `if`s.
- **Docs:** an order of work for a migration (the built-in modes and attract early), light shows
  converted as their modes are, `is_running` on a name that's neither a mode nor a tag, and spec
  helpers imported as `from playing import`.
- **A ball device's `eject_events`** eject one ball on each event (MPF's name).
- **Settings vukery leaves out say what to do instead:** `eject_coil_enable_time` (a longer
  pulse) and an autofire coil's `timeout_*` settings (left out), and a volume over 1.0 (make the
  file louder).
- **Sound markers:** a sound's `markers` post events as it gets to a time in it, and
  `events_when_about_to_finish` posts `about_to_finish_time` before it ends (MPF's names). The
  media controller's `played` report says how long a sound has left (`ends_in`).
- **Two displays on one monitor:** a display's `at: [x, y]` opens a borderless window of its
  own size at that place on its monitor, instead of full screen (MPF drew both into one window).
- **A carousel is a menu too:** `seconds=None` keeps each item up until it's turned, and
  `select_on` chooses the one showing, posting `carousel_<name>_selected` (MPF's carousel mode).
- **A `Bank` lights each light its own color:** `color=["purple", "blue", "red", "orange"]`, one
  for each light.

## 0.4.11 (2026-12-31)

- **A wall can be a rail.** A wall in a
  [design](tools/table.md#drawing-the-maps-from-a-design-vuk-out) that gives `width` is
  black, that wide, along its points: a line drawn, not an outline. Without `width`, nothing
  changes.

## 0.4.10 (2026-12-31)

- **A slingshot's rubber wraps round its posts.** A slingshot in a
  [design](tools/table.md#drawing-the-maps-from-a-design-vuk-out) that gives `posts`, their
  radius, has its points at its posts' middles: `vuk out` draws its rubber round each post and
  straight between them, its kicking face on the rubber's outside. Without `posts`, nothing
  changes.

## 0.4.9 (2026-12-31)

- **[`vuk playground`](tools/table.md#editing-the-design-in-3d-vuk-playground) snaps, turns
  and resizes:** parts snap to a grid as they move, turn with R and resize with = and -, and
  the camera orbits and pans with one button, for a trackpad. The docs say so.

## 0.4.8 (2026-12-31)

- **[`vuk playground`](tools/table.md#editing-the-design-in-3d-vuk-playground) adds parts
  from a palette:** a part chosen along the bottom of the window (or with 1 to 9) follows the
  mouse, and a click places it. The docs say so.

## 0.4.7 (2026-12-31)

- **vukery-pg is [on GitHub](https://github.com/vukery/vukery-pg):** the docs and
  `vuk playground`, when the editor is missing, give its install line
  (`uv add --dev "vukery-pg @ git+https://github.com/vukery/vukery-pg@main"`) in place of a
  folder beside the game.

## 0.4.6 (2026-12-31)

- **`vuk out` draws a table's maps from its design.** `assets/table/design.yaml` lists the
  table's parts by name: walls, slingshots, pop bumpers, targets, drop targets, rollovers,
  spinners, gates and ramps, with the outline. `vuk out` paints each level's map in the colours
  [balls on the playfield](tools/table.md#drawing-the-maps-from-a-design-vuk-out) read, so a
  map no longer has to be painted by hand. Comet Chasers' table, written as a design, draws
  the same maps as its script, pixel for pixel.
- **`vuk playground` edits the design in 3D,** in
  [vukery-pg](tools/table.md#editing-the-design-in-3d-vuk-playground), installed beside
  vukery: parts dragged, added and removed over the playfield's picture, undone, and saved with
  their maps. vukery finds the editor by its entry point, `vukery.playground`.
- **vukery is typed** for the tools that use it (`py.typed`).

## 0.4.5 (2026-12-30)

- **The docs caught up:** a page's "What works" box (it said "0.2.x") no longer calls built
  things later: add-a-ball, sprite sheets, shaders, shapes and sounds in shows. Lights' priority
  stack, the home page's shows (Python, not YAML), FAST Retro and the five example games are as
  they are.

## 0.4.4 (2026-12-30)

- **A shader's own defaults, every time:** a value an actor's `values=` leaves out is the
  shader's own default (`uniform float brightness = 1.0;`). Before, it was whatever the last
  actor drawn with that shader gave it, as the graphics card keeps it: Grand Prix's pit went
  dark after a picture had arrived dimmed.

## 0.4.3 (2026-12-30)

- **`vuk what smells` follows a mode's classes all the way down** for its cue: a mode built on a
  class built on one with a `cue` is cued too, so it's no longer listed as one `vuk me` can't
  cue.

## 0.4.2 (2026-12-30)

- **A text's shadow:** `Text(shadow_offset=2)` draws a copy of it under it, so many of the
  display's pixels down and to the right, in `shadow_color` (black unless you say), so it stands
  out over a picture of many colors. It goes under an outline too. Grand Prix's apron puts one
  under its pixel font.

## 0.4.1 (2026-12-30)

What Swords of Vengeance drew with shaders of its own, images now do:

- **Numbers from values:** an actor's `x`, `y` and `opacity`, a text's `size`, and the
  `width` and `height` of images, videos, shaders and placed scenes can be published values
  (`x="{battle.knight_x}"`), so a mode moves, sizes and fades them with `self.publish`. A
  scene placed at a value shakes with all it holds. See
  [Numbers from values](media/scenes.md#numbers-from-values).
- **`opacity=`** on texts, images, videos, shaders and placed scenes.
- **Images turn, tint and fill:** `rotation=` (degrees, about `pivot=`), `tint=` (a color
  its own are multiplied by) and `shown=` with `shown_from=` (a meter: part of the picture,
  from a side, not squashed).
- **Sprite sheets:** `Image("puff").plays(columns=6, rate=24)` shows the pictures side by
  side in a file one after another, once, again and again (`will_repeat`) or there and back
  (`will_return`). See [Sprite sheets](media/actors.md#sprite-sheets).
- **Looping videos:** `Video("waves", will_repeat=True)`.
- **Handing the machine over:** `self.take_switches(handler, sharing=...)` sends every switch
  change to a mode's handler instead of the machine's devices and modes, and stops ball search;
  `self.give_switches_back()`, or the mode stopping, gives the machine back as at power-on, with
  `machine.collect_balls()` sending a ball left in a hole home. Swords of Vengeance had to reach
  into vukery to play its original ROM this way. See
  [Handing the machine over](modes/handing-over.md), with a recipe for running another program
  from a mode.

## 0.4.0 (2026-12-30)

- **A media port in use is one line, not a traceback:** `vuk me` and `vuk us` say the port is
  taken, by which process and in which folder (from `lsof`), and how to go on (close it, or set
  `media: port:`). Another `vuk me` left running was the usual reason.

- **`playfield_active` and `unexpected_ball_on_playfield`** are posted, as MPF's playfield posts
  them: when a playfield switch shows a ball is loose while none was counted, and then if none
  was on its way.

- **Lights take `tags:`,** as MPF's do: each tag is a light group of the lights with it, in config
  order, so `self.light("gi", "white")` and a show's columns take it as they take a group.

- **Scenes take color names,** as lights do: `Text(color="white")`, `Circle(color="orange")`
  (MPF's names, the web's). They're sent as hex, so the media protocol is unchanged.

- **`vuk what smells` names MPF's YAML for what's Python** (a YAML show in a mode, `ball_saves:`,
  `ball_holds:`, `multiballs:` or `player_vars:` in the config), **and a class named for a part
  vukery has** (`Shot`, `Counter`…) or for an MPF engine its parts replace (`Timer`,
  `ShotGroup`, `Accrual`…). Agents migrating games wrote both and called them done.

- **A show's step can let a light go,** as MPF's `stop` does: `lights={"l_match": "stop"}`, so
  what's under the show shows again before the show ends.
- **The shows page says to convert each MPF YAML show to an `@show`,** with one converted.

- **Coming from MPF says how to move a game's screens and logic:** account for every screen,
  animation, video and effect in the old media controller; shows, ball saves and multiballs
  become Python; MPF's logic blocks come from parts. A new machine's `AGENTS.md` says the same,
  and that a game nobody has seen in `vuk me` isn't done.

- **Rules from parts has MPF's timer with its control events,** as a small mode, and rows for
  `shot_groups:` that rotate, `shot_profiles:` with more states, `accruals:` and `counters:`.

## 0.3.10 (2026-12-30)

- **FAST Retro on WPC isn't accepted yet:** `fast: net: controller:` takes `nano`, `neuron` or
  `sys11`. `wpc89` and `wpc95` are refused with a message saying they come with the first vukery
  game on a WPC machine. MPF's Retro scenario runs as `sys11`.
- **Swords of Vengeance is named as the proof** of System 11 support, on the System 11, FAST and
  home pages, as [COMBAT](https://github.com/deathsave/combat) is for the Nano and Grand Prix
  for OPP boards. It has run on the machine on vukery, so the docs no longer say Retro hasn't
  run a real machine.
- **The System 11 overlay is vukery's own code now:** reworked from MPF's, it's checked like the rest
  of vukery (types, lint, size rules), with what it does unchanged.

## 0.3.9 (2026-12-29)

- **FAST Retro controllers and Williams System 11:** `fast: net: controller:`
  `sys11`, `wpc89` and `wpc95` (ported from MPF's Retro communicator and number
  maps), System 11 switches (`s11`, `DIP3`…), coils (`c01`, `flrm`…) and matrix
  lamps / GI strings (`subtype: matrix` with `L1:`, `subtype: gi` with `GI:`,
  `gi_hz` and `lamp_hz` settings). And `system11:` runs MPF's A/C relay overlay
  (`System11OverlayPlatform`) on FAST: `c01a` / `c09c` coil sides, mode 25
  virtual relay switch (`set_relay`) or timed switching, and prefer-side events
  and queues. MPF's `queue_c_side_while_preferred` is
  `will_queue_c_side_while_preferred`. See
  [System 11](hardware/system11.md), which also shows MPF's `digital_outputs:`
  and `diverters:` as Python modes, as [COMBAT](https://github.com/deathsave/combat)
  and [Grand Prix](https://github.com/deathsave/grand-prix) do.

## 0.3.8 (2026-12-28)

- **The home page names Godot** as the game engine a pinball machine shouldn't need for simple
  a/v, and Kivy as the UI toolkit, instead of saying Kivy has issues.

## 0.3.7 (2026-12-28)

- **Shaders:** `Shader("storm")` draws `assets/shaders/storm.frag`, GLSL written as Shadertoy's
  are (a `mainImage`, with `iTime`, `iResolution`, `iChannel0`…), so Shadertoy's run as they are.
  Its own uniforms come from `values=`, numbers or live values (`"{radstorm.flash}"`), and it can
  read an image as `iChannel0` (`picture=`). vukery checks each one has a `mainImage` when the
  machine starts; one that doesn't compile is logged and isn't drawn. `game.shaders()` names the
  shaders on a display. The hurry-up in `examples/display` turns rays behind its worth. See
  [Scenes](media/actors.md#shader). Fallout's two Godot shaders, ported, are in the specs.
- **Shapes:** `Line`, `Polygon`, `Circle` and `Arc`, named after Godot's drawing calls: points
  are fractions of the scene, sizes of its height, and an 8-digit color sees through. A line
  through many points is mitred at its corners. `game.shapes()` names those on a display. See
  [Scenes](media/actors.md#shapes-line-polygon-circle-arc).
- **`.appears(after=, seconds=, fade=)`** on any actor: it shows up partway into its scene,
  for a while, fading out at the end. Its moves and blinks, and what's inside a scene that
  appears, count from then.
- `examples/display` strikes lightning over the score on the right sling: forked bolts of
  glowing lines, one after another, each flashing, flickering and fading.

## 0.3.6 (2026-12-28)

- **A built-in mode's subclass shows its own scenes:** its `scenes` are defined along with its
  look's. A match subclass's own scene was refused as not defined.
- **`vuk you --entirely` hunts every outcome any spec has at a place,** when one line picks from
  different choices in different specs (a word picked from words picked at random). It stopped
  with a `KeyError`.

## 0.3.5 (2026-12-27)

- **Comet Chasers' lower third:** each outlane runs under its apron to the trough, as on a real
  machine, in place of a portal from the outlane to the drain. The outlanes are wider too: a
  ball didn't fit down them.

## 0.3.4 (2026-12-27)

- **Screenshots:** `await machine.media.screenshots()`, from `vuk with`, saves every window (`vuk
  me`'s too) as a PNG in `data/screenshots/`, so a coding agent can see the game it's playing. A
  new machine's `AGENTS.md` says so. Two new media messages, `screenshot` and `screenshots`.
- **A show step's scenes stay up until a later step shows its own,** which take their place (as
  MPF's slides in a show do), not until the show stops: a slideshow is a step for each scene.
- **[`llms-full.txt`](https://vukery.com/llms-full.txt)**: every page of the docs in one file,
  with the API reference as text (each class's signature and each member's), for coding agents,
  and an index, [`llms.txt`](https://vukery.com/llms.txt). Both are written as the site's built.
  A new machine's `AGENTS.md` points to them.
- **A jam switch listed in `ball_switches` too, as MPF lists it, counts once.** A trough of three
  with its jam switch in both read as five balls.
- **A bank's, counter's or ladder's player variable is there from the player's first ball**
  (`"..."`, `0`), not only once it first changed.
- **A lock that holds every ball in the machine:** the last ball locked, with none left in the
  trough to replace it, isn't asked for. It's still the ball in play, so the multiball lets it go
  with the others. A lock of three on a three-ball machine kept one ball, and sent the next
  drained ball back out.
- **The last game's scores, in attract:** `{players[N].score}` stays the last game's until the
  next game's first player, as MPF's `player1_score`… machine variables do.
- **`vuk it NAME --font FONT`** makes the machine with that font, where it said "not both".
- **Docs an agent moving Fallout needed:** every switch and light gets its place in
  `config/dashboard.yaml`, written by hand from the playfield picture if need be (in the
  conventions and a new machine's `AGENTS.md`), and MPF Monitor's `y` runs the other way; MPF's
  timing for a show step with no `duration`; and what `controller: neuron` does now.
- **The ball devices page says what `is_mechanical_eject` does,** as MPF's `mechanical_eject`: a
  scoop with a coil still kicks out a ball that lands in it; only a ball served for the player
  waits for them.

## 0.3.3 (2026-12-27)

- **[Rules from parts](modes/rules.md),** a new page: MPF's logic blocks as recipes from
  vukery's parts, each from a game that runs it (timers and hurry-ups, both flippers held, shots
  in a row, combos, spinners, chimes, gates held by a coil, achievements, chance), with specs for
  the ones no game runs yet.
- **Comet Chasers' comet is a state machine:** dark, lit, then storming, each state its own
  keyed show, and the meteors knocked down in the storm add a ball (`AddABall`).

## 0.3.2 (2026-12-27)

The parts that play something take a show for it, and `ExtraBall`'s `collected_by` is `hit_by`.
**0.3.1's names still work,** each turned into its show (`sound="whoosh"` plays
`sound("whoosh")`), so no game has to change yet; 0.4.0 drops them. Each change:

- **`Shot`** (MPF's `shots:`): lit on events, hit by switches or events while it's lit, for
  `lasts` seconds or until it's hit, missed on `unlit_on`'s events, with a `show` while it's lit,
  kept for the player with `is_persistent`. `<name>_lit`, `<name>_hit`, `<name>_missed`. A
  subclass changes what a hit gives (`hit(shot)`). `SkillShot` and `ExtraBall` are shots now, each
  keeping its own rules and events; a skill shot also posts `<name>_lit`.
- **`ExtraBall("s_scoop", lit_on=...)`:** `collected_by` is `hit_by`, as every shot's is, and an
  extra ball takes a `show` to play while it's lit.
- **`BallSave(show=...)`** in place of `light`, `light_color` and `light_flash`: it plays while
  the clock runs, twice as fast for the hurry-up. `light="l_shoot_again", light_flash=0.2` is
  `show=flash("l_shoot_again", every=0.2)`.
- **`Carousel(show=...)`** in place of `sound`: `sound="whoosh"` is `show=sound("whoosh")`.
- **`Prize(..., show=...)`** in place of `sound` (a plain tuple's third item is its show), and
  **`Mystery(show=...)`** for its tick (`sound("mystery_tick")`, vukery's own, by default).
- **The built-in modes' looks play shows:** `Moment(scene, seconds, show=...)` (tilt, credits),
  `Match.Look(show=...)` and `Replay.Look(show=...)`, in place of their `sound`. A moment's third
  argument is its show, and a sound's name there is that sound, as in 0.3.1:
  `Moment(danger, 0.75, "tilt1")` is `Moment(danger, 0.75, sound("tilt1"))`. A scene a mode shows is still a scene, and bonus's and
  high score's `music` is still music.
- **`sound(name)`** in `vukery.shows`: a show that's only a sound, for a part's `show`.
- **State machines,** on [Groups, banks and ladders](modes/groups.md#state-machines): in a line,
  a `Ladder`; branching, a player variable, `match` and a keyed show.
- **Shows play sounds, scenes and other shows:** `step(sounds=..., scenes=..., shows=...)`. A
  sound plays out; a scene (one of the mode's) and a show last until the show stops, is replaced,
  or its mode stops. So one `@show` says everything a moment does.

## 0.3.1 (2026-12-27)

- **`AGENTS.md`, for any coding agent:** `vuk it` writes a new machine's notes for agents as
  `AGENTS.md`, the name most of them read, with `CLAUDE.md` a link to it for Claude Code. vukery's
  own are `AGENTS.md` too. A machine made before can do the same: `git mv CLAUDE.md AGENTS.md`,
  then `ln -s AGENTS.md CLAUDE.md`.
- **The [API reference](reference/api/index.md) says more:** each page opens with a table of what's
  on it, a line each, from the guides' words where a section is about it, or its docstring. Each
  class has the example its guide introduces it with, a link to that section, and the events it
  posts; signatures show their types; and a member described above (a ladder's, as its mode runs,
  are a counter's) is linked, not repeated. All of it is written from the guides and the code as
  the site is built.

## 0.3.0 (2026-12-27)

- **`vuk up` and `vuk down`, `vuk on` and `vuk off`:** `vuk up` sets a desktop Linux machine up to
  run the game from boot (what `vuk on` did), and `vuk down` takes it away (`vuk off --remove`).
  `vuk on` and `vuk off` start and stop the game, under `vuk up`'s service or vukery-os's
  (`vukery`): with the game running, `vuk on` restarts just the game, as RESTART in maintenance
  does, leaving the service as it is. On vukery-os, `vuk up` and `vuk down` say the system runs
  the game, and do nothing. The planned `vuk up` terminal view is dropped: `vuk me --from` watches a
  running machine.
- **Events two things post,** in `vuk what smells`: two things whose names make the same event (a
  bank and a counter both named `lanes` post `lanes_complete`), or one that makes an event vukery
  posts itself (a mystery named `extra_ball` posts `extra_ball_awarded`). It knows what each kind
  of thing posts from `vukery/event_names.py`, which reads every event vukery posts from its
  code; a spec keeps the two in step.
- **`volume=` multiplies a sound's own volume** (`play_sound`, `set_sound_volume`), up to full,
  instead of replacing it: `0.5` is half as loud as the sound is in `sounds:`, `2` twice. A game
  that played a sound at a volume of its own needs its number divided by the sound's (an
  idea from [mpf-mc #333](https://github.com/missionpinball/mpf-mc/pull/333)).
- **A lock that lets every ball out on one pulse** (a post that drops): each ball that leaves
  with the one ejected is the next eject waiting to the same place, on its way. Before, the
  rest waited for balls that had gone, a ball was posted missing, and the next ball locked was
  kicked straight out (as [MPF #2099](https://github.com/missionpinball/mpf/pull/2099) fixes).
- **A ball device that gives up** (`max_eject_attempts`) keeps its ball: where it was going no
  longer counts it as on its way ([MPF #2023](https://github.com/missionpinball/mpf/pull/2023)).
- **FAST: noise on the line no longer stops the game.** A reply that isn't text, once
  connected, is logged and dropped, and the replies after it are still read
  ([MPF #2051](https://github.com/missionpinball/mpf/pull/2051)).

## 0.2.35 (2026-12-27)

- **An [API reference](reference/api/index.md),** apart from the guides, as MPF's docs have:
  every class, function, method, property and setting a game can use, rendered from their
  docstrings by mkdocstrings, and an [Events](reference/api/events.md) page: every event vukery
  posts, and the pages that describe it. Its pages are written from the code as the site is built
  (`scripts/api_reference.py` says what's public, and what only vukery calls), so they can't fall
  behind.
- **The docs' coverage:** `uv run python scripts/docs_coverage.py` reports it, as code coverage
  does, and fails below a floor. Everything public has a docstring and is named on its page in
  the guides, every event vukery posts is named in the docs (11 weren't: multiballs' and ball
  devices' events have tables now), changes since the last tag have a changelog entry, and all the
  code's docstrings stay above their share now (55%). The specs run it, and so does CI, which
  builds the site too (`.github/workflows/docs.yml`).
- **Settings have docstrings:** Mode's (`priority`, `start_on`, `player_vars`…) and each
  built-in mode's own (`Bonus.entries`, `Tilt.settle_time`…), in place of comments, and each
  built-in's `Look` has one; `HOLD` too. A spec checks each has one, and that it's named on its
  page (`HighScore.Entry` and `Maintenance.Look` are now).

## 0.2.34 (2026-12-27)

- **The whole public API is described:** a spec (`tests/test_public_api.py`) checks that
  everything a game imports from `vukery`, `vukery.shows`, `vukery.media.scenes`, `vukery.modes`
  and `vukery.testing`, and every public method and property of it (a part's too, as its mode
  runs), is in code on its page, and has a docstring. 87 docstrings were missing, written now:
  the expectations, the parts as their modes run, the devices and the built-in modes. Now
  described on their pages: a ball hold's `release_all()`, `release(n)`, `release_one_if_full()`,
  `reset()`, `disable()`, `is_full()` and `remaining_space`; a ball save's `disable()` and
  `is_unlimited`; a multiball's `disable()` and `reset()`; a skill shot's `light()` and
  `unlight()`; and in specs `game.is_playing()`, `game.serial_port()` and `to_have_written()`.
- `vukery.shows` no longer exports `Show` and `Step`, and `vukery.media.scenes` exports only
  `Scene`, `Text`, `Image`, `Video` and `scene`: the rest is vukery's own (still importable).

## 0.2.33 (2026-12-26)

- **Carousels:** `Carousel(scene, Carousel.Item(scene, seconds=…, value=…), …, next_on=…,
  back_on=…, sound=…)` on a mode shows scenes in turn and goes round again; the flippers turn
  it either way, each scene sliding in from that side. `carousel_<name>_showing` (`index`,
  `value`) as each shows. Grand Prix's tips between games use one.
- The mystery award's scenes spin past in a reel now, not a carousel: the word's for this.

## 0.2.32 (2026-12-26)

- **Multiball locks keep their balls in a game of one,** from ball to ball, until the last ball
  ends, as MPF's do; with more players they let them go as each ball ends, as before.
  `MultiballLock(will_keep_balls=False)` lets them go each ball. `multiball_locks:` in the config
  is off the list: a mode's config is its class.

## 0.2.31 (2026-12-26)

- **Passing a high score mid-game:** the high score mode posts `high_score_passed` (`category`,
  `place`, `label`, `name`, `value`, `player_num`) when a player gets past a place on a table as
  it stood when the game started: once a place, the best of several at once, never on a tie.

## 0.2.30 (2026-12-26)

- **Extra balls** (MPF's `extra_balls:`): `ExtraBall(lit_on=…, collected_by=…, max_per_game=1)`
  on a mode, lit for each player until it's collected, `light()`, `collect()` and `award()`,
  with MPF's events.

## 0.2.29 (2026-12-26)

- **Info lights**, an optional built-in mode (MPF's `info_lights:`): the backglass's lights for
  the ball, the players, whose turn it is (`up_<n>`), shoot again, tilt, game over and the match.
  A game's own look in `show_game_over`, `show_tilt` and `show_tilt_warning`.

## 0.2.28 (2026-12-26)

- **Add-a-ball:** a running multiball takes more balls, on `add_a_ball_events` or
  `self.multiball.add_a_ball()`, with MPF's `add_a_ball_shoot_again` (5s), hurry-up and grace
  period; on a mode, `Multiball(add_a_ball=AddABall(on=…, balls=…, shoot_again=…))`.
  `balls_added` says how many each time, and `multiball_<name>_ball_added` is posted.
  `start_or_add_a_ball_events` too.
- **The status page says "Not yet:"** for what comes later, and that `vuk me` is a window, not a
  browser page.

## 0.2.27 (2026-12-26)

- **A mode's multiball stops it as it ends,** so a multiball mode needs no
  `stop_on = "multiball_<name>_ended"`; `Multiball(..., will_stop_mode=False)` keeps one going.
- **No class is called something-`Mode`:** `vuk what smells` lists one (every mode is a mode).
  vukery's `BuiltInMode` is `BuiltIn`.

## 0.2.26 (2026-12-26)

- **Ladders go either way, and light or put out:** `is_going_down=True` takes the steps from
  the top light down, and `will_unlight=True` starts them all lit and puts one out each step
  (a countdown). `<name>_advanced` says how many are `left`, and so does `ladder.left`.
- **Counters:** `Counter(5)`, or a name for each step, counts like a ladder with no lights: the
  same events, each player's own count.
- **Step names, and a game's own look:** `steps` names each step (`step_name` in the events). A
  game's own counter or ladder shows its progress its way in `shown(counter)`, and a ladder lights
  each step in its `color_of(step, name, ladder)`.
- **Words for switches,** on the conventions page: the ball **hits**, a spec or a click **taps** or
  **holds**, a person **presses** a button. `vuk me`'s switch list says `click: tap · long click:
  hold` (it said `click: press`, though a quick click taps).
- **A switch goes active, not "closes",** in the docs, docstrings, comments and `vuk what audits`
  ("switches that haven't gone active in 10 games"): an NC switch opens when it's active.
- **Skill shots:** `SkillShot(hit_by, lasts=...)` on a mode: lit by the ball's launch only (not a
  ball save's or a multiball's, and again if it rolls back), or by `lit_on`'s events before it;
  `<name>_hit` and `<name>_missed`, `will_block`, a `show` while it's lit. Missed when the ball hits
  another playfield switch first, unless `hits_before` allows it.
- **Multiball locks:** `MultiballLock(devices, balls=1, reset_on=...)` on a mode, a ball hold
  that counts each player's balls locked (`player.<name>_locked`), replaces each with another to
  play on, and is full at `balls`, the player's count kept when the balls are let go. A
  `Multiball`'s `ball_locks` takes the balls it holds first.
- **A ladder's player variable is its count:** setting it from a spec or a cue moves the ladder
  there, lights and all (it kept its own count, and showed the old one).

## 0.2.25 (2026-12-25)

- **Banks of drop targets with one switch for them all** ([COMBAT](https://github.com/deathsave/combat)'s B.O.M.B.S.), under the table
  section's `banks:`: each patch of magenta painted nearest the switch a target, or one long
  patch cut into `targets`. Each that drops closes the switch a moment, the last closes
  `all_down`, and `reset_coil` raises them, by itself if it's an autofire coil's.
- **A painted drop target comes back up** when its reset coil fires (it stayed down), and faces
  the floor, its face at the front of its paint.
- **A shooter lane launches its ball only with an auto-kicker** (an `eject_coil`), or if its
  device says `is_auto_launch: true`; without, only the plunger shoots it.
- **The ball is smaller:** 0.044 widths across, from 0.0525.
- The dashboard's pictures of [COMBAT](https://github.com/deathsave/combat) and Grand Prix, mid-game, with balls on their tables.

## 0.2.24 (2026-12-25)

- **Spinners are painted green alone** in a table's map (green beside red is still a one-way
  gate): the nearest switch becomes a spinner, no `is_spinner` needed. A ball through it spins
  it as fast as it crosses the blade, slowing to a stop, its switch closing once a spin: a hard
  shot about 25 times, a soft one once, and a crawling ball not at all. Comet Chasers' scope
  has one.

## 0.2.23 (2026-12-25)

- **[The dashboard's page](tools/dashboard.md) catches up:** the window's own keys (F2 to F5,
  F11, the plunger, nudges and flippers), balls on its playfield, the table's flippers, and
  what watching a machine leaves out; Grand Prix's picture taken again, with balls in play.
  `scripts/dashboard_screenshot.py` draws the table, and `--ball X,Y` puts one on it.

## 0.2.22 (2026-12-25)

- **The table draws on Linux too.** Where OpenGL won't make a sprite's mipmaps (Mesa's, on a
  virtual screen), the ball and flippers are drawn without them, and F5's map is read by
  Pillow, as F2's is, so a map in any of PNG's kinds shows the same everywhere.

## 0.2.21 (2026-12-25)

- **[Balls on the playfield](tools/table.md) in `vuk me`.** A game with a map for each level in
  `assets/table/` has balls that roll on its picture: flippers that hit like flippers, the
  plunger (enter), nudges (the arrow keys) and the tilt bob, balls dragged and thrown with the
  mouse, a shift-click for a new one. They close the switches they roll over and drain into the
  trough, so a whole game plays with the flipper keys.
  - **Levels and plastics:** a ramp or an upper playfield is a level of its own, with portals
    between them; `<level>_over.png` is drawn over that level's balls.
  - **Painted in the map:** black walls; green beside red a one-way gate, red alone a gate shut
    both ways; blue a rubber that kicks (slingshots, pop bumpers); yellow a stand-up target;
    magenta a drop target; cyan a rollover. Each patch belongs to the switch placed nearest.
  - **Gates a coil opens** (`gates:`): a loop gate or diverter, open both ways while its coil's
    on.
  - **The `table:` section** lives in `config/environments/development.yaml`: specs play it too,
    and production's config may not have one. A section that places no flippers gets vukery's
    two, to drag into place.
  - **F2** shows each level's map over the picture, **F5** the map as it's painted, half
    see-through, to drag each switch onto its paint, **F4** hides the plastics, and **F3**
    edits the table: flippers, ejects and gates, saved as you let go.
  - **`pace`:** `vuk me` plays the table at 0.8 of real time by default, which a screen can
    follow.
- **[Comet Chasers](getting-started/examples.md#examplescomets)** (`examples/comets`): a whole
  table to play with balls, its art and maps drawn by one script, every paint in its map, a ramp
  a level up, a multiball, a ladder and a timed mode.
- **`vuk me` opens full screen** with `is_full_screen: true` in `config/dashboard.yaml`, and
  F11 goes full screen or back; on a Mac, as the green button does, a desktop of its own.
- **`vuk me` draws an even 60 frames a second.**

## 0.2.20 (2026-12-24)

- **A [mystery](modes/mystery.md)'s prize without a scene is MYSTERY,** in the game's font: on
  the wheel as it spins, and what it lands on, up for 3 seconds like any prize's scene. The
  word's scene is `<name>_mystery`.
- **`vuk with` remembers what was typed at its prompt,** in the game's `data/vuk-with-history`:
  up brings it back, in the next `vuk with` too.

## 0.2.19 (2026-12-24)

- **A [mystery](modes/mystery.md) says how it slows,** with `slows=`: `"late"` (the default:
  fast for a couple of seconds, then it brakes), `"evenly"`, `"early"`, or a function. It
  starts a lot faster too, a scene each 0.03 seconds.

## 0.2.18 (2026-12-24)

- **A [mystery](modes/mystery.md)'s spin is in time with its sound:** each scene ticks as it
  arrives in the middle of the display (0.15 seconds apart at first, slowing evenly to 1
  second), and the prize's sound plays as its scene arrives. The prize's scene stays up for 3
  seconds, not 2.

## 0.2.17 (2026-12-24)

- **[Mystery awards](modes/mystery.md):** `Mystery(Prize(...), ...)` on a mode gives one of
  its prizes by chance: each is what it adds to the player, its event, and the sound and scene
  it plays. Prizes have weights; landing on one it can't give (`can_award`), or on the last one
  when it can't repeat, gives the next in the list. `spin()` spins for 5 seconds first, like
  a wheel, fast at first and slowing evenly to a stop: it ticks (vukery's own prize-wheel peg)
  and the prizes' scenes slide past in a carousel (the word MYSTERY when they have none). It
  awards once it lands (`spins_for=0`: at once). Specs fix the prize by its event, `game.random("mystery_big_points")`.
- **vukery has a sound of its own,** `mystery_tick`; a game's file by that name plays instead.

## 0.2.16 (2026-12-24)

- **The docs are in the sidebar's order, and every old address still lands.**
  [Testing](testing/index.md) is a section of its own (running specs,
  [writing them](testing/writing-specs.md), [examples](testing/examples.md)),
  [Hardware](hardware/fast.md) is apart from [Running a machine](running/index.md),
  which starts with vukery-os and now holds settings, audits and logging, and the
  [configuration reference](reference/config.md), [status](reference/status.md),
  versions and machines are under Reference. [`vuk what survives`](tools/survives.md)
  has a page with the other tools, and the status page follows the sidebar.
- **Pages that were missing a part:** how a mode [logs](running/logging.md#from-a-mode),
  `game.is_flashing` in specs, and when the auditor counts and writes its file.
- **macOS's specs run weekly, and by hand,** not on every push: a Mac GitHub doesn't find
  can't fail a commit.

## 0.2.15 (2026-12-24)

- **[`vuk what smells --strict`](tools/smells.md#in-ci)** fails (exit 1) when a class, function
  or list of parameters is past Sandi Metz's rules and doesn't say why (`# smells fine`), so a
  game's CI can hold it to them. The other smells stay advice.

## 0.2.14 (2026-12-24)

- **vukery keeps to Sandi Metz's rules itself,** as it holds games to them: every class of 100
  lines of code at most, function of 10 steps and 4 parameters, CobraPin's and FAST's platforms
  included, each doing the same as before (FAST's, checked against the old code on thousands of
  random runs). Only FAST's expansion boards, which vukery doesn't run yet, are as MPF had them.
- **macOS's specs run on their own** in CI, so a busy GitHub Mac doesn't fail Platforms.

## 0.2.13 (2026-12-24)

- **High score's initials can be undone:** after the letters come BACK, which takes the last
  one off, and END, which finishes, as on MPF-MC's `text_input`. The third letter no longer
  finishes by itself: only BACK and END are left then, on END, so start once more signs it.
  A game's own specs that sign with three starts need a fourth.

## 0.2.12 (2026-12-23)

- **[`vuk what weighs`](tools/weighs.md):** about how much memory a game takes on vukery-os,
  from its assets as the displays hold them (pictures decoded and on the graphics card, sounds
  decoded, each video's `ffmpeg`) and what every game takes besides, measured on Grand Prix. It
  says what computer that wants, and lists pictures and videos bigger than the largest display
  draws them. `--trim` makes them that size.
- **`displays:` `is_hidpi`** (default `false`): twice the pixels along each side, as Apple's
  Retina screens have. Its pictures can be twice the display's size.
- **The displays don't load `vuk me`'s artwork** (`assets/images/playfield` and `backbox`)
  unless a scene shows it: about 17 MB less on Grand Prix.

## 0.2.11 (2026-12-23)

- **`vuk what smells` holds a game to [Sandi Metz's rules](tools/smells.md#sandi-metzs-rules):**
  a class of 100 lines of code at most, a function of 10 steps (statements, so a call laid out
  one argument a line is one), and 4 parameters. They replace the 300-line mode. vukery holds
  itself to them too: what's past them today is listed, to be fixed, and nothing new can be.

## 0.2.10 (2026-12-23)

- **A game ends once its modes have stopped:** `game_ended` comes after every game mode's
  `mode_<name>_stopped`, so what a mode does as it stops, and what others do as they hear it, still
  has `machine.game`. Before, maintenance entered mid-game (`Game.abandon`) cleared the game first,
  and a mode that looked at it as another stopped (Grand Prix's locks, as Green Flag stopped) failed
  and took the game down. A game's normal end waits the same way, for modes that last the game.

## 0.2.9 (2026-12-23)

- **The loading screen ("brace for vukery…") stays up for a second at least,** not 3: a machine
  is ready 2 seconds sooner. vukery-os boots to the same screen, so it's been up a while already.

## 0.2.8 (2026-12-22)

- **A game's scores stay up for 10 seconds after it ends,** before attract starts: the new core
  mode, [final scores](modes/built-in/attract-and-game.md#final-scores) (`scores_for`), runs from
  `game_ended`, then posts `final_scores_ended`, which is what starts attract now. Start still
  starts a game meanwhile. Something between games that isn't over the scores can start on
  `mode_final_scores_started` too. A game with a mode of its own named `final_scores` changes
  it with a subclass of `vukery.modes.FinalScores`.

## 0.2.7 (2026-12-22)

- **A drop target that's down at power-on is down.** Drop targets and banks read their switch
  as they were made, before the boards had said how their switches were, so one down from
  power-on was taken for up: Grand Prix's Pure Evil target, down until Pure Evil, never came up
  (its reset only raises a target that's down), and didn't drop as the ball ended. They read
  them again once the boards have, as ball devices do (`machine.baseline_devices()`), and
  `game.at_power_on("s_dt1")` starts a spec with one down.

## 0.2.6 (2026-12-22)

- **Attract starts only once what's been written is on the disk** (`sync`, on a machine): attract
  says it can be switched off at the wall. Grand Prix, switched off in attract after an UPDATE,
  had lost what the update installed.

## 0.2.5 (2026-12-22)

- **UPDATE puts what it installed on the disk before it says it's done** (`sync`). Grand Prix,
  switched off at the wall soon after an UPDATE, came back with vukery's files empty, and
  `uv run` wouldn't start it. vukery-os 0.0.9 also writes within a second or so, not 30.

## 0.2.4 (2026-12-22)

- **The machine starts sooner.** Its decoded sounds are kept, in `~/.cache/vukery/sounds/`, for
  the next start ([Sound](media/sound.md)): Grand Prix's 243 took 85 s to decode on its Celeron,
  so the displays gave up waiting after 30 s, and 0.3 s once they're kept. Its config is read
  with PyYAML's C parser (0.23 s to 0.03 s there), and vukery's version from its metadata file
  (a third of a second less for each process).
- **UPDATE compiles what it installs** (`uv sync --compile-bytecode`), so the next start doesn't.

## 0.2.3 (2026-12-22)

- **CobraPin:** when the kernel's `cytherm` driver (a USB thermometer's, with the same USB ID) has
  the legacy OPP boards, so they have no serial port, the error says so and how to free them,
  instead of asking whether they're connected. vukery-os 0.0.8 keeps it away from them from the
  start of boot ([CobraPin hardware](hardware/cobrapin.md)).

## 0.2.2 (2026-12-22)

- **`vuk what survives`:** each function in `modes/` broken in turn (a `return` at its top), in
  a copy of the game, and the ones no spec notices or runs. See
  [Testing a game](testing/index.md#finding-what-isnt-specced).

## 0.2.1 (2026-12-22)

- **Specs can wait, play a game out and place balls at power-on:** `game.wait_for(lambda: ...)`,
  `game.play_out()` (each ball plunged and lost, each high score signed, until the game is over)
  and `game.at_power_on("s_hole", empty=["s_trough3"])`. See
  [Testing a game](testing/writing-specs.md#actions).

## 0.2.0 (2026-12-22)

Games need the new names: the last table in
[Coming from MPF](getting-started/coming-from-mpf.md) has each old and new one.

- **State reads like a question:** a mode's `is_active`, `is_starting` and `is_stopping`; the
  game's `is_tilted`, `is_slam_tilted` and `is_ending`; `is_enabled` on coils, flippers,
  autofire coils, ball saves, ball holds, multiballs and ball search; a drop target's or bank's
  `is_complete`; a ball save's `has_timer_started`; a multiball's `is_shooting_again`; ball
  search's `is_searching` and `is_blocked`; a running show's `is_stopped` and `is_paused`; a
  queue's `is_waiting`.
- **Old names say the new one:** reading `mode.active` is an error that says it's `is_active`.
- **[Testing a game](testing/index.md) says how specs are written:** a file for each
  feature, each mode on its own, a few whole games, and how to find what isn't specced; with an
  example of each kind of spec.

## 0.1.2 (2026-12-21)

- **CobraPin:** no "No answer from board(s) []" warning when every board answered just as a poll
  timed out (a busy moment, like a game starting).

## 0.1.1 (2026-12-21)

- **Start acts as it's let go:** attract starts a game, and a game adds a player, when start is
  let go (`start_released()`); `start_pressed()` is the press. So maintenance's combo works in
  any order, and a start press that had both flippers down with it starts nothing.
- **Attract waits for maintenance:** it stops as maintenance opens and starts again as it
  closes, so nothing plays under the menu (`Maintenance.is_in_use`).

## 0.1.0 (2026-12-20)

Games written for 0.0.x need the new names: the tables in
[Coming from MPF](getting-started/coming-from-mpf.md) have each old and new one.

- **Names that don't repeat their place:** `Multiball(balls=)`, `BallSave(balls=)`,
  `BallHold(balls=)`; `play_show(tokens=)`; a segment display's `remove_text()`;
  `game.end()`; bonus `end_event`, credits `maximum`, match `seconds` and
  `non_match_step`, tilt `warning_switch_tag`, `switch_tag`, `slam_switch_tag` and
  `warnings_player_var`.
- **Every yes or no is a question:** `is_game` (was `game_mode`),
  `will_stop_on_ball_end`, `will_use_wait_queue`, `is_optional`; `will_add`,
  `will_start_with_mode`, `is_last_ball_only`, `is_auto_launch`; `is_in_order`,
  `will_reset_on_complete`, `is_persistent`; `will_block`; `light(is_exact=)`;
  `show_scene(is_overlay=, will_outlast_mode=)`; `is_flashing`;
  `moves(will_repeat=, will_return=, will_turn=)`; `blinks(will_fade=)`; bonus
  `will_keep_multiplier`, `is_skipped_if_zero`, `Entry(will_reset=,
  is_skipped_if_negative=)`; in specs, `GameRig(will_simulate_balls=,
  will_fill_troughs=, has_dashboard=)`, `drain(is_saved=)` and `to_show(is_flashing=)`.
- **Replay:** `starting_score`, `current_score` and `readjust()` (were
  `replay_score`, `replay_at` and `adjust_replay()`). The `replay_score` machine
  variable keeps its name.
- **The config too:** every yes-or-no key is a question (`is_debugging`, `is_wired`,
  `can_enable`, `will_recycle`, `is_mechanical_eject`, `is_auto_launch`,
  `is_last_ball_only`, `will_use_eos`, `is_persistent`, `is_toggle`, `is_inverted`,
  `is_preloaded`, `is_enabled`…), and `balls:` replaces `ball_count`, `balls_to_save`
  and `balls_to_hold` (`will_add: true` is `ball_count_type: add`).
- **`will_`, never `does_`:** the yes-or-no functions are `will_play_sound()`,
  `will_end_with_ball`, `will_use_ffmpeg()`…, or another question where `will_`
  reads badly (`is_same_as()`, `is_vukery_pinned()`).
- **Old names refused:** a mode that still sets a renamed setting
  (`game_mode = False`), or a config with an old key (`auto_launch: false`), stops
  the machine with the new name, instead of the setting doing nothing.
- **Media protocol 3:** a move's and a blink's fields are named as their options are.
- **Docs:** both [COMBAT](https://github.com/deathsave/combat) and Grand Prix run
  on vukery and vukery-os; "early" is gone.

## 0.0.136 (2026-12-19)

- **Default sound tracks:** a machine that configures none has `music` and `effects` (it was one,
  `sfx`), so `assets/sounds/music/` works from the start. A sound with no track plays on
  `effects`, then `sfx` (an MPF game's), then the first track. See [Sound](media/sound.md).

## 0.0.135 (2026-12-19)

- **A light lit again the same way is left alone:** a flashing one keeps its beat, so a mode can
  light everything again on each change. See [Lights](devices/lights.md#lighting-one-from-a-mode).
- **Where the ball is:** `game.is_ball_ending` (from `ball_will_end` until the next ball starts)
  and `game.is_ball_in_play` (out, not ending, not tilted). See
  [the game](modes/built-in/attract-and-game.md).
- **`BallHold(..., release_after=1)`:** a saucer that keeps each ball a moment, then lets it go,
  as MPF's `release_one_events` with a delay. See [Ball holds](devices/ball-holds.md#on-a-mode).

## 0.0.134 (2026-12-19)

- **The media controller's waiting screen** is made again for each window's GL context: a window
  opened after another had closed drew with the closed one's shaders, a GL error.

## 0.0.133 (2026-12-19)

- **A coverage floor:** `fail_under` in `[tool.coverage.report]` makes `vuk you` fail the whole
  suite under it; a run of some of the specs never does. vukery holds its own to 95%. See
  [A coverage floor](testing/index.md#a-coverage-floor).
- **FAST:** a switch's `debounce_open` or `debounce_close` given as `2ms` works (it crashed). A
  Neuron I/O board missing from the loop says which position, and stops the machine.
- **Shows:** a step whose next `time` comes earlier is a config error (it held the step).
- **The dashboard and the media controller** close the image and font files they read, and a
  media connection closes when it's cancelled.
- **Specs** for what had none: the windows themselves (CI draws them on a virtual screen), the
  pytest plugin, the FAST Neuron's startup, and more.

## 0.0.132 (2026-12-19)

- **Self-dropping drop targets:** `max_knockdown_attempts` fires a target's knockdown coil again
  while it's still up, as `max_reset_attempts` does a reset. A target that rests down comes up on
  its `reset_events` and goes down on its `knockdown_events`. See
  [Self-dropping targets](devices/drop-targets.md#self-dropping-targets).
- **A drop target that won't move** after every try is an error in the log (it was info).

## 0.0.131 (2026-12-19)

- **What things sound like:** a mode's `sounds` table, `{"sw_tag_slings": "boing", "s_inlane2":
  "swoop", "chain_complete": "fly_by"}` (MPF's `sound_player`). A hit plays one sound, the highest
  running mode's: a switch is looked up by its name, then its tags, then its switch groups, and
  `None` is quiet, so a mode with sounds of its own quiets the ones under it. See
  [What things sound like](media/sound.md#what-things-sound-like).

## 0.0.130 (2026-12-19)

- **Specs:** the media server's welcome spec expects `examples/display`'s new hurry-up scene.

## 0.0.129 (2026-12-19)

- **A mode's music:** `music = Music("groove_thing")` on a mode. Only the highest running mode's
  is heard, and the one under it comes back when it stops; `Music()` is quiet. `start_at`,
  `resume_at` and `after` say where and when it starts. See
  [A mode's music](media/sound.md#a-modes-music).
- **Numbers that count:** `self.count_from("worth", 50_000, to=5_000, seconds=30)` publishes a
  hurry-up's worth or a bonus as it counts, with commas; its `value` is what to pay. See
  [Counting](media/scenes.md#counting).
- **A switch group in a scoring table:** `"playfield_switches": 10` scores each of the group's
  switches; one with its own entry, by name or tag, scores that, and `0` leaves one out. See
  [Scoring](modes/scoring.md#scoring).
- **Docs:** [Conventions](getting-started/conventions.md#common-patterns) has a recipe for each
  common pattern, `examples/display` has a hurry-up and scores its slingshots by group, and
  every Python block in the docs is checked to parse.

## 0.0.128 (2026-12-19)

- **Startup clears the field:** once the switches settle after the machine starts (after an
  update, say), a plunger lane with an eject coil launches a ball left in it, as holes already
  sent theirs home; a lane without one still waits for a player. With `machine: balls_installed`
  set, a ball the devices don't hold starts a ball search, as it does in attract. See
  [Ball devices](devices/ball-devices.md).

## 0.0.127 (2026-12-19)

- **Docs:** a photo of `vuk me --from` watching Grand Prix '86 while it's played, in
  [the dashboard's](tools/dashboard.md#watching-a-machine) "Watching a machine".

## 0.0.126 (2026-12-18)

- **A ball getting to its target proves it left:** a device tells its target a ball is coming
  before it fires. When a drained ball rolled into the trough's spot just as it ejected, the
  trough's count didn't change: it kept ejecting, a plunger lane launched each ball as unexpected,
  and the ball never ended. Now the ball reaching the lane confirms the eject, and the one that
  took its place counts as drained. See [Ball devices](devices/ball-devices.md).

## 0.0.125 (2026-12-18)

- **A ball that never reaches a device takes its eject with it:** when a ball is given up as
  missing on its way to a device (a ball save's that bounced past a plunger lane's switch onto
  the playfield), the device drops what it had queued for it. Before, a plunger lane with an
  auto kicker kept it, so each later ball got the one before's: the player's ball was launched,
  and a ball save's waited for a plunge. See [Ball devices](devices/ball-devices.md).

## 0.0.124 (2026-12-18)

Getting at a machine that's running:

- **`vuk me --from [ADDRESS]`** opens the dashboard on a machine that's running, over an ssh
  tunnel: its switches, coils, lights, modes and displays, live, drawn from your copy of the
  game. It only watches: the machine ignores everything it sends. See
  [watching a machine](tools/dashboard.md#watching-a-machine).
- **Maintenance opens any time:** during a game, the combo (or service enter) ends the game where
  it is, with no bonus, high scores or match (`Game.abandon()`). Start with both flippers down
  doesn't add a player. See [Maintenance](modes/built-in/maintenance.md).
- **A game's name** in logs, recordings and `vuk over` is `machine: name:`, else its git repo's,
  else its folder's: on vukery-os, the repo's rather than `game`. See
  [Logging](running/logging.md#where-logs-go).
- **Media protocol:** the welcome names the game's folder (`game_dir`); a dashboard's hello can
  say `"watch": true`.

## 0.0.123 (2026-12-18)

A game the machine played, played again on your computer, and the flippers' side of it:

- **Every game is recorded:** a machine (in any environment but `test`) records each game's
  inputs into `log/recordings/`: the switches, `machine.random`'s picks, sounds that finished and
  vuk me's keyboard events, with the versions, `data/` and the switches it started from. It
  keeps the newest 50.
- **`vuk over`** pulls the machine's newest game (`--list`, or one by name) into
  `tests/recordings/` and replays it with your code, on virtual time, writing its debug log next
  to it and saying whether it ended with the machine's scores. `--logs` also pulls the machine's
  log for the game's minutes. A new game's `.gitignore` leaves `tests/recordings/` out. See
  [Replaying a game](tools/over.md).
- **Flippers log each press** (debug): whether their rule was on, how long since the last press,
  how long it was held, and, on CobraPin and legacy OPP boards, what the board was last told to
  do with the coil. The CobraPin page says how the boards' firmware handles a press, and what a
  missing flip looks like in the log: see
  [when a flip goes missing](hardware/cobrapin.md#when-a-flip-goes-missing).
- **Update over https:** when a game's `origin` is a GitHub, GitLab or Bitbucket SSH address and
  the machine has no key, the update fetches the same repo over https, without changing the
  remote. A game `vuk in` sent with an SSH remote updates again.

## 0.0.122 (2026-12-18)

Built-in modes change with a subclass, like any class:

- **Steps and decisions:** a game's subclass overrides a built-in mode's public steps (the bonus's
  `begin` and `count`, tilt's `tilt`, high score's `ask_initials`…) and decisions (`worth`,
  `winner_number`…), calling `super()` to keep what vukery does. It can add `@on` handlers and
  override `mode_start` and `mode_stop`. Only vukery's `_private` names are refused.
  `customizable` is gone. Each built-in mode's page lists its steps, and attract and game have
  a page.
- **Renamed steps:** what were private are public now, as verbs; replay's adjusting is
  `adjust_replay`.
- **Any mode:** a handler a subclass overrides keeps its base's `@on` events.
- **Specs:** `expect(x).not_to_be(y)`.

## 0.0.121 (2026-12-18)

What [COMBAT](https://github.com/deathsave/combat) and Grand Prix wrote by hand, in core:

- **Modes:** `self.pulse("c_knocker")`; `stop_after = 15` and `self.stop(after=15)` (a hurry-up,
  its clock started over by each call); `machine.playfield.will_ball_return()`; the high score
  tables mid-game with `entries()`.
- **Lights:** `self.light(..., flash=0.25)`, `first=n` (with `rest=`), and `exactly=True` (gives
  back whatever else the mode lit). A list of names may hold light groups.
- **A ball save's light:** `BallSave(light="l_shoot_again")` flashes it while the save runs, twice
  as fast for the hurry-up, over the mode's own lights.
- **Plunges:** plunger lanes post `ball_plunged` once the ball's gone (`exit_count_delay`: a
  bouncing switch isn't a plunge) and `ball_rolled_back` for a soft plunge.
- **Replay:** `adjust = Replay.Percentage(every=50)` (as before; replaces `adjust_games`),
  `Replay.Growth(by=1.5, halved_after=50)` or `None`; `never_below`, `rounded_to`;
  `Look(show=, extra_ball=, credit=)` and `{replay.award}`; `priority`. Its scene goes as the
  game ends.
- **Yes-or-no names read like questions** across core: `is_complete`, `is_free_play`,
  `is_flashing` (a segment display's), `does_play_sound()`, `can_fade_lamps`… No aliases: a game
  reading the old names needs the new ones.

## 0.0.120 (2026-12-18)

- **The log keeps everything by default** (`level: debug`), so a problem seen on a machine is in
  the log afterwards. It rotates at 50 MB into gzipped files (`production.log.1.gz`), and keeps
  20. A machine on route can log less: see [Putting a machine on route](running/index.md#putting-a-machine-on-route).
- **CobraPin's light changes stay out of the log, even at `debug`,** unless the config names them
  (`cobrapin.0.lights: debug`). A run logging at `debug` says so once for each chain, and the
  [CobraPin](hardware/cobrapin.md#light-changes-in-the-log) and [Logging](running/logging.md) pages
  call it out.
- **Each run's first line names vukery's version and the game's** (its release and commit), so
  any log can be matched to the code that wrote it.
- **Each game and ball is named in the log:** `Game 2026-12-18-213110 started`, `Player 2 added`,
  `Player 2, ball 1`, and the game's id on its game-over line.
- **In production, the console shows only warnings and errors** (the system journal); the file
  has the rest. `console:` changes it.
- **`expect(text).to_match(pattern)`** in specs, for a regular expression.

## 0.0.119 (2026-12-18)

- The spec for `vuk me`'s icon runs without a display, as on CI. Nothing else changes.

## 0.0.118 (2026-12-18)

- **`vuk me` has vukery's icon** in the Dock (macOS) or taskbar, not Python's.

## 0.0.117 (2026-12-18)

- **Outlined texts:** `Text(..., outline_width=5, outline_color="000000")` draws a border around
  each letter, so a text reads over a busy picture. [`Text`](media/actors.md#text)

## 0.0.116 (2026-12-18)

- **Press start to reboot:** once UPDATE has a new vukery-os in, maintenance says "NEW VUKERY-OS
  INSTALLED, PRESS START TO REBOOT", and start reboots into it (vukery-os 0.0.7 allows it).
  [Update](modes/built-in/maintenance.md#update)

## 0.0.115 (2026-12-18)

- **UPDATE updates vukery-os too:** on a machine that runs vukery-os, the maintenance menu's
  UPDATE (and `vuk update`) downloads its newest release after the game's own update, with no
  password (vukery-os 0.0.6 allows it). The next power-on runs it.
  [Update](modes/built-in/maintenance.md#update)

## 0.0.114 (2026-12-18)

- **Overlays:** `show_scene(scene, overlay=True)` draws a scene over whatever the display shows,
  staying put while scenes push one another out under it: a hint in a corner, say.
  [Overlays](media/scenes.md#overlays)
- **Rounded corners:** a scene's background takes `corner_radius=` and `corners=`.
- **Crossfades:** `Image(..., crossfade=seconds)` fades the new picture in over the old one when
  its name changes. [`Image`](media/actors.md#image)
- `game.overlays()` names the overlays on a display, in specs.

## 0.0.113 (2026-12-18)

- **Flaky specs:** specs record the picks they leave to chance, and `vuk you` keeps each spec's
  history in `tests/log/specs.json`. A spec that has passed and failed with the same code is flaky:
  `vuk you` runs it once for each outcome of its picks, and says which one it fails on and the
  `game.random(...)` that fixes it. `vuk you --entirely` looks at every spec that leaves picks to
  chance. [Flaky specs](testing/index.md#flaky-specs)

## 0.0.112 (2026-12-17)

- **Cues:** every mode has a `cue`, the steps that get the machine to where it starts
  (`cue.start_game`, `cue.plunge`, `cue.switch`, `cue.player`, `cue.post`, `cue.mode`, `cue.start`,
  `cue.wait`). By default: a game, the ball shot, and the mode started. Specs run one with
  `game.cue("name")`. [Cues](modes/index.md#cues)
- **Elevated modes:** a mode that starts on the game's own events, the end of a ball or a game, or
  by code is elevated, worked out from `start_on` and `tags`. The default cue won't start one by
  itself, and `vuk what smells` lists a game's own with no cue.
  [Elevated modes](modes/index.md#elevated-modes)
- **`vuk me`:** a Modes section lists every mode by priority, lit while it runs; a click cues it, on
  the simulated platforms (dimmed: an elevated mode with no cue). The Game section keeps to the
  players. [Cueing a mode](tools/dashboard.md#cueing-a-mode)

## 0.0.111 (2026-12-17)

- **High scores where the lowest wins:** `reverse_sort`, as MPF's, for a lap time or a time to a goal.
  **`formats`** says how a category's values read (`7.9 s`): `{high_score.formatted}` in the award
  scene, `{<category>1_formatted}` for the tables, and the maintenance audits page.
  [High score](modes/built-in/high-score.md#where-the-lowest-wins)

## 0.0.110 (2026-12-17)

- **`vuk me`'s switches and lights on the backbox and playfield are twice the size,** and a light
  is half see-through, so the artwork shows under it, with a thin black ring.
  [Dashboard](tools/dashboard.md)

## 0.0.109 (2026-12-17)

- **A segment display's color:** MPF's `default_color` (`segment_displays:`), which `vuk me` draws
  its digits in, as on the machine. Default `ff6028`, orange-red.
  [Segment displays](devices/segment-displays.md#settings)
- **`vuk with` takes away the `data/` folder it made** as the game stops, if nothing else is in it.

## 0.0.108 (2026-12-16)

- **`vuk with`:** Python inside the running game, as MPF's `mpf service`: a prompt, or
  `vuk with FILE` to run a script there. `machine` and `asyncio` are at hand, and `await` works at
  the top level, so a script can let the game play on and look again: rehearse a moment in
  `vuk me` as you watch it. What it prints comes back as it's printed; an error comes back as its
  traceback, and the game carries on. The game listens on `data/vuk-with.sock`, which only whoever
  runs it can open, in development and production, never in specs.
  [The vuk command](tools/cli.md#vuk-with)

## 0.0.107 (2026-12-16)

- **Segment displays:** MPF's `segment_displays:` (`number`, `size`) and their text stack. A mode
  shows text with `self.segment_display("display1", "1986", flashing=True)`, given back as the
  mode stops, as lights are. vukery drives no segment display board: as what one shows changes,
  it posts `segment_display_changed`, and the game's own mode tells its board on a serial port.
  Specs check them with `expect(game.segment_displays("display1")).to_show("1986")`.
  [Segment displays](devices/segment-displays.md)
- **`vuk me` draws segment displays,** as MPF-MC's emulator did: drag one from the list into the
  backbox, and it shows its digits there, glowing, and blinking while it's flashing.
  [The dashboard](tools/dashboard.md#placing-switches-and-lights)

## 0.0.106 (2026-12-16)

- **Debug logs light enough to leave on for days:** at `debug`, each coil pulse, on and off; each
  color a mode puts on a light or takes off; each show played and stopped; each scene shown and
  sound played. A CobraPin chain no longer logs its polls and regular repeats, and logs its lamp
  and LED changes apart (`cobrapin.0.lights`). [Logging](running/logging.md#component-names)
- **During a game, every change in what a light shows is logged at `debug`,** whatever changed it,
  with the color it had (`now ffffff (was 000000)`): right after a switch's line, it says what the
  hit lit. Not between games, where attract's light shows change hundreds a second.
  [Logging](running/logging.md#component-names)
- **The maintenance light test lists lights by name.** [Maintenance](modes/built-in/maintenance.md)

## 0.0.105 (2026-12-15)

- **The vukery-os installer's screens** in its docs: the first screen, the pairing code and the
  sound question. Also there: Wi-Fi typed in for the machine to join at its boot, and sound cards
  that say what they play to, with a test tone (vukery-os 0.0.5).
  [vukery-os](running/vukery-os.md#installing-a-machine)

## 0.0.104 (2026-12-15)

- **The specs pass on Linux with no display again:** the ones that need pyglet's sound skip there,
  as 0.0.101's gapless loops meant them to. No change to how vukery runs.

## 0.0.103 (2026-12-15)

- **`vuk in` pairs with the vukery-os installer again:** newer `ssh-keyscan`s print a comment
  line before the stick's key, and `vuk in` stopped at it. [vukery-os](running/vukery-os.md)
- **The windows open before the game loads:** `vuk us` starts the media controllers first, so
  "brace for vukery…" is on the screen while the game loads, not a black screen.
  [Displays](media/displays.md#as-the-machine-starts)

## 0.0.102 (2026-12-15)

- **RESTART and UPDATE on vukery-os:** the maintenance menu offered them only under `vuk on`'s
  service; vukery-os's runs the game in a login session, and they never showed. A game run by hand
  over SSH still doesn't get them. [Maintenance](modes/built-in/maintenance.md#restart)
- **UPDATE trusts a git host the first time it sees it,** as the vukery-os installer does: a
  machine set up by hand needs only its deploy key. [Maintenance](modes/built-in/maintenance.md#update)
- **Copying a game over SSH** to a machine vukery-os installed, and what SSH's warning after a
  reinstall means. [vukery-os](running/vukery-os.md#copying-a-game-over-ssh)

## 0.0.101 (2026-12-15)

- **Loops go around without a gap:** a short sound that loops reads itself from memory and wraps
  around, and a long one streams, so there's no silence at the end of each pass.
  [Sound](media/sound.md)

## 0.0.100 (2026-12-15)

- **The vukery-os page covers vukery-os 0.0.4:** the system is read-only, in two slots, and
  `sudo vukery-os update` (or Repair on a newer stick) puts a new version in the other one. The
  next power-on runs it, and it goes back to the old one if it can't boot. Machines need a 16 GB
  disk, reinstalling keeps the game's data, and the boot shows vukery's loading screen.
  [vukery-os](running/vukery-os.md)

## 0.0.99 (2026-12-15)

- **Looping sounds loop:** a sound played with `loops=-1` (or more than once) went quiet after its
  first pass, unless it loops from partway in (`loop_start_at`) or is long enough to stream. It
  was waiting on a message from pyglet that nothing handed it. The media controller and
  `vuk me` both hand it over now. [Sound](media/sound.md)

## 0.0.98 (2026-12-15)

- **The vukery-os page catches up with vukery-os 0.0.3:** the `vukery` user is the login (with
  `sudo`), Wi-Fi firmware, sound by the card's name, a quiet boot, big installer text, and why
  switching a machine off at the wall is fine. [vukery-os](running/vukery-os.md)

## 0.0.97 (2026-12-14)

- **Screenshots of `vuk me`** running [COMBAT](https://github.com/deathsave/combat) and
  [Grand Prix](https://github.com/deathsave/grand-prix), on the
  [dashboard](tools/dashboard.md) page.

## 0.0.96 (2026-12-15)

- **`vuk in CODE` sends a game to a machine vukery-os is installing:** type the code on the
  installer's screen, in the game's folder. It checks the machine's key against the code, then
  sends the game and your SSH keys over SSH, and prints the machine's deploy key to add on the
  git host. [The vuk command](tools/cli.md), [vukery-os](running/vukery-os.md)

## 0.0.95 (2026-12-14)

- **UPDATE in maintenance:** a game from git, run by `vuk on`'s service, gets UPDATE before
  RESTART. It brings the game up to its newest release (the highest tag like `v0.3.17`, or
  `main`'s tip in a repo with no releases), installs its packages, and restarts into it. Local
  changes, no network, or a release older than the game change nothing, and a failed install
  goes back to the version it had. `vuk update` does the same from a terminal.
  [Maintenance](modes/built-in/maintenance.md#update)

## 0.0.94 (2026-12-14)

- **Launches stay in order in a plunger lane with an auto launch coil.** Two things could leave
  an automatic launch waiting in the lane, so the next ball launched by itself and a ball save's
  ball waited for a plunge:
    - a ball caught before anything confirmed its launch (plunged straight into a hole, or
      drained without touching a switch) was still counted on the playfield;
    - a ball plunged by hand while the lane was busy with the one before it counted as a new
      shot, behind the launch meant for it.

  [Ball devices](devices/ball-devices.md)

## 0.0.93 (2026-12-14)

- **Data files survive power cuts:** machines are switched off at the wall, so each data file
  is now put on the disk (fsync) before it replaces the old one, and its folder after.
  High scores are saved the same way (they were written in place, so a cut could leave half a
  file), and a high score file that can't be read means the default tables, logged.
  [Settings and audits](running/settings-and-audits.md)
- **vukery-os:** a USB installer image that puts Debian with no desktop on a machine's disk and
  boots straight into the game, from its
  [releases](https://github.com/vukery/vukery-os/releases). It runs Grand Prix; other machines
  haven't tried it yet. [vukery-os](running/vukery-os.md)

## 0.0.92 (2026-12-14)

- **JPEG pictures show on Linux:** vukery now comes with Pillow, which pyglet decodes pictures
  with. Without it, a JPEG didn't load on Linux, and PNGs were decoded in plain Python, slowly
  enough that a game's pictures could still be loading when attract started.

## 0.0.91 (2026-12-14)

- **A serial port can be found by its USB ID:** `port: auto` with `usb_id: 2341:0043` (as
  `lsusb` shows it) opens the one port with that board on it, on any computer, with no udev
  rule. [Serial ports](hardware/serial-ports.md)
- **`vuk us` logs why it stopped** when the machine won't start (a board that isn't there), in
  `log/production.log` as well as on the console: run as a service, the log is all there is.

## 0.0.90 (2026-12-14)

- **The README and vukery.com open with the logo,** `vuk` and its blinking cursor.
- **`vuk what smells`** points "modes doing too much" at the mode's class, not line 1, so
  `# smells fine` on that line leaves it out.

## 0.0.89 (2026-12-14)

- **vukery has a logo:** `vuk` and a blinking lime cursor. Every display shows it over "brace
  for vukery…" while the machine loads (see [As the machine starts](media/displays.md#as-the-machine-starts)).
  It's drawn in JetBrains Mono Bold, cut down to the logo's three letters and shipped with
  vukery under its open font license, so it looks the same on every machine.
- Docs: the site has the logo's `v_` as its favicon and the logo's colors, dark by default
  with a light scheme.

## 0.0.88 (2026-12-14)

- **The log has every game's final scores,** as the game ends ("Game over. player 1:
  12,340, player 2: 0"), so they're kept if the display isn't.
- **Fixed:** `stop_sound` didn't stop a sound still waiting on `play_sound(delay=…)`: it
  played later anyway.
- Docs: coil strength in the maintenance and settings summaries.

## 0.0.87 (2026-12-14)

- **Coil strength, in maintenance:** make a coil softer or stronger on the machine, in five
  steps from 70% to 130% of the config's pulse. It fires as you save it, and it's kept across
  restarts, until that coil's pulse changes in the config. See [Coil strength](modes/built-in/maintenance.md#coil-strength).

## 0.0.86 (2026-12-13)

- **RESTART, in maintenance's menu,** when `vuk on` runs the machine: vukery closes, and
  starts again with the config as it is. See
  [Restart](modes/built-in/maintenance.md#restart).
- **Fixed:** on real hardware, when vukery stopped by itself (a board that rebooted or was
  unplugged), `vuk us` didn't end, so the service never started it again.

## 0.0.85 (2026-12-13)

- **Credits:** the `credits` mode, as MPF's. Coins buy credits, at prices with
  deals ("50c a game, 3 for $1"), and each player takes one. A match or a replay
  is worth one, and any mode can award more. Free play is still the default, and
  the operator's `free_play` setting turns it off. The earnings are in maintenance's
  audits and `vuk what audits`. See [Credits](modes/built-in/credits.md).

## 0.0.84 (2026-12-13)

For games that keep growing: what keeps the code of a big one clean.

- **`vuk what smells`** lists what's worth a look before you commit: names that
  look misspelled, events nobody posts, what nothing uses, colors typed all over,
  steps written twice, modes doing too much. See [What smells](tools/smells.md).
- **Endings can outlast their mode:** `self.show_scene(won, seconds=3,
  outlasts_mode=True)`, and `self.play_show(...)` the same, so a mode shows how
  it ended itself. See [A mode's last scene](media/scenes.md#a-modes-last-scene).
- **Modes have tags:** `tags = "multiballs"`, for `self.is_running("multiballs")`
  and `mode_multiballs_started`. See [Tags](modes/index.md#tags).
- **`wired: false`** for a switch, coil or light that isn't in the machine yet: it
  works in `vuk me`, and real boards never hear of it. See
  [Not wired yet](devices/switches.md#not-wired-yet).
- **`vuk you` uses every core** for the whole suite, with pytest-xdist
  (`uv add --dev pytest-xdist` in a machine you have already). See
  [Every core](testing/index.md#every-core).
- **[Conventions](getting-started/conventions.md):** where progress toward a mode
  lives, what's published, numbers written once, the second copy.
- **Fixed:** a show played while its mode was stopping kept playing after it.

## 0.0.83 (2026-12-13)

Less to write in a mode. Modes written before work as they are, but for their
player variables.

- **Player variables are declared,** in their mode's `player_vars`. Reading or
  setting any other is an error that names the closest one, so a misspelled
  `self.player.scroe` is caught instead of kept. A mode also gets its base
  classes' `player_vars`. See [Player variables](modes/index.md#player-variables).

- **Methods take only the arguments they use:** `def lap(self)`, with no
  `**_`, for handlers, `mode_start` and `mode_stop`. One decorator takes
  several events or switches, and the method can ask which it was. See
  [Reacting to things](modes/index.md#reacting-to-things).
- **`self.light("l_spinner", "orange")`** lights a light until the mode
  stops, then gives it back to whatever's below. See
  [Lighting one from a mode](devices/lights.md#lighting-one-from-a-mode).
- **`self.show_scene(jackpot, seconds=3)`**, `self.every("drain", 1,
  self.drain)` and `self.is_running("multiball")`. See
  [What a mode can do](modes/index.md#what-a-mode-can-do).
- **`game_mode = False` is enough** for a mode that runs outside games: it
  stays on from ball to ball unless `stop_on_ball_end` says otherwise.
- **`modes/shared/`** is for what several modes use, and isn't a mode.
- **Specs:** every spec that names `game` gets it, with no fixture to write. New: `game.plunge()`,
  `game.drain(saves=False)`, `to_be_flashing`, `to_be_playing` and
  `to_have_pulsed`. See [Testing a game](testing/index.md).
- **[Conventions](getting-started/conventions.md):** how vukery games are laid
  out and written. `vuk it` puts the short version in a machine's `CLAUDE.md`.

## 0.0.82 (2026-12-13)

- **Sounds fade:** a sound's `fade_in` and `fade_out` (MPF's), or as it's
  played and stopped: `self.stop_sound("theme", fade_out=2)`. A sound fading
  out has given up its place on its track, so the next one crossfades with it.
  See [Crossfades](media/sound.md#crossfades).
- **Pools that don't repeat:** MPF's `random_force_all` (each once before any
  again) and `random_force_next` (never the same one twice in a row). For
  numbered files, the type is all a pool needs. See
  [Pools](media/sound.md#pools-sound_pools).
- **Events from sounds:** MPF's `events_when_played` and
  `events_when_stopped`, when a sound is really heard and once it's over. In
  specs, `game.finish_sound(...)` gets one to its end. See
  [When a sound starts and ends](media/sound.md#when-a-sound-starts-and-ends).

## 0.0.81 (2026-12-13)

- **Docs:** the pages that said what's built had fallen behind. CobraPin and
  older OPP boards play games on a real machine, multiballs are built, and the
  docs are at vukery.com. Nothing changes in vukery itself.

## 0.0.80 (2026-12-13)

- **CobraPin and legacy OPP lights recover:** those boards don't confirm what
  they're told, so a light whose message got lost kept its old color until it
  next changed. Every color is now said again each second. See
  [CobraPin hardware](hardware/cobrapin.md#coils-and-rules).

## 0.0.79 (2026-12-13)

- **Videos start on time:** opening one took a couple of seconds on a small
  computer, with the music already playing. Now each is open, with its first
  pictures read, before the machine starts, and again after each showing. See
  [Scenes](media/actors.md#video).
- The last spec that needed a screen on Linux doesn't.

## 0.0.78 (2026-12-13)

- The dashboard's specs run without a screen again (on Linux, as on GitHub).
  Nothing changes on a machine.

## 0.0.77 (2026-12-13)

- **A ball left in a hole goes home when the machine starts:** before, it
  stayed there until someone pressed start. See
  [Ball devices](devices/ball-devices.md#the-playfield).
- **Nothing starts until everything's loaded:** attract waits for every
  display to load the machine's sounds and pictures, so the music and the
  picture start together, as "brace for vukery…" goes. See
  [Displays](media/displays.md#as-the-machine-starts).
- **Videos:** `Video("intro")` plays `assets/videos/intro.mp4` in a scene. See
  [Scenes](media/actors.md#video).
- **Smoother displays:** texts and pictures are kept from frame to frame
  instead of made again for each. A scene of texts sliding in takes about 3 ms
  a frame on a laptop, where it took 70.
- **Loop points:** a sound's `loop_start_at` (MPF's) is where each loop goes
  back to, so an introduction plays once. See
  [Sound](media/sound.md#sounds-sounds).

## 0.0.76 (2026-12-13)

- **Things fly in an arch:** `.moves(x=1.15, seconds=1.8, arch=0.7, turns=True)`
  curves an actor up and over on its way, and points an image the way it's
  going. See [Scenes](media/actors.md#animations-moves-blinks-and-appearing).

## 0.0.75 (2026-12-13)

- **No password prompts on a machine:** `vuk on` keeps Xubuntu's lock screen,
  updater and "Authentication is required" windows from starting. If the machine comes up at the sign-in screen instead of the
  desktop, vukery tries the auto-login again before the game starts. Run
  `vuk on` once more on the machine, then reboot, to get it. See
  [From boot](running/index.md#from-boot-vuk-up).

## 0.0.74 (2026-12-13)

- **A scene can slide back out:** `remove_scene(tip, exits="right")`, with
  what's under it right behind it. See
  [Scenes](media/scenes.md#sliding-from-one-scene-to-the-next).
- **A sound's volume can change as it plays:**
  `self.set_sound_volume("breathing", 0.8)`. See
  [Sound](media/sound.md#playing-a-sound).
- **A looping sound stops with its mode** however many other sounds the mode
  has played since. After 200, it was forgotten and kept going.

## 0.0.73 (2026-12-13)

- **Scenes slide from one to the next:** `show_scene(tip, enters="right")`
  slides the whole scene in from that side and pushes the old one out, as
  MPF's `push` transition does. A scene can push itself out, to turn pages.
  See [Scenes](media/scenes.md#sliding-from-one-scene-to-the-next).
- **CobraPin and legacy OPP flippers recover:** those boards drop a garbled
  message without saying so, which could leave a flipper dead for a whole
  ball. vukery now says which switches fire which coils again every second.
  See [CobraPin hardware](hardware/cobrapin.md#coils-and-rules).
- **A slingshot that's firing as the ball ends** isn't set up again in the
  middle of its pulse, which could leave it on.
- **The log says when each flipper goes on and off.**

## 0.0.72 (2026-12-12)

- **The machine loads before it plays:** every display says "brace for
  vukery…" as the machine starts, for 3 seconds at least, while its sounds
  and pictures load. Nothing is decoded in the middle of a game, so scenes
  come up at once and callouts play on time, one after another. A track's
  `preload` is now on by default. See [Displays](media/displays.md).
- **Ducking for a whole track:** `ducking` on a track in `sound_system:`
  turns the music down under every callout, as in MPF. See
  [Sound](media/sound.md#tracks-sound_system-tracks).
- **Multiballs and ball holds add up:**
    - a multiball that needs more balls than the trough has takes them from
      the [ball holds](devices/ball-holds.md);
    - a multiball is over with the player's ball, however that ended;
    - a ball that was asked for and never came isn't served during the next
      ball;
    - the ball's modes stop before the [bonus](modes/built-in/bonus.md)
      starts and before the game waits for held balls to come home, so a ball
      still rolling can't score or start anything.
- **`start_priority`** on a mode, as in MPF: when it starts among an event's
  handlers. See [Modes](modes/index.md#settings).

## 0.0.71 (2026-12-12)

- **Less YAML:** YAML is for what you configure. What belongs to a mode can
  now be Python, next to it:
    - **Shows:** a `@show` function in `shows.py` yields its steps, takes
      arguments, and is played by its name in the code:
      `self.play_show(spell_grand("00e9ff"))`. See [Shows](media/shows.md).
    - **Multiballs, ball saves and ball holds** are declared on the mode, as
      its `scoring` is, and run with it: `multiball = Multiball(ball_count=2)`.
      See [Multiballs](devices/multiballs.md#on-a-mode).
    - **Player variables:** `player_vars = {"ramps": 0}` on the mode that
      keeps them.

    MPF's YAML for each still works.
- **Sounds need less configuration:** a file in `assets/sounds/music/` plays
  on the `music` track, and `rev1.ogg` and `rev2.ogg` are the pool `rev`.
  See [Sound](media/sound.md#sound-files).
- **Images that follow a value:** an image's name can hold live values, as a
  text can. `Image("fuel-{player.level_fuel}")` shows `fuel-0`, `fuel-1` or
  `fuel-2` as the level changes. See
  [Displays and scenes](media/scenes.md#values-from-modes).
- **See-through colors:** two more digits on a scene's background (or a
  text's color) say how solid it is, as in MPF. `background="000000cc"`
  dims the picture behind a scene by 80%. See
  [See-through colors](media/scenes.md#see-through-colors).
- **Maintenance in a plain font:** its pages no longer take the game's font
  (`media: font:`), which can be hard to read there. Set `font` in
  `modes/maintenance/mode.py` to choose one. Any mode or text can ask for
  the plain one with `font="default"`. See
  [Fonts](media/actors.md#fonts).
- **Both flippers hurry up the bonus:** pressing both during a game posts
  MPF's `flipper_cancel`, which the [bonus](modes/built-in/bonus.md) goes
  faster on. Until now a game had to post it.
- The bonus can be left out when nothing was earned: `skip_if_zero = True`.
- `machine.ball_holds["..."].is_holding("bd_...")` says whether a ball hold
  has a ball in that device.

## 0.0.70 (2026-12-12)

- **CobraPin hardware**, and older OPP boards as legacy hardware:
  `hardware: platform: cobrapin`, with MPF's `opp:` settings under
  `cobrapin:` and `opp: true` on a chain of legacy boards. Switches, coils,
  hardware rules, LEDs and lamps, tested against mock boards; not run on
  real ones yet. `port: auto` finds the boards by their USB IDs, and `vuk on`
  sets up what Linux needs for them. See
  [CobraPin hardware](hardware/cobrapin.md).

## 0.0.69 (2026-12-12)

- **Music that stops is closed:** each long sound (music, an ambience) left
  its `ffmpeg` processes running after it stopped, so a machine played all
  evening gathered hundreds of them and used more and more memory. The media
  controller now closes a sound's stream when the sound stops.

## 0.0.68 (2026-12-11)

- **A game's own serial ports:** `serial_ports:` names a board vukery has no
  platform for (a score display, a servo controller…), and a mode writes to
  it with `self.serial_port("score_displays").write(b"...")`. The
  environment decides whether the port really opens: never in `test`, where
  specs check what was written (`expect(port).to_have_written(b"...")`),
  with `--hardware` in `development`, and always in `production`. See
  [Serial ports](hardware/serial-ports.md).

## 0.0.67 (2026-12-08)

- **"brace for vukery…"**: the displays and `vuk me` say it until the
  engine answers, in place of "waiting for the engine…".

## 0.0.66 (2026-12-08)

- **A ball shot before the plunger lane counted it is counted once:** shot
  in under the lane's 500ms, then caught by a kicker, it was counted again
  when the trough called it missing. The extra count kept ball search
  running after the last drain, through game over and into the next game,
  as on [COMBAT](https://github.com/deathsave/combat). The playfield now
  remembers a ball it captured without counting it.
- **A game that ends with every ball home** sets the playfield's count to
  none, so ball search stops, as a game starting already did.

## 0.0.65 (2026-12-08)

- **A media controller reads a welcome of any size:** a game's welcome holds
  all its scenes, and past 64 KiB the media controller couldn't read it, so
  it stayed on "waiting for the engine…" while the engine ran.
  [COMBAT](https://github.com/deathsave/combat)'s restyled screens went
  past it. Either end now reads messages up to 16 MiB, and a media
  controller that loses the engine says why in the log, then connects again.

## 0.0.64 (2026-12-08)

- **Audits MPF kept count their games:** GAMES PLAYED starts from MPF's
  `game_ended` count instead of 0. MPF didn't keep balls or play time, so
  those games are `untimed` and the average game counts only the games
  vukery timed.
- The maintenance screenshots follow
  [COMBAT](https://github.com/deathsave/combat)'s lights (its bumper caps are
  on the GI, not lights).

## 0.0.63 (2026-12-08)

- **The auditor is on for every machine,** as in MPF, with MPF's defaults:
  every switch, `game_started` and `game_ended`, the top 10 scores, and the
  missing switches. An `auditor:` section only changes them;
  `enabled: false` turns it off (the totals stay). A game migrated from MPF
  keeps the `data/audits.yaml` MPF wrote: it's read as it is.
- **Screenshots** of the maintenance mode in its
  [page](modes/built-in/maintenance.md), from
  [COMBAT](https://github.com/deathsave/combat) at 1280x720.
  `scripts/maintenance_screenshots.py` draws them, for any machine, with the
  media controller's own drawing.

## 0.0.62 (2026-12-08)

- **Machine variables MPF saved** (`{value: 0.9, expire: null, ...}` in
  `data/machine_vars.yaml`) are read as their value. A game migrated with its
  data folder kept MPF's `master_volume`, which stopped 0.0.61's media
  controllers from connecting.
- A setting whose saved value can't be one of its values (a mapping, say)
  reads as its default, with a warning, instead of failing.

## 0.0.61 (2026-12-08)

Maintenance, ready for a machine on location. See
[Maintenance](modes/built-in/maintenance.md).

- **Resets:** RESET SETTINGS (every setting to its default, `settings.reset()`)
  and RESET HIGH SCORES (with the high score mode, `reset()`), last in
  ADJUSTMENTS, start twice each.
- **More built-in settings:** `balls_per_game` (1 to 5, from
  `game: balls_per_game`) on every machine, and `warnings_to_tilt` (1 to 5,
  from the class's) with the tilt mode. The game plays the operator's.
- **Totals on every machine:** games and balls played and play time, in
  `data/audits.yaml`, with or without `auditor:`. The audits page shows
  them, the average game and the high scores; `vuk what audits` prints the
  totals.
- **The switch test's sound:** a game's `switch_sound` plays as each switch
  closes, to hear it from the playfield.

## 0.0.60 (2026-12-08)

- **The volume, from maintenance:** every machine has a `volume` setting,
  0 to 20 (full by default), first in ADJUSTMENTS. While it's being chosen,
  everything already playing plays at the choice; start saves it. It's kept
  in MPF's `master_volume` machine variable, and the media controller
  multiplies every sound by it. See
  [Maintenance](modes/built-in/maintenance.md#adjustments).

## 0.0.59 (2026-12-01)

- **A new maintenance menu:** TESTS (SWITCHES, COILS, LIGHTS), ADJUSTMENTS
  (was the settings page) and AUDITS. See
  [Maintenance](modes/built-in/maintenance.md).
- **The tests are grids** of every switch, coil or light, each cell with its
  name and, smaller, the board and number it's wired to:
  - switches: white open, green closed, red when missing (the auditor's
    `missing_switch_min_games`);
  - coils: pick one, start pulses it;
  - lights: the picked one blinks on the playfield, or start turns them all on.
- **The grids fit the display,** each test its own; `maintenance: columns`
  and `rows` fix the size.
- The light test no longer runs by itself: `lamp_test_seconds` is gone, and
  the look's `lamps` and `settings` scenes are now `lights` and `adjustments`.

## 0.0.58 (2026-12-01)

- **Plain `vuk` in a machine folder.** The `vuk` you installed hands off to
  the machine's own vukery (`uv run vuk`), installing it the first time, so
  `vuk me`, `vuk you` and `VUK_ENV=production vuk us` need no `uv run`. See
  [Each machine runs its own vukery](getting-started/index.md#each-machine-runs-its-own-vukery).
- `vuk it`'s next steps, the new machine's README and the docs say `vuk`.
- **No more `vukery[mc]`:** pyglet (displays and the dashboard) comes with
  vukery. Install `vukery`; a machine's `pyproject.toml` names `vukery`
  (`"vukery[mc] @ …"` still works, with a warning from uv that the extra is gone).

## 0.0.57 (2026-11-30)

- **Long sounds loop without a gap.** A streamed sound (over 1 MB) with
  `loops:` set goes around sample for sample, also when it starts partway in
  (`start_at`). See [Sound](media/sound.md#sound-files).

## 0.0.56 (2026-11-29)

- **A readable layout throughout:**
  - lines of 100 at most, checked by ruff;
  - one argument per line where a call doesn't fit;
  - a scene's parts named before they're put together.
  - The examples and the built-in modes' scenes show it. Code copied from
    MPF keeps its own style.
- **New machines get ruff** (`uv run ruff check`), with the same line
  length and sorted imports.
- [Writing a game](getting-started/conventions.md#code-layout) describes
  the layout.

## 0.0.55 (2026-11-29)

- **A file for each config section, by convention.** `machine.yaml` holds the
  machine as a whole: optional modes, balls, maintenance, settings and
  audits. The rest goes in `switches.yaml`, `lights.yaml`, `coils.yaml` (with
  flippers and autofire coils), `playfield.yaml` (ball devices, drop
  targets), `game.yaml` (ball saves, ball holds, multiballs), `media.yaml`,
  `sounds.yaml`, `keyboard.yaml` and `dashboard.yaml`. Any section still
  works in any file.
- **`vuk it --organize`** moves a machine's sections into their files. They
  move with their comments, and nothing is written unless the config comes
  out the same.
- `vuk it` makes new machines this way, and `vuk it --font` writes to
  `media.yaml`.
- `expect(text).to_start_with(...)` and `.to_end_with(...)`.

## 0.0.54 (2026-11-29)

- **The docs are reorganized:**
  - Game code (modes, scoring and blocking, groups) and the built-in modes
    each have a section.
  - The machine's devices are grouped into switches, lights and coils, and
    balls.
  - A new Running a machine section covers environments, `vuk on`, FAST,
    settings and audits, and logging.
  - Scenes and displays are now separate pages.
  - Old links still land.
- **The docs name the latest version:** in every page's footer, on the home
  page (with a badge), the install page (with how to pin a version), the
  status page and the configuration reference.

## 0.0.53 (2026-11-29)

- **The maintenance mode's settings page:** every operator setting and its
  value. Start changes one: the flippers choose, start saves it, and both
  flippers leave it as it was. Free play, the match percentage and the
  replay percentage can be changed on the machine.
- **Its audits page:** the audited events, best and average scores, and the
  switches that haven't closed in a while. The last line resets the audits
  (start twice).
- **A game's own menu items:** `items = (MenuItem("CLEAR HIGH SCORES",
  action),)` in a `Maintenance` subclass.
- **Docs, checked against the code:** a new [Switches](devices/switches.md)
  page (settings, tags, events), autofire coils' settings, coils from code,
  every spec matcher, the whole media protocol, the game's player and
  start-up events, and pages brought up to date with [COMBAT](https://github.com/deathsave/combat) playing on a
  real machine.

## 0.0.52 (2026-11-29)

- **Switch groups** (`switch_groups:`): ordered switches that act as one.
  `@on.switch("lanes")` runs for any of them and can take `index` and
  `switch`.
- **Banks:** a switch group lights a light group one for one, with lane
  change (`rotate_left_on`, `rotate_right_on`), in-order banks and
  `<name>_complete`.
- **Ladders:** a light group lit a step at a time (bonus X).
- Each player keeps their own bank and ladder from ball to ball, in a player
  variable.
- **`examples/lanes`:** three lanes with lane change and a bonus X ladder.
- Light matchers for specs: `expect(game.lights("l_x")).to_be_on()`,
  `.to_be_off()` and `.to_have_color(...)`.

## 0.0.51 (2026-11-29)

- **Match,** an optional built-in mode, as MPF's `match`. When a game ends,
  after the high scores, a number is drawn against each player's last two
  digits. It has MPF's `match_percentage` setting and its `match_has_match`
  and `match_no_match` events.
- **Replay,** an optional built-in mode. A player whose score passes the
  replay score earns an extra ball on free play, with levels at multiples of
  the score. The `replay_auto` setting moves the score up or down to keep a
  share of players earning one, and it's kept across restarts. In credit
  play it posts the event for the credits mode, which is planned.
- **`machine.random`** is game code's one source of chance, with
  `chance(percent)`. In specs, `game.random(...)` fixes what it picks next.
- `settings.add(...)`: a mode can bring its own operator setting.

## 0.0.50 (2026-11-29)

Fixes from [COMBAT](https://github.com/deathsave/combat) at the shop:

- **Ball search no longer starts in the maintenance mode.**
- **The coil test ejects balls through their device.** Firing the trough's
  eject coil by hand moved a ball the devices didn't expect. The playfield
  then counted a ball that wasn't there, so ball search hunted for it and held
  game starts until it gave up.
- **Every ball home sets the counts straight.** When start is pressed with
  every ball home, the playfield's count and the lost balls go to 0 and any
  search stops. A ball counted as lost could otherwise eat the game's first
  drain, so the ball save didn't serve a new ball.

## 0.0.49 (2026-11-29)

- The maintenance mode's coil test leaves out flippers' hold coils.
- **The switch test is a grid** of ten bordered slots. A switch keeps the
  slot it takes, green with black text while active. When the grid is full,
  a new switch takes the slot of the inactive switch hit longest ago, so the
  trough's switches stay put.
- **Colors from values:** a text's `color` and a scene's `background` can be
  a published value (`"{lanes.lit}"`). See
  [Values from modes](media/scenes.md#values-from-modes).

## 0.0.48 (2026-11-29)

- **The maintenance mode:** work on the machine from its own buttons and
  display, between games. Hold both flippers, then start, for 2 seconds (or
  press a service button tagged `service_enter`). Then use the switch test
  (live, newest first, in two columns of five), the lamp test (one light at a
  time, by hand or by itself) and the coil test (a pulse, within the coil's
  limits). It's on by default in production and test, and off in
  development (`maintenance: enabled`). `vuk it`'s production config
  recommends turning it off on an unattended machine without service
  switches. See [Maintenance](modes/built-in/maintenance.md).
- Every machine has a built-in `free_play` setting, unless `settings:`
  defines its own.

## 0.0.47 (2026-11-29)

- **Ball counts**, MPF's `machine:` section: `balls_installed` says how many
  balls the machine has (a trough with room for three can run two), and
  attract looks for missing ones; with fewer than `min_balls` found, a game
  doesn't start and a ball search starts instead. See
  [Ball devices](devices/ball-devices.md#the-playfield).
- A spec now checks that FAST startup turns off driver rules left on the
  board from before (a restart, or an old config), and the
  [FAST page](hardware/fast.md#safety) says so.

## 0.0.46 (2026-11-29)

- **Settings, machine variables and audits**, MPF's `settings:`,
  `machine_vars:` and `auditor:`, kept in `data/` across restarts:
  - `machine.variables.get()` / `.set()`, posting `machine_var_<name>`;
  - `machine.settings.get()`, `.set()`, `.label()` and `.entries()`;
  - the auditor counts switches, events and players' scores during games,
    and how many games each switch has gone without closing.
  See [Settings, machine variables and audits](running/settings-and-audits.md).
- **`vuk what audits`** prints the audits and the switches that seem broken.

## 0.0.45 (2026-11-29)

- **Sounds on time:**
  - A sound never waits behind itself. On a full track, a new copy of a
    sound that's playing (the same sound, or one from the same pool) stops
    the oldest copy and plays at once, instead of queueing. Pop bumper pings
    keep up with the bumpers with no settings.
  - MPF's `simultaneous_limit` and `stealing_method` (`oldest`, `newest`,
    `skip`) on sounds.
  - The media controller starts each sound as its message arrives, not at
    the next frame.
  See [How sounds are mixed](media/sound.md#how-sounds-are-mixed).

## 0.0.44 (2026-11-29)

- **`vuk it --font NAME`**, in a machine folder, sets every text's font
  (`media: font:`), keeping the config's comments. The name has to be one
  `vuk what fonts` lists. See [The vuk command](tools/cli.md).
- The testing page lists `game.scene()`, `game.screen()`, `game.images()`
  and `game.sounds()`.

## 0.0.43 (2026-11-29)

- **A game's modes are found in `modes/`:** every folder there is a mode,
  loaded without a config entry. `modes:` now lists only vukery's optional
  built-in modes (bonus, high score, tilt), and sits at the top of the
  examples' configs. A game mode or a core one (attract, game) listed there
  stops the machine with a message saying to remove it. **To update a game:**
  remove its own modes from `modes:`, and leave the optional built-in ones.
  See [Modes](modes/index.md).

## 0.0.42 (2026-11-29)

- **Images in scenes:** `Image("attract")` shows `assets/images/attract.png`
  (or `.jpg`), as big as fits in proportion, or at a `width` or `height` you
  give. It enters, exits, moves and blinks like any actor. A scene naming an
  image that isn't there stops the machine with a message.
  See [`Image`](media/actors.md#image).
- `game.images()` in specs lists the images on a display.
- `examples/display`'s start screen has a picture behind it.

## 0.0.41 (2026-11-29)

- **Drop targets**, MPF's `drop_targets:` and `drop_target_banks:`: down and up
  from the switch, reset and knockdown coils, keep up, ignoring the switches
  while a coil fires, reset retries, reset on complete, and ball search. See
  [Drop targets](devices/drop-targets.md).
- vukery now posts MPF's `machine_reset_phase_3` at power on, so devices with
  the default `reset_events` (drop targets, ball holds, multiballs) reset then.

## 0.0.40 (2026-11-29)

- **Linux and macOS only.** vukery doesn't support Windows: `vuk` stops with a
  message there. See [What you need](getting-started/index.md#what-you-need).

## 0.0.39 (2026-11-29)

- **Fonts:** a text uses any font installed on the computer, or one in
  `assets/fonts/` by file name. Set it on a `Text` (`font=`), a `Scene` (every
  text in it), a mode (`font = ...`, built-in modes too), or the whole
  machine (`media: font:`); a name that isn't found falls back, with a
  warning. See [Fonts](media/actors.md#fonts).
- **`vuk what fonts`** lists every font a text can use, ready to copy: the
  machine's own, then the computer's. **`vuk what screens`** numbers the
  monitors for a display's `screen:`.

## 0.0.38 (2026-11-28)

- **Bonus**, an optional built-in mode, as MPF's `bonus`: the end-of-ball bonus
  counted up entry by entry (points, or a function of the mode, times a player
  variable), the multiplier, hurry-up on `flipper_cancel`, `end_bonus_event`,
  rounding, `keep_multiplier`. See [Bonus](modes/built-in/bonus.md).
- **Specs:** `game.last_posted(event)` gives the arguments an event was last
  posted with.

## 0.0.37 (2026-11-28)

- **`vuk on` sets the whole machine up**, so a game needs no setup files of its
  own: besides the service and the udev rules, it joins you to `dialout` for
  the serial ports, and logs you in to the desktop at boot with no screen
  blanking: with lightdm (Xubuntu), with no mouse cursor either; with GDM
  (Ubuntu), on Xorg, with GNOME's idle blanking and lock screen off.
  `vuk off --remove` takes it all away, and puts GDM's config back.
- **No mouse cursor** over the full-screen displays `vuk us` opens, on any
  desktop. See [Running a machine](running/index.md#from-boot-vuk-up).

## 0.0.36 (2026-11-28)

- **`vuk on` and `vuk off`:** run the game as a systemd service on the machine
  (Linux): from boot, once the display is up, started again if it stops, the
  screen kept from blanking, and udev rules that keep ModemManager off the
  FAST boards. `--status`, `--print` and `--remove`. See
  [Running a machine](running/index.md#from-boot-vuk-up).
- **Every command reads as "vuk ___":** `vuk health` is now `vuk what`, and the
  `vuk test` alias is gone (`vuk you` runs the specs). The planned commands are
  `vuk up` (a view of a running game), `vuk with` (a prompt in it),
  `vuk around` (the hardware), `vuk this` (add a mode, show or scene),
  `vuk knows` (wiring) and `vuk that` (typed stubs).
- **`vuk us` stops cleanly on SIGTERM** (systemd, `kill`), and on Ctrl-C even
  when a script started it in the background.
- **One `vuk us` at a time on real hardware:** a second one would talk to the
  same serial ports. It says which process has them.
- **FAST:** the LED port's four `XX:N` answers at startup, to the empty lines
  that clear its buffer, are expected: logged at debug, not as warnings.

## 0.0.35 (2026-11-28)

- **Real serial ports:** vukery opens a FAST controller's ports with pyserial
  (Linux and macOS), and `port: auto` finds them by USB ID. Until now only
  MPF's mock boards were ever connected, so a real machine couldn't start.
  [COMBAT](https://github.com/deathsave/combat)'s Nano now starts: ports
  detected, boards registered, attract mode.
- **Mode folders** with nothing but caches in them (left by an MPF branch of
  the same checkout) aren't taken for modes.

## 0.0.34 (2026-11-27)

- **Ball devices, as MPF's:** troughs, plunger lanes, kickers and locks.
  Counting by ball switches (with MPF's 500ms count delays and a jam switch)
  or by an entrance switch, eject confirmation, retries with jam and retry
  pulses, `max_eject_attempts`, missing and unexpected balls, chained ejects
  (the shooter lane asks the trough), `eject_all_events`, and collecting
  balls before a game. See [Ball devices](devices/ball-devices.md).
- **The playfield counts its balls**, as MPF's: confirmed ejects add, captures
  subtract, and ball search runs while it has any. `default_source_device`
  is used now; `playfield.add_ball()` serves balls.
- **Ball holds** (`ball_holds:`) and **multiballs** (`multiballs:`), MPF's
  devices, with `event: delay` for any of their events.
- **Scoring:** an entry can be a tuple, to change several variables at once:
  `(Score(1000, block=True), Award(mb_score=1000))`.
- **Ball saves:** `auto_launch: false` leaves the new ball in the plunger lane.
- **Specs:** `game.settle()` lets devices count their balls; `game.drain()`
  waits a second after the trough counts the ball, and lets a ball on its way
  to the playfield get there first.

## 0.0.33 (2026-11-27)

- **Docs:** every mention of [COMBAT](https://github.com/deathsave/combat)
  links to its repo, and a spec keeps it that way.

## 0.0.32 (2026-11-27)

- **Docs site:** `/modes/` and `/getting-started/` no longer redirect to
  themselves. Their redirects from 0.0.30 pointed from a page's own address;
  a spec now refuses that.

## 0.0.31 (2026-11-27)

- **Configuration reference:** `examples/reference` uses every config
  setting vukery supports, each with its default and choices, and the
  docs' new [Configuration reference](reference/config.md) page
  shows its files. Its specs fail when vukery gains a setting it doesn't show.
- **Unknown settings are refused everywhere:** `hardware:`, `game:`,
  `media:`, `player_vars:` and `fast:` (and its `net:`, `io_loop:` and
  `rgb:`) now name a setting they don't know, as the other sections do.
- `switches: type: NO` works unquoted (YAML reads a bare `NO` as false).
- **Docs site:** Google Analytics.

## 0.0.30 (2026-11-27)

- **Docs site:** the whole menu stays open from page to page, pages show
  breadcrumbs and load in place, and the pages that moved in 0.0.29 redirect
  to their new places.

## 0.0.29 (2026-11-27)

- **Ball search**, MPF's: when the playfield goes quiet with a ball on it,
  ball devices, slingshots and bumpers, and a game's own devices fire in
  order, in three phases; then it gives up with a new ball (or ends the ball
  or game). Lost balls that turn up later are found, not drained. Set up in
  `playfields: playfield:`. See [Ball search](devices/ball-search.md).
- `game.end_game()`.
- **Strict types and lint, checked in CI:** pyright (strict) and ruff now run
  on every push, on all of vukery except the files copied from MPF. Specs,
  types and lint are separate workflows, each with a badge in the README.
- **The docs are reorganized:** seven sections instead of seventeen pages,
  with built-in modes under Modes and devices and hardware under Machine.

## 0.0.28 (2026-11-26)

- **Ball saves**, MPF's `ball_saves:` device: as many as a game needs, each
  enabled by its events or from a mode, with its clock, hurry-up, grace
  period, how many balls, only the last ball, and eject delay. See
  [Ball saves](devices/ball-saves.md).
- **MPF's color names** (the web's: `orange`, `red`, `off`…) work wherever a
  color does, so MPF shows that use them carry over.

## 0.0.27 (2026-11-26)

- **Tilt** (MPF's `tilt`), an optional built-in mode: plumb bob warnings,
  tilt, slam tilt, waiting for the balls and the bob to settle. Its look is
  a scene, how long it stays and a sound for each warning and for the tilt.
  See [Tilt](modes/built-in/tilt.md).
- **A ball's modes stop inside `ball_ending`**, as in MPF: earlier than
  before, so handlers that wait on `ball_ending` (tilt) run with them
  stopped.
- `game.tilted` and `game.slam_tilted`, and ball devices post MPF's
  `balldevice_<name>_ball_enter`.

## 0.0.26 (2026-11-26)

- **Dual-wound flippers and EOS switches**, as MPF's: `hold_coil`,
  `eos_switch`, `use_eos`, `repulse_on_eos_open`. Each kind of flipper sets
  MPF's hardware rules (on FAST, driver modes 18, 75 and 20). `vuk me` shows
  which coils the rules hold on. See [Flippers](devices/flippers.md).

## 0.0.25 (2026-11-26)

- **Fixed:** specs wrote high score tables into the machine's `data/`
  folder, so one run changed the next. The spec rig now keeps a machine's
  data in a temporary folder (`GameRig(data_dir=...)` to choose).

## 0.0.24 (2026-11-26)

- **Built-in modes are sealed.** A game customizes one with a subclass that
  changes only what the mode declares (settings, look, hooks); anything else
  is refused with a list of what can change. Optional built-ins can be
  replaced by a game's own mode of the same name; core ones (attract, game)
  can't. See [Modes](modes/index.md#built-in-modes).
- **High score** (MPF's `high_score`), the first optional built-in: list it
  in `modes:`. Initials with the flippers and start, the award screens, and
  tables saved in `data/high_scores.yaml`. See [High score](modes/built-in/high-score.md).
- **`use_wait_queue`** (MPF's): a mode started by a queue event such as
  `game_ending` holds it until the mode stops.
- **Values from modes:** `self.publish(countdown=10)` is `{frenzy.countdown}`
  in a scene.
- New matcher: `expect(x).to_be(y)`, the same object.
- The examples and new machines tag their flipper buttons (`left_flipper`,
  `right_flipper`), and new machines keep `data/` out of git.

## 0.0.23 (2026-11-26)

- **Keys in `vuk me`:** MPF's `keyboard:` section, so an MPF machine's
  carries over. A key holds a switch (`toggle`, `invert`) or posts an event
  with `params`, with `ctrl+`, `shift+` and `alt+` combinations. Simulated
  platforms only, as clicks. `examples/basic` and new machines from `vuk it`
  have start, flipper and trough keys. See [the dashboard](tools/dashboard.md#keys).
- **Your own playfield and backbox in `vuk me`:** put `playfield.jpg` or
  `backbox.png` (or both) in the machine's `assets/images/`, and `vuk me`
  draws them instead of the wooden ones. An MPF machine's Monitor playfield
  lines up with its migrated positions. See
  [the dashboard](tools/dashboard.md#your-own-playfield-and-backbox).
- **Fixed:** files a machine started from its own folder (`.`) passed to
  media controllers were relative paths; the machine folder is now made
  absolute when the config loads.

## 0.0.22 (2026-11-26)

- **Fixed:** sounds that started before a media controller connected were
  never heard: the attract music, which starts at power-on, before `vuk me`'s
  dashboard or `vuk us`'s displays connect. A media controller that connects
  late now picks up what's playing, from where it is.
- **Fixed:** `.ogg`, `.mp3` and other sounds played in silence. pyglet's
  FFmpeg binding returned no audio with FFmpeg 8.1 on macOS, so vukery now
  decodes every sound but `.wav` with the `ffmpeg` command: short sounds
  once, into memory, and music as it plays. `vuk health` checks for the
  command.

## 0.0.21 (2026-11-26)

- **Sound.** Every file in `assets/sounds/` is a sound; MPF's `sounds:`,
  `sound_pools:` and `sound_system: tracks:` give them settings, so an MPF
  machine's sound config carries over. Modes `play_sound(...)` with MPF's
  `sound_player` options (`volume`, `loops`, `priority`, `start_at`, `delay`,
  `max_queue_time`) and `stop_sound(...)`. The media controller mixes as MPF
  does: track limits, priorities, queueing, loops and ducking. `vuk me` plays
  sound, and so does the first display's media controller in `vuk us`. See
  [Sound](media/sound.md).
- **Specs:** `expect(game).to_have_played("name")`, `game.sounds()`. The
  rig now listens from power-on.
- `examples/display` beeps when its target is hit.

## 0.0.20 (2026-11-26)

- **Scenes are clipped to their display:** an actor moving past the edge is
  cut off there, in `vuk me`'s display panes too.
- **Any player's values:** `{players[2].score:,}` (MPF: `(player2|score)`),
  empty until that player exists.
- **Fixed:** `vuk me` clipped its scrolling list with the wrong scale on
  HiDPI screens.
- **Plunger lanes:** a ball device with `mechanical_eject: true`, and
  `eject_targets:` on the trough. On the simulated platforms an eject moves
  the ball into its target, as on MPF's smart_virtual platform: after
  pressing start, the ball sits in the shooter lane until you shoot it
  (click its switch in `vuk me`). Balls start only in troughs, and only a
  device tagged `drain` reports drains.

## 0.0.19 (2026-11-26)

- **Actors move and blink.** `.moves(x=, y=, seconds=, repeat=, back=)` moves
  any actor from where it's placed to another point: once, there and back,
  or over and over (a scroll). `.blinks(every=, times=, fade=)` turns it off
  and on, or fades it out and in (MPF's pulsate). See
  [Displays and scenes](media/actors.md#animations-moves-blinks-and-appearing).
- `game.screen()` lists only what's visible at that moment.
- The display examples blink, fade and move.

## 0.0.18 (2026-11-26)

- **Shows:** YAML files in their mode's folder, played with
  `self.play_show(...)` and MPF's `show_player` options. Write one as a
  frames grid over a light group, or as MPF's list of steps (lights, coils,
  events, fades). Tokens, loops, speed, keys, pause and resume, and MPF's
  built-in shows. See [Shows](media/shows.md).
- **The light stack:** each light shows its highest-priority color, as in
  MPF. Shows borrow lights and give them back when they stop; a mode's shows
  stop with the mode.
- **Light groups:** `light_groups:` in `machine.yaml`, ordered lists of
  lights that work like a light.
- **Scenes replace slides:** a `Scene` holds actors (`Text`, or another
  scene placed inside it). Actors can `.enters(side)` and `.exits(side)`.
  Scenes are `@scene` functions in a mode's `scenes.py`, shown with
  `self.show_scene(...)`. The media protocol is now version 2. See
  [Displays and scenes](media/scenes.md).
- **Coil starting points:** the [Coils](devices/coils.md) page has typical
  settings for each kind of coil, from 46 public MPF machines.
- **Indented YAML:** examples, the machine template and the docs write one
  setting per line, with bare hardware numbers (`number: 1`). Coils read a
  bare number as text, as switches and lights already did. `vuk me` writes
  pane sizes the same way.
- **`vuk doctor` is now `vuk health`.** It reports the version that's
  actually running (editable installs included), where vukery was installed
  from, pyglet, and whether pyglet found FFmpeg's libraries.
- **Specs** use `expect(...)` everywhere; new matchers: `not_to_equal`,
  `to_be_true` / `to_be_false`, `to_be_none`, `to_contain`,
  `to_be_close_to`, `to_be_greater_than` / `to_be_less_than`.

## 0.0.17 (2026-11-26)

- **Coverage from 74% to 83%:** 78 new specs.
  - **FAST Nano:** MPF's single-wound and dual-wound flipper rule
    scenarios (the exact serial commands), an RGB processor reboot, and the
    messages for switch and driver numbers that don't exist.
  - **Switches held down** (`@on.switch(..., hold=2)`), including across
    balls, plus `events_when_activated` / `deactivated`.
  - Light channel orders, `previous`, RGBW and fades; coil limits; extra
    balls and `player_vars:`; environment folders; and the error messages
    for config, machine, slides and scoring mistakes.
  - The FAST EXP board code isn't counted until EXP support is built: nothing
    can run it yet.
- **Fixed:** `vuk you <test path>` measured the tests instead of the code (a
  bare `--cov` took the path as its value).
- **Fixed:** a machine that failed while setting up left its event loop open.

## 0.0.16 (2026-11-26)

- **Code coverage:** `vuk you` measures how much code the specs run
  (pytest-cov, branches included): a machine's `modes/`, or vukery itself
  when run in vukery. `--no-cov` turns it off. New machines get pytest-cov.
- **`vuk you` is how vukery's own suite runs too** (`uv run vuk you`, here
  and in CI).
- **CI:** every push and pull request runs the specs with coverage on GitHub
  Actions. On `main` it redraws the coverage badge at the top of the README,
  kept on the `badges` branch, with no outside service.

## 0.0.15 (2026-11-26)

- **A mode is a folder, and its main file is `mode.py`:** `modes/<name>/mode.py`.
  Rename `modes/<name>/<name>.py` to `mode.py`; vukery tells you which.
- **Every folder in `modes/` needs a `mode.py`:** vukery checks when the
  machine starts (`modes/vukery/` excepted).
- **Split a mode into files:** `mode.py` keeps the class and what
  configures it (settings, scoring table); bigger parts go next to it
  (`slides.py`, helper code), imported with `from .slides import SLIDES`.
  That's the recommended layout; one file still works.
- `examples/display`, `examples/dual_display` and new machines from `vuk it`
  use split files; `examples/basic` stays in one file per mode.
- `config/dashboard.yaml`'s positions are where each light and switch
  physically sits.

## 0.0.14 (2026-11-25)

- **The dashboard's list is in two columns,** with 1.5× larger text. The
  list can be dragged to at most half the window.
- **The playfield sizes itself:** as wide as its 1:2 shape needs, at most a
  third of the window. The backbox and displays take the rest.
  `dashboard.yaml` now stores the list's width and the middle panes'
  heights (older files still load).
- **New playfield art** with flippers and an apron; a flipper is drawn
  raised over it while its coil is on.

## 0.0.13 (2026-11-25)

- **A simpler `vuk me` dashboard:**
  - one **list** pane (40%, full height) with the game, switches, lights,
    coils and devices, in fixed-size text, with a scrollbar;
  - a **backbox** pane, a pane for **each display**, and the **playfield**.
- **Place switches and lights** by dragging them from the list into the
  backbox or onto the playfield; drag them back to take them off. Positions
  are fractions of the pane, so they follow it when it's resized.
  Unplaced items no longer appear on the playfield.
- **A quick click taps a switch;** holding presses it. Dragging never
  presses one.
- **The backbox stays square and the playfield 1:2,** however their panes
  are sized; placed items stay put.
- **The dashboard opens as a resizable 1280×800 window.**
- `config/dashboard.yaml` has the new panes (`list`, `backbox`, one per
  display, `playfield`) and `backbox:` positions. `arrangement_lock` also
  stops placing.

## 0.0.12 (2026-11-25)

- **No more `vuk mc`.** `vuk us` starts each display's window itself
  (`python -m vukery.mc`), and `vuk me` draws the displays in its backbox.
  To restart a display or look at one in a window:
  `uv run python -m vukery.mc . --display main --windowed`.

## 0.0.11 (2026-11-25)

- **Resizable `vuk me` panes:** drag the edge between two panes. Letting go
  saves every pane's size, as a % of the window to the nearest tenth, to
  `config/dashboard.yaml`. `arrangement_lock: true` stops resizing.
- **`config/dashboard.yaml`** holds the dashboard's settings, including the
  playfield positions that were in `machine.yaml`. `vuk it` creates it.
- **Larger text on the dashboard,** growing with the window.
- **Wood backbox and playfield backgrounds,** with the displays and
  playfield items drawn on top.
- Ball device switches share one label on the playfield.

## 0.0.10 (2026-11-25)

- **`vuk you` runs a machine's specs** with pytest, always in the test
  environment. Extra arguments go to pytest (`vuk you -k scoring`).
  `vuk test` is an alias.
- New machines, the examples and the docs use `uv run vuk you`.

## 0.0.9 (2026-11-25)

- **`vuk it NAME` creates a machine folder,** much like `rails new`. You get:
  - a commented machine config, with development and production
    environments;
  - a base mode and specs for the whole game flow;
  - asset folders and `modes/vukery/`;
  - a `pyproject.toml` that pins vukery.

  Leave out the name and it asks. It replaces the planned `vuk new`.
- **`vuk us` runs a machine** (it was `vuk it`): the game and its displays,
  full screen.
- **Getting started** now walks through installing `vuk` and making a
  machine.

## 0.0.8 (2026-11-25)

- **`vuk me`:** play a game on your computer with a full-screen dashboard
  in three columns:
  - switches, lights, coils and other devices;
  - a virtual backbox with the game's displays, over the game and its
    running modes;
  - a virtual playfield to click.

  Positions go in a new `dashboard: playfield:` config section. The
  dashboard can never fire a coil. It replaces the planned `vuk view`.
- **`vuk it` is how a machine runs:** displays open full screen, each on
  its own monitor (`screen:` picks one). `vuk mc --windowed` opens a
  display at its configured size.
- **The examples page links to every example** on GitHub, ready to copy.
- `examples/basic` gets a light, lit while Frenzy runs.

## 0.0.7 (2026-11-25)

- **Every earlier push now has a version and a tag** (v0.0.1 to v0.0.6),
  as if vukery had been versioned from the start. The planning commits are
  squashed into one. Code is unchanged.
- **The README says who vukery is for:** developers who don't mind writing
  a little Python, and tech-savvy LLM users.

## 0.0.6 (2026-11-25)

- **The README opens with "Get VUKed!":** an AI-assisted total vukery of a
  pinball framework with a different mission. Its status line now reflects
  what's built.
- **Contributing:** vukery is an AI-driven project. Pull requests are
  welcome but will probably not be merged; issues are welcome; forking is
  encouraged ("vuk yourself"). The policy is in `CONTRIBUTING.md` and on
  the docs site.

## 0.0.5 (2026-11-25)

- **Versioning:** the version lives only in `pyproject.toml`, and
  `vuk --version` prints it. Every push to `main` bumps the last digit and
  is tagged.
- **This changelog.**

## 0.0.4 (2026-11-25)

- **Scoring:** `scoring` tables on modes (`Score`, `Award`, functions);
  MPF's per-variable scoring blocks; `BLOCK`; score adjusters for
  multipliers.
- **A Modes page** in the docs: priority, scoring, blocking and adjusters.
- **Examples:** `basic` gets a Frenzy mode for priority and blocking, and
  every example is commented for game makers.

## 0.0.3 (2026-11-25)

- **Game engine:**
  - events with MPF's ordering rules;
  - modes with priorities and MPF's lifecycle;
  - the async game loop (players, balls, turns, extra balls);
  - attract;
  - switches and player variables;
  - config with `development` / `test` / `production` environments;
  - the simulated `development` and `test` platforms, a simple trough,
    single-wound flippers and autofire coils.
- **Displays:** text slides with live player values on any number of
  displays, drawn by the pyglet media controller (one process per display)
  over vukery's JSON media protocol. The config decides whether a media
  controller loads.
- **Tools:** `vuk it` runs a game from its folder; `vuk mc`.
- **Testing:** RSpec-style specs on virtual time (`GameRig`, `expect`).
- **Examples:** `basic`, `display` and `dual_display`.
- MkDocs installs by default; tools run through `uv`.

## 0.0.2 (2026-11-25)

- **Hardware:** the FAST Nano's NET and RGB ports, ported from MPF and
  tested against MPF's mock boards; port auto-detection. Not yet tried on a
  real machine.
- **Devices:** coils with limits enforced in the engine; lights (MPF's
  channel numbering, colors, fades, RGBW).
- **Logging** in MPF's format, one file per environment, with dotted
  component names; `VUK_ENV` and `VUK_LOG`.
- **The `vuk` command,** with `vuk doctor`.
- **The first user docs.**

## 0.0.1 (2026-11-23)

- **The plan:** the repo, license, project conventions, the MPF import
  script (pinned to MPF 0.57.x), the pyglet media controller choice,
  Python 3.15, and RSpec-style test tooling.
