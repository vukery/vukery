# Status

This page is for vukery **<!--version-->0.4.22<!--/version-->**. It lists what exists today, so the
rest of the docs never describe something as if it already works. It follows the
sidebar: each part links to its page, and says what comes later.

## Getting started

- **[Operating systems](../getting-started/index.md#what-you-need):** Linux (machines,
  and working on games) and macOS (working on games). **Windows isn't supported**,
  and isn't planned.
- **[The game engine](../getting-started/writing-a-game.md):** MPF's event rules,
  modes, the game loop (players, balls, turns, extra balls; `is_ball_in_play`,
  `is_ball_ending`), attract, switches, player variables, config with environments.
- **[Examples](../getting-started/examples.md):** `examples/basic` (no media),
  `examples/comets` (a whole table to play in `vuk me`), `examples/display` (one display), `examples/dual_display` (two displays),
  `examples/lanes` (groups, a bank and a ladder) and `examples/reference` (every
  config setting).
- **[Names](../getting-started/coming-from-mpf.md):** MPF's, except names that
  repeated their place (shorter) and yes-or-no ones (questions: `is_game`,
  `will_block`, `is_auto_launch: false`), in game code and in the config, in one
  table. An old name is refused, with the new one.

## Game code

- **[Modes](../modes/index.md):** found from the `modes/` folder; tags; lights,
  scenes and repeats that end with their mode (or outlast it); a mode that stops
  after some seconds (`stop_after`, `self.stop(after=…)`); `self.pulse`; cues, for
  `vuk me` and specs.
- **[Scoring](../modes/scoring.md):** scoring tables (`Score`, `Award`, functions,
  switch groups as keys), MPF's per-variable scoring blocks, `BLOCK`, score
  adjusters (multipliers).
- **[Groups, banks and ladders](../modes/groups.md):** `switch_groups:` (`@on.switch`
  on a group, with `index`), light groups, `Bank` (lane change, in order), `Ladder`
  (up or down, lighting or putting out) and `Counter`, each kept per player, with named
  steps and a game's own look. State machines from these parts, in a line or branching.
  **Not yet:** ordering a group by where it sits on the playfield.
- **[Rules from parts](../modes/rules.md):** MPF's logic blocks as recipes, each from a game that
  runs it: state machines, timers and hurry-ups, both flippers held, shots in a row, combos,
  spinners, chimes, gates held by a coil, achievements and chance.
- **[Shots](../modes/shots.md):** lit on events, hit by switches or events while lit, for a time
  or until hit, missed on events, blocking, a show while lit, kept per player or not; a subclass's
  own hit. Skill shots and extra balls are shots.
- **[Extra balls](../modes/extra-balls.md):** lit, collected at a shot or awarded outright,
  `max_per_game`, each player's own, a show while lit. **Not yet:** MPF's `extra_ball_groups:`.
- **[Carousels](../modes/carousels.md):** scenes in turn, each for a while, turned by hand
  either way, sliding in from that side, a show as it turns; several items sharing a scene with
  their own values.
- **[Handing the machine over](../modes/handing-over.md):** a mode takes the switches (sharing
  some), ball search stopping, and gives them back as at power-on, balls collected; running
  another program from a mode is a recipe. It has run only in `vuk me` so far.
- **[Skill shots](../modes/skill-shots.md):** lit by the ball's launch, or a window before
  it, hit or missed, blocking, a show while lit.
- **[Mystery awards](../modes/mystery.md):** prizes by chance, with weights, events, shows
  and scenes; a spin with vukery's own tick (or a show) and the word MYSTERY, or at once. **Not yet:** a fixed
  order, for competition play.
- **Chance:** `machine.random`, the one source of chance for game code
  ([fixed in specs](../testing/writing-specs.md#fixing-what-chance-picks)).

## Built-in modes

- **[Attract and game](../modes/built-in/attract-and-game.md)** (core),
  **[bonus](../modes/built-in/bonus.md)**, **[high score](../modes/built-in/high-score.md)**,
  **[info lights](../modes/built-in/info-lights.md)** (the backglass's ball, players, tilt, game
  over and match), **[match](../modes/built-in/match.md)**, **[replay](../modes/built-in/replay.md)**
  (levels, adjusting by the share of players who earn one or by the scores that do)
  and **[tilt](../modes/built-in/tilt.md)** (optional). A game changes one with a
  subclass: its settings and look, and its public steps (`super()` keeps the
  default; private names are refused); it replaces only the optional ones.
- **[Credits](../modes/built-in/credits.md):** coin switches, pricing with deals, a
  credit for each player, credits for matches, replays and whatever a game awards, a
  maximum, earnings. Tried in specs, not with a coin mech yet. **Not yet:** MPF's
  expiration times, coin lockout output, service credit switch and tokens.
- **[Maintenance](../modes/built-in/maintenance.md):** any time (it ends a game going
  on), from start + both flippers or service buttons: the switch, coil and light
  tests, adjustments (with their resets), coil strength, audits, a game's own menu
  items, and RESTART and UPDATE under `vuk up` or vukery-os. On by default in
  production and test, off in development (`maintenance: is_enabled`).

## Shows, scenes and sound

- **[Shows](../media/shows.md):** `@show` functions in Python, as steps or a frames
  grid; lights, coils, events, sounds, the mode's scenes and other shows, each lasting as
  long as the show (sounds play out); MPF's `show_player` options, YAML shows (lights, coils
  and events), tokens and built-in shows.
- **[Scenes](../media/scenes.md):** texts, outlined and shadowed, images (PNG and JPEG,
  crossfading when their name changes, turned about a pivot, tinted, shown in part as meters,
  and sprite sheets), videos (MP4 and MOV, without their sound, once or looping),
  GLSL shaders written as Shadertoy's are (their uniforms from live values, reading a
  picture), shapes (lines, polygons, circles, arcs) and nested scenes, on any number of
  displays; priorities, overlays, rounded corners, scenes that push each other out, entrances
  and exits, moves, blinks and appearing, opacity, live player values, actors' numbers from
  values, numbers that count, fonts (a machine's own drawn with its file's weight and slant);
  displays keep their shape full screen, with black bars on a monitor of another; attract waits until every display has loaded; the media
  protocol (version 3). **Not yet:** sound in scenes, and shaders reading a display's picture.
- **[Sound](../media/sound.md):** sounds from `assets/sounds/` (a folder for each
  track, numbered files as a pool), MPF's `sounds:`, `sound_pools:` and tracks;
  `play_sound` with MPF's `sound_player` options; a mode's `sounds` table and its
  `Music`; priorities, queueing, stealing, loops, fades, crossfades and ducking;
  events as a sound starts and ends, at its markers, and as it's about to finish; sounds in
  shows; `play_sound` with a list, played at random.

## Devices

- **[Switches](../devices/switches.md):** NO and NC, FAST debounce, tags and their
  events, switch groups; `is_wired: false` for what isn't in the machine yet (coils
  and lights too).
- **[Lights](../devices/lights.md):** MPF's channel numbering, colors, fades, RGBW,
  the priority stack, light groups; a mode lights them steady or flashing, the first
  of a group, or exactly a set worked out from the game.
- **[Segment displays](../devices/segment-displays.md):** `number`, `size` and
  `default_color`, the text stack, texts from a mode that end with it, flashing, an
  event as what shows changes (for a game's own board), drawn in `vuk me`. vukery
  drives no segment display board itself. **Not yet:** colors per text or digit,
  transitions, flash masks, dots and commas.
- **[Coils](../devices/coils.md):** MPF's settings, limits enforced in the engine,
  and an operator's strength for each.
- **[Flippers and autofire coils](../devices/flippers.md):** single- and dual-wound,
  with or without EOS, slingshots and pop bumpers; each press of a flipper's button
  is logged.
- **[Drop targets](../devices/drop-targets.md):** targets and banks, reset and
  knockdown coils and their retries, keep up, self-dropping targets, ball search.
  **Not yet:** MPF's coil queueing (`*_max_wait_ms`).
- **[Ball devices](../devices/ball-devices.md):** troughs, plunger lanes, kickers and
  locks, counted by ball switches or an entrance switch; eject confirmation, retries,
  jams, missing and unexpected balls, chained ejects, collecting balls. **Not yet:**
  hold-coil ejectors and `confirm_eject_type`.
- **[Ball holds](../devices/ball-holds.md), [multiballs](../devices/multiballs.md) and
  [ball saves](../devices/ball-saves.md):** declared on their mode, or as MPF's
  devices, a ball save's delayed ejects among them; multiball locks (`MultiballLock`, each player's count) and add-a-ball (`AddABall`).
- **[Ball search](../devices/ball-search.md):** MPF's three phases, with every kind
  of device that can free a ball, giving up, and lost balls found again.

## Testing

- **[Specs](../testing/index.md):** RSpec-style, on virtual time, with `GameRig`
  and `expect`; every spec gets its `game`; on every core; a coverage floor
  (`fail_under`). `vuk you` keeps each spec's history, tells a flaky spec and finds
  the pick it fails on (`--entirely`: every spec that can fail by chance).

## Hardware

- **[FAST Nano and Neuron](../hardware/fast.md):** the NET port (switches, coils,
  hardware rules, firmware checks, reboots) and the RGB port (LEDs), tested
  against MPF's mock boards, with port auto-detection. Runs
  [COMBAT](https://github.com/deathsave/combat)'s Nano and three I/O boards at the
  shop. The Neuron's switches and coils pass MPF's Neuron scenarios. **Not yet:** a Neuron on a
  machine, and EXP boards (their lights).
- **[FAST Retro and System 11](../hardware/system11.md):** the FAST Retro controller
  (`controller: sys11`, built for Swords of Vengeance) with System 11 switch, coil and lamp
  numbers, matrix lamps (`subtype: matrix`, `L1:`) and GI strings (`subtype: gi`,
  `GI:`), plus MPF's A/C relay overlay (`system11:`) copied from MPF's
  `System11OverlayPlatform` (mode 25 virtual relay switch or timed switching,
  `a`/`c` coil sides, prefer-side events and queues). Tested against MPF's mock
  Retro board and virtual-time specs of the overlay, and runs a real machine
  (Swords of Vengeance). **Not yet:** FAST Retro on WPC (`wpc89`, `wpc95`), until a game
  has one. MPF's `digital_outputs:` and `diverters:` are
  [Python mode recipes](../modes/rules.md), not YAML sections.
- **[CobraPin and legacy OPP boards](../hardware/cobrapin.md):** switches, coils,
  hardware rules, LEDs and lamps, tested against mock boards that answer as a real
  machine's did. Runs [Grand Prix](https://github.com/deathsave/grand-prix)'s four
  legacy boards and a CobraPin; not every coil and lamp has been checked. **Not yet:**
  matrixes, servos and delayed pulses.
- **[Serial ports](../hardware/serial-ports.md):** a game's own boards, written to
  from a mode, by device or found by USB ID. **Not yet:** reading what a board sends.

## Running a machine

- **[vukery-os](../running/vukery-os.md):** a USB installer (Debian with no desktop)
  that installs to the machine's disk and boots straight into the game: read-only,
  in two slots, updated with `vukery-os update` or from a stick. A game comes from
  the stick, git, `vuk in`, or SSH. It runs both machines.
- **[`vuk up`](../running/index.md#from-boot-vuk-up):** a desktop Linux running the
  game from boot.
- **[Settings and audits](../running/settings-and-audits.md):** `machine_vars:`,
  `settings:` (every machine has `volume`, `balls_per_game` and `free_play`) and the
  auditor (switches, events, player audits, missing switches, the totals); MPF's
  files are read as they are.
- **[Logging](../running/logging.md):** MPF's line format, one file per environment,
  rotated and gzipped, per-component levels, `VUK_LOG`, everything (`debug`) by
  default; each run names vukery's and the game's versions, and each game and ball
  says whose it is.

## Tools

- **[The `vuk` command](../tools/cli.md):** `vuk it`, `vuk me`, `vuk us`, `vuk you`,
  `vuk up`, `vuk down`, `vuk on`, `vuk off`, `vuk update`, `vuk in`, `vuk over`, `vuk what` and
  `vuk with` work (with screenshots of every window, through
  [`machine.media.screenshots()`](../tools/cli.md#vuk-with)). **Not yet:** `vuk around`, `vuk this`, `vuk knows` and `vuk that`, which
  say they aren't built yet.
- **[The dashboard](../tools/dashboard.md) (`vuk me`):** a window on your computer (not a
  browser page), with the game's modes,
  switches, lights, segment displays, coils and devices; cueing a mode; the backbox,
  a pane per display and the playfield, with your own pictures; MPF's `keyboard:`
  keys; dragging things into place, saved to `config/dashboard.yaml`. It never fires
  coils. `vuk me --from` watches a running machine over ssh.
  **[Balls on the playfield](../tools/table.md):** levels, plastics and portals; flippers,
  devices, and rollovers, targets, drop targets, slingshots, pop bumpers and gates painted in
  its map, gates opening with their coils; spinners; the plunger, nudging, dragging balls, and
  editing the table in vuk me; [drawing its maps from a design](../tools/table.md#drawing-the-maps-from-a-design-vuk-out)
  (`vuk out`), and editing it in 3D with vukery-pg (`vuk playground`). **Not yet:** magnets, rising posts, VUKs and kickbacks; the design's plastics,
  art and `table:` section.
- **[Replaying a game](../tools/over.md) (`vuk over`)**,
  **[what smells](../tools/smells.md)**, **[what survives](../tools/survives.md)** and
  **[what it weighs](../tools/weighs.md).**

## Reference

- **[Configuration reference](config.md):** every setting in one specced machine;
  unknown settings are refused in every section.
- **[API reference](api/index.md):** every class, function, method, property and
  setting a game can use, from their docstrings and with their types; a spec fails when one has
  none. Each page opens with a table of what's on it, and each class has the example its guide
  introduces it with, a link to that section, and the events it posts.

## What vukery is tested against

- **MPF's own tests.** vukery's FAST tests use MPF's mock FAST boards and read
  the expected serial traffic straight out of MPF's test files.
- **[COMBAT](https://github.com/deathsave/combat)**, the first game to move to vukery, which runs on a FAST Nano.
- **[Grand Prix](https://github.com/deathsave/grand-prix)**, the second, which runs on
  four legacy OPP boards and a CobraPin.
