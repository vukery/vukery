# Status

This page is for vukery **<!--version-->0.0.71<!--/version-->**, in early development. This page lists what exists today, so the
rest of the docs never describe something as if it already works.

| Piece | Status | Docs |
|---|---|---|
| Operating systems | Linux (machines, and working on games) and macOS (working on games). **Windows isn't supported**, and isn't planned. | [What you need](getting-started/index.md#what-you-need) |
| `vuk` command | `vuk it`, `vuk me`, `vuk us` (simulated or real hardware), `vuk you`, `vuk on`, `vuk off` and `vuk what` work; the others say they aren't built yet. | [The vuk command](tools/cli.md) |
| Game engine | Built: MPF's event rules, modes, the game loop (players, balls, turns, extra balls), attract, switches, player variables, config with environments. Runs on the simulated platforms. | [Writing a game](getting-started/writing-a-game.md) |
| Modes and scoring | Built: modes found from the `modes/` folder, scoring tables (`Score`, `Award`, functions), MPF's per-variable scoring blocks, `BLOCK`, score adjusters (multipliers). | [Modes](modes/index.md) |
| Testing games | Built: RSpec-style specs on virtual time with `GameRig` and `expect`. | [Testing a game](getting-started/testing.md) |
| Examples | `examples/basic` (no media), `examples/display` (one display), `examples/dual_display` (two displays), `examples/lanes` (groups, a bank and a ladder) and `examples/reference` (every config setting). | [Examples](getting-started/examples.md) |
| Config reference | Complete: every setting in one specced machine; specs fail when a setting isn't shown, and unknown settings are refused in every section. | [Configuration reference](machine/config-reference.md) |
| Displays and scenes | Built: scenes of texts, images (`assets/images/`, PNG and JPEG) and nested scenes on any number of displays, full screen per monitor, scene priorities, entrances and exits, moves and blinks, live player values (in texts, colors and image names), fonts (system fonts or `assets/fonts/`, per text, scene, mode or machine), the pyglet media controller, the media protocol (version 2). Sprite sheets, video and sound in scenes come later. | [Displays and scenes](media/scenes.md) |
| Shows | Built: YAML shows in a mode's folder, as a frames grid or MPF's steps; lights, coils and events; tokens; MPF's `show_player` options and built-in shows. Sounds, scenes and shows inside a show come later. | [Shows](media/shows.md) |
| Logging | Built and started by `vuk me` and `vuk us`: MPF's line format, one file per environment, per-component levels, `VUK_LOG`. | [Logging](tools/logging.md) |
| FAST Nano: NET port | Built and tested against MPF's mock board: startup, switches, coils, hardware rules, firmware checks, reboot handling. Real serial ports (pyserial, Linux and macOS). Started on a real machine ([COMBAT](https://github.com/deathsave/combat)'s Nano, three I/O boards): ports detected, boards registered, and games played at the shop. | [FAST hardware](hardware/fast.md) |
| FAST Nano: RGB port | Built and tested: LEDs, colors, fades. | [FAST hardware](hardware/fast.md) |
| FAST port auto-detection | Built and tested (`port: auto`). | [FAST hardware](hardware/fast.md) |
| CobraPin, and legacy OPP boards | Built and tested against mock boards that answer as a real machine's did: startup, switches, coils, hardware rules, LEDs, lamps. Running on a real machine (four legacy boards and a CobraPin): startup, switches and a launched ball; its coils and lamps haven't all been checked. Matrixes, servos and delayed pulses come later. | [CobraPin hardware](hardware/cobrapin.md) |
| Serial ports | Built: a game's own boards (`serial_ports:`), written to from a mode; the environment decides whether the port opens (never in `test`, with `--hardware` in `development`); specs read what was written. Reading what a board sends comes later. | [Serial ports](hardware/serial-ports.md) |
| Switches | Built: MPF's `switches:` settings, NO and NC, FAST debounce, tags and their events, switch groups. | [Switches](devices/switches.md) |
| Coils | Built: MPF's settings, with limits enforced in the engine. | [Coils](devices/coils.md) |
| Ball devices | Built: MPF's `machine: balls_installed` and `min_balls`; MPF's ball devices (troughs, plunger lanes, kickers, locks): counting by ball switches or an entrance switch, eject confirmation, retries, jam and retry pulses, missing and unexpected balls, chained ejects, collecting balls, simulated as on smart_virtual; the playfield's ball count. Hold-coil ejectors and `confirm_eject_type` come later. | [Ball devices](devices/ball-devices.md) |
| Ball holds, multiballs | Built: MPF's `ball_holds:` and `multiballs:` devices, events with delays. Add-a-ball and `multiball_locks:` come later. | [Ball holds](devices/ball-holds.md), [Multiballs](devices/multiballs.md) |
| Drop targets | Built: MPF's `drop_targets:` and `drop_target_banks:` (reset and knockdown coils, keep up, ignoring the switches while a coil fires, reset retries, reset on complete, ball search). MPF's coil queueing (`*_max_wait_ms`) comes later. | [Drop targets](devices/drop-targets.md) |
| Flippers, autofire coils | Built: [flippers](devices/flippers.md), single- and dual-wound, with or without EOS (as MPF's), slingshots and pop bumpers. | [Flippers and autofire coils](devices/flippers.md) |
| Lights | Built: MPF's channel numbering, colors, fades, RGBW, MPF's priority stack, light groups. | [Lights](devices/lights.md) |
| FAST Neuron and EXP boards | Planned, after [COMBAT](https://github.com/deathsave/combat). | |
| Built-in modes | Built: attract and game (core), [bonus](modes/built-in/bonus.md), [high score](modes/built-in/high-score.md), [match](modes/built-in/match.md), [replay](modes/built-in/replay.md) (with levels and auto-adjusting) and [tilt](modes/built-in/tilt.md) (optional). Sealed: a game changes only what each declares, and replaces only the optional ones. | [Modes](modes/index.md#built-in-modes) |
| Groups, banks and ladders | Built: `switch_groups:` (`@on.switch` on a group, with `index`), light groups, `Bank` (lane change, in order) and `Ladder`, each kept per player. Ordering by playfield position is planned. | [Groups, banks and ladders](modes/groups.md) |
| Chance | Built: `machine.random`, the one source of chance for game code; `game.random(...)` fixes what it picks in a spec. | [Testing a game](getting-started/testing.md#fixing-what-chance-picks) |
| Ball saves | Built: MPF's `ball_saves:` device (timer, hurry-up, grace period, balls to save, only the last ball, eject delay). | [Ball saves](devices/ball-saves.md) |
| Ball search | Built: MPF's, on the playfield: the quiet timer, three phases, ball devices, autofire coils, drop targets and a game's own devices, giving up (new ball, end ball, end game), lost balls found again. | [Ball search](devices/ball-search.md) |
| Credits, other built-in modes | Planned: credits (coins, pricing, the credit a match or a replay awards in credit play). | |
| Maintenance | Built: the [maintenance mode](modes/built-in/maintenance.md), between games: start + both flippers (or service buttons), the switch, coil and light tests (grids with where each is wired; missing switches red; a game's switch sound), the adjustments page (with its resets) and the audits page (totals and high scores built in), and a game's own menu items; on by default in production and test, off in development (`maintenance: enabled`). | [Maintenance](modes/built-in/maintenance.md) |
| Settings and audits | Built: MPF's `machine_vars:` (kept in `data/machine_vars.yaml`), `settings:` and the auditor (on for every machine, as in MPF: switches, events and player audits, missing switches, in `data/audits.yaml`; MPF's file is read as is), `vuk what audits`. Every machine has `volume`, `balls_per_game` and `free_play` settings, and keeps its totals (games, balls, play time). The maintenance mode changes settings (ADJUSTMENTS, with RESET SETTINGS and RESET HIGH SCORES) and shows the audits. | [Settings, machine variables and audits](machine/settings-and-audits.md) |
| Sound | Built: sounds from `assets/sounds/`, MPF's `sounds:`, `sound_pools:` and tracks; `play_sound` with MPF's `sound_player` options; mixed with priorities, queueing, stealing (a sound never waits behind itself; MPF's `simultaneous_limit`), loops and ducking; played by `vuk me` and by `vuk us`. Fades, markers and sounds in shows come later. | [Sound](media/sound.md) |
| Video, sprite sheets | Planned. | |
| `vuk me` dashboard | Built: a scrolling list of the game, switches, lights, coils and devices; the backbox, a pane per display, and the playfield; clicking switches; MPF's `keyboard:` keys for switches and events; dragging switches and lights into the backbox or onto the playfield; resizable panes; all saved to `config/dashboard.yaml` (`arrangement_lock`). Your own playfield and backbox pictures from `assets/images/`. Never fires coils. | [The dashboard](tools/dashboard.md) |

## What vukery is tested against

- **MPF's own tests.** vukery's FAST tests use MPF's mock FAST boards and read
  the expected serial traffic straight out of MPF's test files.
- **[COMBAT](https://github.com/deathsave/combat)**, the first game to move to vukery, which runs on a FAST Nano.
