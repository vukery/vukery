# Writing a game

!!! note "0.0.x"
    The game engine runs on the simulated `development` and `test`
    platforms: switches, coils, lights, a simple trough, single- and dual-wound
    flippers, autofire coils, [multiballs](../devices/multiballs.md), the attract and game modes, and your own
    modes, [shows](../media/shows.md), and scenes on displays ([Displays and scenes](../media/scenes.md)).
    [Sound](../media/sound.md) too. The complete examples are
    [`examples/basic` and `examples/display`](examples.md).

## A game folder

```text
my_game/
  config/
    machine.yaml              the machine as a whole: optional modes, balls, settings
    switches.yaml             switches (and lights.yaml, coils.yaml…: below)
    environments/
      development.yaml        overrides for development (optional)
      test.yaml               overrides for tests (optional)
      production.yaml         overrides for the real machine
  modes/
    base/
      mode.py                 class Base(Mode)
  tests/
    test_my_game.py           specs
```

`config/` can hold any number of `.yaml` files. They're merged in
alphabetical order, then the environment's file (or every file in an
`environments/<name>/` folder) is merged on top.

### Which file each section goes in

A section works in any file, but by convention each has its own:

| File | What's in it | Sections |
|---|---|---|
| `machine.yaml` | The machine as a whole: its optional modes, balls, maintenance, settings and audits | `modes`, `machine`, `maintenance`, `settings`, `machine_vars`, `auditor`, `logging` |
| `switches.yaml` | Switches and switch groups | `switches`, `switch_groups` |
| `lights.yaml` | Lights and light groups | `lights`, `light_groups` |
| `coils.yaml` | Coils, and the hardware rules that fire them: flippers and autofire coils | `coils`, `flippers`, `autofire_coils` |
| `playfield.yaml` | The playfield and what balls go through: ball devices and drop targets | `playfields`, `ball_devices`, `drop_targets`, `drop_target_banks` |
| `game.yaml` | The game: balls, players, ball saves, ball holds and multiballs | `game`, `player_vars`, `ball_saves`, `ball_holds`, `multiballs` |
| `media.yaml` | What draws and plays: the media controller, displays and the sound system | `media`, `displays`, `sound_system` |
| `sounds.yaml` | Sounds and sound pools | `sounds`, `sound_pools` |
| `hardware.yaml` | The hardware platform and its boards (or in environments/production.yaml), and the game's own serial ports | `hardware`, `fast`, `cobrapin`, `serial_ports` |
| `keyboard.yaml` | Vuk me's keys | `keyboard` |
| `dashboard.yaml` | Vuk me's layout (vuk me writes this file) | `dashboard` |

`vuk it` makes a machine this way, and **`vuk it --organize`** moves a
machine's sections where they go: comments and all, checking that the
config comes out the same. An environment's folder can use the same file
names (`config/environments/production/switches.yaml` with just the FAST
numbers, say). Small machines can keep everything in `machine.yaml`, as the
smaller examples do.

## The machine (YAML)

**YAML is for what you configure:** the hardware, the displays, sounds that
need a setting, and what an operator can change. What the game does is
Python: its rules, and its shows, multiballs, ball saves, ball holds and
player variables, each on the mode it belongs to. (MPF's sections for those
devices work too, so a game can move over a piece at a time.)

Sections and settings are MPF's:

```yaml
switches:
  s_start:
    number: 0
    tags: start               # the start button
  s_trough1:
    number: 1
  s_trough2:
    number: 2
  s_target:
    number: 8

coils:
  c_trough_eject:
    number: 0
    default_pulse_ms: 20

ball_devices:
  bd_trough:
    ball_switches: s_trough1, s_trough2
    eject_coil: c_trough_eject
    tags: trough, home, drain

flippers:
  left_flipper:
    main_coil: c_left_flipper
    activation_switch: s_left_flipper

autofire_coils:
  left_sling:
    coil: c_left_sling
    switch: s_left_sling

game:
  balls_per_game: 3           # default 3
  max_players: 4              # default 4
```

Your own modes need no config entry: every folder in `modes/` is a mode.
`modes:` lists only vukery's optional built-in modes, such as
`high_score`.

**Write it as indented YAML,** one setting per line, as above. Hardware
numbers can be bare (`number: 1`) and are read as text; quote one that
starts with a zero (`number: "010"`), which YAML would otherwise read as an
octal number.

**Supported sections so far:** `switches`, `coils`, `lights`,
`light_groups`, `ball_devices` (troughs and plunger lanes, see below),
[`ball_saves`](../devices/ball-saves.md), `playfields` ([ball search](../devices/ball-search.md)),
[`ball_holds`](../devices/ball-holds.md), [`multiballs`](../devices/multiballs.md),
[`drop_targets` and `drop_target_banks`](../devices/drop-targets.md),
[`flippers`](../devices/flippers.md) (single- and dual-wound, with EOS),
`autofire_coils`, `game`, `modes` (the optional built-in modes that run),
[`machine`](../devices/ball-devices.md) (`balls_installed`, `min_balls`), `player_vars`,
[`machine_vars`, `settings` and `auditor`](../machine/settings-and-audits.md),
`displays`, `media`, `dashboard` ([the dashboard](../tools/dashboard.md)),
`sound_system`, `sounds`, `sound_pools` ([Sound](../media/sound.md)),
`keyboard` ([the dashboard](../tools/dashboard.md#keys)),
`hardware`, `fast`, `logging`.

**Ball devices:** a trough (`tags: trough`) and a mechanical plunger lane
(`mechanical_eject: true`), with MPF's settings `ball_switches`,
`eject_coil`, `eject_targets`, `tags` and `ball_search_order`. A device tagged `drain` reports
drains. On the simulated platforms, as on MPF's smart_virtual platform, balls
start in the trough, and an eject moves the ball into its eject target:

```yaml
ball_devices:
  bd_trough:
    ball_switches: s_trough1, s_trough2
    eject_coil: c_trough_eject
    eject_targets: bd_shooter_lane     # where an eject sends the ball (default: playfield)
    tags: trough, home, drain
  bd_shooter_lane:
    ball_switches: s_shooter_lane
    mechanical_eject: true             # the player plunges it: in vuk me, click the switch
```

**Game logic sections aren't allowed.** vukery stops with an error that
points you to modes if your config has `variable_player`, `event_player`,
`show_player`, `slide_player` or any other MPF config player.

## Modes (Python)

Game logic lives in modes: Python classes in `modes/<name>/mode.py`, with
their bigger parts (scenes, shows, helper code) in files next to it. See
[Modes: A mode's files](../modes/index.md#a-modes-files).

```python
from vukery import Mode


class Base(Mode):
    priority = 100               # higher runs first, and can block lower
    start_on = "ball_started"    # starts with every ball

    scoring = {                  # MPF: variable_player
        "s_target": 1000,
        "s_left_sling": 10,
    }
```

The [Modes](../modes/index.md) page covers everything about them:
- settings and priority;
- scoring tables;
- blocking;
- score adjusters (multipliers);
- handlers and player variables;
- the lifecycle;
- a "coming from MPF" table.

## Events

vukery's events follow MPF's rules, so code and timing carry over:

- posting never runs handlers immediately;
- higher priority first, and equal priorities in the order they were added;
- events posted by a handler run before the rest of the queue;
- boolean, relay and queue events work as in MPF.

### The events a game posts

```text
game_will_start → game_starting (queue) → game_started
  player_turn_will_start → player_turn_starting (queue) → player_turn_started
  ball_will_start → ball_starting (queue) → ball_started
    … the ball drains (ball_drain, a relay) …
  ball_will_end → ball_ending (queue) → ball_ended
  player_turn_will_end → player_turn_ending (queue) → player_turn_ended
game_will_end → game_ending (queue) → game_ended
```

After every ball's `ball_started` comes `single_player_ball_started` or
`multi_player_ball_started`.

A switch tagged `start` posts `sw_start`. In attract it asks to start a game
(`request_to_start_game`, which is refused unless every ball is home). During
the first ball it adds a player: `player_add_request` (a boolean event a
handler can refuse) → `player_will_add` → `player_adding` (queue) →
`player_added`.

As the machine starts: `init_done`, then `reset_complete` (start an
always-on mode on it). Every switch posts `<switch>_active` and
`<switch>_inactive`, and `sw_<tag>` for its tags ([Switches](../devices/switches.md)).
Modes post `mode_<name>_started` and `mode_<name>_stopped`.

## Code layout

vukery's own code, its examples and [COMBAT](https://github.com/deathsave/combat) follow one layout, and a machine
made by `vuk it` is set up for it:

- **Name the parts.** Build a scene, or anything nested, a step at a time
  in named variables, then put them together:

  ```python
  @scene
  def attenzione():
      warning = Scene(
          Text("Attenzione,", y=0.7, size=0.4, color=RED),
          Text("pericolo!", y=0.3, size=0.4, color=RED),
      ).placed(height=0.5)

      return Scene(warning.blinks(every=0.25, fade=True))
  ```

  rather than one nested expression with calls chained across lines.
- **One argument per line, with a trailing comma,** once a call doesn't fit
  on a line or holds another call.
- **A blank line between the steps** of a function.
- **Lines of 100 at most.** `uv run ruff check` checks it (and sorts the
  imports). A comment that would go past it goes on its own line above.
  Aligned comments at the end of lines are fine.

## Run it

```console
cd my_game
vuk me
```

In development the machine is simulated. The [dashboard](../tools/dashboard.md)
shows the whole machine: click `s_start` to start a game, then click
switches on the playfield. Esc stops it. Logs go to `log/development.log`.

On the machine itself, `vuk us` runs the game with its displays full screen
(see [The vuk command](../tools/cli.md)).

## Coming from MPF

The section names in config are MPF's. Game logic moves from YAML to modes:
see [Modes: Coming from MPF](../modes/index.md#coming-from-mpf).
