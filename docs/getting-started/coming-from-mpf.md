# Coming from MPF

vukery keeps most of MPF's names (events, sections, device settings, a mode's
start and stop), so a game moving over, by hand or with an LLM, finds what it
knows. A few names are different, for two reasons:

- **A name doesn't repeat its place:** `BallHold(balls=1)`, since a ball hold's
  balls are the ones it holds (MPF's `balls_to_hold`).
- **A yes or no reads like a question:** it starts with `is_`, `will_`, `can_`
  or `has_` (`is_game`, `will_block`, `can_enable`).

The tables below list every one: in game code, and in the config. [Every MPF section](#every-mpf-section)
says what each of MPF's config sections becomes. Each page's
**Coming from MPF** section maps the rest of what it covers. An old name is
refused, with its new one: a mode setting `game_mode = False`, or a config with
`auto_launch: false`, stops the machine and says what it's called now. An old
argument or method name fails as any unknown one does, and state read by its old name
(`mode.active`) is an error that says the new one.

## What's on the displays

A game's look comes over with it, never left behind: every slide, widget,
animation and effect has a place in a [scene](../media/scenes.md). Effects
drawn by the graphics card, MPF-MC's or a GMC (Godot) game's shaders, become
[shaders](../media/scenes.md#shader): GLSL in `assets/shaders/`, which a
Godot `canvas_item` shader is ported to line by line. What a GMC node draws in
`_draw()` becomes [shapes](../media/scenes.md#shapes-line-polygon-circle-arc),
named after the same calls.

### Account for every one

Before calling a migration done, list what the old media controller draws and
say where each went. In a GMC (Godot) project, open every `.tscn` in it and
note each:

- **screen** (a slide, or a `Control` menu or overlay): a [scene](../media/scenes.md),
  with the same layout and the same values;
- **picture or text**: an `Image` or `Text`;
- **video** (`VideoStreamPlayer`, a cutscene): a `Video`;
- **animation** (`AnimationPlayer`, a `Tween`, `AnimatedSprite2D` frames): a
  [move, blink or appearing](../media/scenes.md#animations-moves-blinks-and-appearing),
  or nested scenes shown in turn;
- **effect** (`ShaderMaterial`, `CPUParticles2D` / `GPUParticles2D`, an
  `_draw()`): a [shader](../media/scenes.md#shader) (particles too, as sparks
  in it) or [shapes](../media/scenes.md#shapes-line-polygon-circle-arc).

An MPF-MC game's slides and widgets go the same way. Nothing is left as "static"
or "simplified" without saying what it was and why.

## Moving the logic

Everything a game does is Python, as if it had been written for vukery: the MPF
version says how it should behave, never how the code is laid out.

- **Shows** become `@show` functions in `shows.py` (one
  [converted](../media/shows.md#mpfs-yaml-shows)); ball saves, multiballs, ball
  holds and player variables are declared on the mode they belong to. MPF's YAML
  for them still loads while a game moves, and
  [`vuk what smells`](../tools/smells.md) lists what's left.
- **MPF's logic blocks, timers, shot profiles and sequence shots** are a few
  lines of a mode, from vukery's parts: see [Rules from parts](../modes/rules.md).
  A copy of MPF's engine for one of them is a smell.
- **Light shows by the hundred** still load as MPF's YAML. Convert each as its mode is
  rewritten, to a `@show` or a [frames grid](../media/shows.md#frames-a-grid-over-lights), rather than generating one
  file of them all: a generated file is long lines nobody reads, and nothing in it is named.

### Order of work

1. **The config:** `vuk it .` in the game's folder (it keeps the game's files and its
   `config/`), then the hardware, switches, lights and coils, and `vuk me` with every switch
   and light placed in `config/dashboard.yaml`, so the machine can be played from the start.
2. **The built-in modes and attract early:** the subclasses of attract, the game, bonus, tilt
   and high scores, with attract's scenes and shows. A game you can start and finish, with
   its attract screen up, comes before any rule.
3. **One mode at a time,** with its scenes, sounds and shows and its specs, the way it plays
   on the machine: base first, then what base starts.
4. **Account for every screen** (above), and [`vuk what smells`](../tools/smells.md) for the
   MPF YAML that's left.

## Every MPF section

What each of MPF's config sections becomes. **Same** means the section keeps its name and
settings (a few settings are renamed: [In the config](#in-the-config)). A section that isn't a
vukery section stops the machine with a pointer here. **Not in vukery** means no vukery game has
needed it yet: write it in a mode from the parts below, and say so in the game's notes.

**The machine and its hardware**

| MPF section | vukery |
|---|---|
| `hardware:`, `fast:`, `system11:` | Same: [FAST](../hardware/fast.md), [System 11](../hardware/system11.md) |
| `opp:` | `cobrapin:`, with `is_opp: true` on a chain of legacy boards ([CobraPin](../hardware/cobrapin.md)) |
| `snux:` | `system11:` on a FAST Retro controller ([System 11](../hardware/system11.md)) |
| `smart_virtual:`, `virtual_platform_start_active_switches:` | The `development` and `test` environments; a switch that starts active is `is_inverted` in `keyboard:` ([the dashboard](../tools/dashboard.md)) |
| `p_roc:`, `p3_roc:`, `pkone:`, `lisy:`, `spike:`, `mypinballs:`, `pololu_maestro:`, `pololu_tic:`, `trinamics_steprocker:`, `spi_bit_bang:`, `raspberry_pi:`, `fadecandy:`, `open_pixel_control:`, `osc:`, `pin2dmd:`, `smartmatrix:`, `rpi_dmd:`, `zedmd:`, `vpe:` | Not in vukery: [FAST and CobraPin](../reference/status.md) only, until a vukery game runs on another board |
| `machine:`, `game:`, `settings:`, `machine_vars:`, `player_vars:`, `auditor:`, `logging:` | Same ([Settings and audits](../running/settings-and-audits.md), [Logging](../running/logging.md)); a mode's player variables are its `player_vars` |
| `mpf:`, `config:`, `plugins:`, `bcp:`, `data_manager:`, `hardware_benchmark:`, `text_ui:`, `window:`, `assets:`, `virtual_segment_display_connector:` | Not needed: vukery finds `config/*.yaml` and `assets/` itself, and its media controller speaks its own protocol. A display's window is in `displays:` |
| `psus:` | Not in vukery: coil limits are per coil ([Coils](../devices/coils.md)) |

**Switches, coils and lights**

| MPF section | vukery |
|---|---|
| `switches:`, `coils:`, `lights:` | Same ([Switches](../devices/switches.md), [Coils](../devices/coils.md), [Lights](../devices/lights.md)) |
| `timed_switches:` | `@on.switch("s_name", hold=seconds)` in a mode ([Modes](../modes/index.md#reacting-to-things)) |
| `flippers:`, `autofire_coils:` | Same ([Flippers and autofire coils](../devices/flippers.md)) |
| `kickbacks:` | An `autofire_coils:` entry, with `enable_events` and `disable_events` from the mode that lights it |
| `dual_wound_coils:` | A flipper's `main_coil` and `hold_coil`; anything else holds one coil with `can_enable` |
| `digital_outputs:`, `diverters:` | A small mode that enables and disables the coil ([Relays from events](../modes/rules.md#relays-from-events), [Gates and diverters](../modes/rules.md#gates-and-diverters)) |
| `magnets:`, `shakers:` | A coil: `self.pulse(...)`, or held with `enable()` and a delay, from a mode; a show's `coils=` for a pattern ([Shows](../media/shows.md)) |
| `servos:`, `servo_controllers:`, `steppers:`, `fast_stepper_settings:`, `motors:`, `dc_motors:`, `accelerometers:`, `speedometers:`, `score_reels:`, `score_reel_groups:`, `digital_score_reels:` | Not in vukery: a coil, a switch or a mode where one will do (a tilt bob is a switch) |
| `light_stripes:`, `light_rings:` | Each light in `lights:`, gathered in a `light_groups:` entry ([Lights](../devices/lights.md)) |
| `light_settings:` | A fade where it's lit: `self.light(..., fade_ms=)`, a show step's `fade`; no color correction |
| `named_colors:` | Colors by name work in code and YAML ([Lights](../devices/lights.md)); a game's own go in `modes/shared/theme.py` |
| `info_lights:` | Same |
| `segment_displays:` | Same ([Segment displays](../devices/segment-displays.md)) |
| `light_segment_displays:`, `neoseg_displays:` | Not in vukery |

**Balls**

| MPF section | vukery |
|---|---|
| `ball_devices:`, `playfields:`, `drop_targets:`, `drop_target_banks:` | Same ([Ball devices](../devices/ball-devices.md), [Drop targets](../devices/drop-targets.md)) |
| `ball_saves:`, `ball_holds:`, `multiballs:`, `multiball_locks:` | `BallSave(...)`, `BallHold(...)`, `Multiball(...)`, `MultiballLock(...)` on the mode they belong to ([Modes](../modes/index.md#multiballs-ball-saves-and-ball-holds)); MPF's YAML still loads |
| `ball_routings:` | A ball device's `eject_targets`, or a `BallHold` the mode releases where it should go |
| `playfield_transfers:` | Not in vukery: one playfield |

**Rules**

| MPF section | vukery |
|---|---|
| `mode:`, `mode_settings:`, `modes:` | A `Mode` class in `modes/<name>/mode.py`, found without a list ([Modes](../modes/index.md)); `modes:` names only the optional built-in modes a game uses; a built-in mode's settings are its subclass's ([Built-in modes](../modes/built-in/index.md)) |
| `event_player:` | `self.post(...)` in a handler ([Events](../modes/events.md)) |
| `queue_event_player:`, `queue_relay_player:` | A queue event, posted or held ([Events](../modes/events.md#queue-events)) |
| `random_event_player:` | `self.machine.random`, or a [`Mystery`](../modes/mystery.md) |
| `variable_player:` | The mode's [`scoring`](../modes/scoring.md), or `self.player.<name> += ...` |
| `shots:`, `shot_groups:`, `shot_profiles:` | [`Shot`](../modes/shots.md), [`Bank`](../modes/groups.md), a `Ladder` ([Rules from parts](../modes/rules.md#coming-from-mpf)) |
| `state_machines:`, `timers:`, `counters:`, `accruals:`, `sequences:`, `sequence_shots:`, `combo_switches:`, `spinners:`, `achievements:`, `achievement_groups:`, `score_queues:` | A few lines of a mode, from parts ([Rules from parts](../modes/rules.md#coming-from-mpf)) |
| `extra_balls:`, `extra_ball_groups:` | [`ExtraBall`](../modes/extra-balls.md) |
| `credits:`, `high_score:`, `tilt:` | The [built-in modes](../modes/built-in/index.md): `credits`, `high_score`, `tilt`, each changed by a subclass |
| `custom_code:` | A `Mode`, named for what it does (`is_game = False` if it runs outside games) |
| `blocking:` | A scoring entry's `will_block`, or a switch handler returning `BLOCK` ([Events](../modes/events.md#blocking)) |
| `switch_player:` | In specs, `game.switch(...)` ([Writing specs](../testing/writing-specs.md)); a whole game, [`vuk over`](../tools/over.md) |
| `text_strings:` | Constants in `modes/shared/`, or the words in the scene itself |

**Shows, displays and sound**

| MPF section | vukery |
|---|---|
| `shows:`, `file_shows:`, `show_player:`, `light_player:`, `coil_player:`, `flasher_player:`, `blinkenlight_player:`, `blinkenlights:` | A `@show` in the mode's `shows.py`, played with `self.play_show(...)`; a light lit with `self.light(...)`; a coil with `self.pulse(...)`. A blinkenlight's colors in turn are a show's steps ([Shows](../media/shows.md)) |
| `show_pools:`, `show_queues:` | `self.machine.random.choice(...)` of shows; one after another with `events_when_completed` ([Shows](../media/shows.md)) |
| `segment_display_player:` | `self.segment_display(...)` ([Segment displays](../devices/segment-displays.md)) |
| `displays:`, `dmds:`, `rgb_dmds:` | `displays:`, one window each ([Displays](../media/displays.md)) |
| `slide_player:`, `widget_player:` | `self.show_scene(...)`: a widget is an overlay scene ([Scenes](../media/scenes.md)) |
| `videos:`, `video_pools:` | A `Video` actor, files in `assets/videos/`; a pool is a random choice ([Scenes](../media/scenes.md#video)) |
| `display_light_player:` | Not in vukery |
| `sound_player:`, `track_player:`, `sound_pools:` | `self.play_sound(...)`, `sound_system:`, `sound_pools:` ([Sound](../media/sound.md)) |
| `hardware_sound_systems:`, `hardware_sound_player:` | Not in vukery: sound comes from the computer |
| `score_queue_player:`, `bus_player:` | Not needed: a `@show` with `coils=` for chimes; the sound track's own volume |

## In game code

| Where | MPF | vukery |
|---|---|---|
| a mode | `game_mode` | `is_game` |
| a mode | `stop_on_ball_end` | `will_stop_on_ball_end` |
| a mode | `use_wait_queue` | `will_use_wait_queue` |
| a built-in mode | (none) | `is_optional` |
| `Multiball(…)` | `ball_count` | `balls` |
| `Multiball(…)` | `ball_count_type: add` | `will_add=True` |
| `BallSave(…)` | `balls_to_save` | `balls` |
| `BallSave(…)` | `only_last_ball` | `is_last_ball_only` |
| `BallSave(…)` | `auto_launch` | `is_auto_launch` |
| `BallSave(…)` | `early_ball_save_events` | `early_save_events` |
| a mode | `self.machine.modes.<name>.active` on a mode the game lacks: `False` | `self.is_running(name)`: an error, naming it |
| `BallHold(…)` | `balls_to_hold` | `balls` |
| `Multiball(…)`, `BallSave(…)`, `BallHold(…)`, `MultiballLock(…)` | (none) | `will_start_with_mode` |
| `Multiball(…)` | the mode's `stop_events: multiball_<name>_ended` | (none: it stops its mode), `will_stop_mode=False` |
| `Multiball(…)` | `add_a_ball_events`, `add_a_ball_shoot_again`, `add_a_ball_hurry_up_time`, `add_a_ball_grace_period` | `add_a_ball=AddABall(on=…, shoot_again=…, hurry_up_time=…, grace_period=…)` |
| `Bank(…)` | `sequence_shots:` | `is_in_order` |
| `Bank(…)` | `reset_on_complete` | `will_reset_on_complete` |
| `Bank(…)`, `Ladder(…)`, `Counter(…)` | (none) | `is_persistent` |
| `Counter(…)`, `Ladder(…)` | `count_complete_value` | its `steps` |
| `Counter(…)`, `Ladder(…)` | `count_interval` | `advance(steps)` |
| `MultiballLock(…)` | `balls_to_lock` | `balls` |
| `MultiballLock(…)` | `reset_count_for_current_player_events` | `reset_on` |
| `multiball_lock_<name>_locked_ball` | `total_balls_locked` | `balls_locked` |
| `ExtraBall(…)` | `award_events`, `extra_ball_<name>_num_awarded` | `hit_by` (lit first), `award()`; `<name>_awarded` |
| `Carousel(…)` | the `carousel` mode's `_next_item`, `_previous_item`, `_select` | `next_on`, `back_on`, `select_on`; `seconds=None` waits for a choice |
| `Shot(…)` | a shot with a lit and an unlit state | `lit_on`, `hit_by`, `unlit_on`, `lasts`, `show` |
| `Shot(…)` | `persist_enable` | `is_persistent` |
| `SkillShot(…)` | (none: a timer and a state machine) | `lasts`, `hit_by`, `lit_on`, `hits_before` |
| `Score(…)`, `Award(…)` | `\|block` | `will_block` |
| `self.light(…)` | (none) | `is_exact` |
| `self.show_scene(…)` | a widget | `is_overlay` |
| `self.show_scene(…)`, `self.play_show(…)` | (none) | `will_outlast_mode` |
| `self.play_show(…)` | `show_tokens` | `tokens` |
| `self.segment_display(…)`, `add_text(…)` | `flashing` | `is_flashing` |
| a segment display | `remove_text_by_key(key)` | `remove_text(key)` |
| `.moves(…)` | `repeat` | `will_repeat`, `will_return`, `will_turn` |
| `.blinks(…)` | pulsate | `will_fade` |
| `machine.variables.set(…)` | `persist` | `is_persistent` |
| the game | `end_game()` | `end()` |
| [bonus](../modes/built-in/bonus.md) | `end_bonus_event` | `end_event` |
| [bonus](../modes/built-in/bonus.md) | `keep_multiplier` | `will_keep_multiplier` |
| [bonus](../modes/built-in/bonus.md) | `skip_if_zero`, `skip_if_negative` | `is_skipped_if_zero`, `is_skipped_if_negative` |
| [bonus](../modes/built-in/bonus.md) `Entry(…)` | `reset_player_score_entry` | `will_reset` |
| [credits](../modes/built-in/credits.md) | `max_credits` | `maximum` |
| [match](../modes/built-in/match.md) | `non_match_number_step` | `non_match_step` |
| [match](../modes/built-in/match.md) | (slides) | `seconds` |
| [tilt](../modes/built-in/tilt.md) | `tilt_warning_switch_tag`, `tilt_switch_tag`, `slam_tilt_switch_tag` | `warning_switch_tag`, `switch_tag`, `slam_switch_tag` |
| [tilt](../modes/built-in/tilt.md) | `tilt_warnings_player_var` | `warnings_player_var` |
| [replay](../modes/built-in/replay.md) | (its own code) | `starting_score`, `current_score`, `readjust()` |
| specs: `GameRig(…)` | (none) | `will_simulate_balls`, `will_fill_troughs`, `has_dashboard` |
| specs: `game.drain(…)` | (none) | `is_saved=False` |
| specs: `expect(…).to_show(…)` | (none) | `is_flashing` |

MPF's logic blocks (`state_machines:`, `timers:`, `sequence_shots:`, `combo_switches:`,
`spinners:`, `achievements:`…) are a few lines of a mode, from parts: see
[Rules from parts](../modes/rules.md).

## In the config

| Section | MPF | vukery |
|---|---|---|
| `switches:`, `coils:`, `lights:` | (none) | `is_wired` |
| `coils:` | `default_recycle` | `will_recycle` |
| `coils:` | `allow_enable` | `can_enable` |
| `coils:` | `pulse_with_timed_enable` | `will_pulse_with_timed_enable` |
| `ball_devices:` | `mechanical_eject` | `is_mechanical_eject` |
| `ball_devices:` | `auto_fire_on_unexpected_ball` | `will_auto_fire_on_unexpected_ball` |
| `playfields:` | `enable_ball_search` | `is_ball_search_enabled` |
| `ball_saves:` | `balls_to_save` | `balls` |
| `ball_saves:` | `auto_launch` | `is_auto_launch` |
| `ball_saves:` | `only_last_ball` | `is_last_ball_only` |
| `ball_saves:` | `early_ball_save_events` | `early_save_events` |
| `ball_holds:` | `balls_to_hold` | `balls` |
| `multiballs:` | `ball_count` | `balls` |
| `multiballs:` | `ball_count_type: add` | `will_add: true` |
| `autofire_coils:` | `reverse_switch` | `is_switch_reversed` |
| `flippers:` | `use_eos` | `will_use_eos` |
| `flippers:` | `repulse_on_eos_open` | `will_repulse_on_eos_open` |
| `fast:`, `cobrapin:`, `system11:`, `ball_devices:`, `ball_saves:`, `ball_holds:`, `multiballs:`, `drop_targets:`, `drop_target_banks:`, `keyboard:` | `debug` | `is_debugging` |
| `fast: net:` | `mute_unconfigured_switches` | `will_mute_unconfigured_switches` |
| `fast: rgb:` | `ignore_reboot` | `will_ignore_reboot` |
| `system11:` | `queue_c_side_while_preferred` | `will_queue_c_side_while_preferred` |
| `cobrapin: chains:` | (MPF's `opp:` platform) | `is_opp` |
| `keyboard:` | `toggle` | `is_toggle` |
| `keyboard:` | `invert` | `is_inverted` |
| sound tracks | `preload` | `is_preloaded` |
| `machine_vars:` | `persist` | `is_persistent` |
| `auditor:` | `enabled` | `is_enabled` |
| `auditor:` | `autosave` | `will_autosave` |
| `maintenance:` | (none) | `is_enabled` |
| `dashboard:` | (none) | `is_arrangement_locked` |

## Kept as MPF has them

## State, as a question

What a mode, the game or a device is doing right now (vukery 0.2):

| What | MPF | vukery |
|---|---|---|
| a mode | `active`, `starting`, `stopping` | `is_active`, `is_starting`, `is_stopping`; in a mode, `self.is_running("name")` |
| the game | `tilted`, `slam_tilted`, `ending` | `is_tilted`, `is_slam_tilted`, `is_ending` |
| a coil, flipper, autofire coil, ball save, ball hold, multiball, ball search | `enabled` | `is_enabled` |
| a ball save | `timer_started` | `has_timer_started` |
| a multiball | `shoot_again` | `is_shooting_again` (its `shoot_again` setting keeps its name) |
| ball search | `started`, `blocked` | `is_searching`, `is_blocked` |
| a drop target or bank | `complete` | `is_complete` |
| a running show | `stopped`, `paused` | `is_stopped`, `is_paused` |
| a queue event's `queue` | `waiting` | `is_waiting` |

Though they repeat a word or aren't questions, these keep MPF's names: events
(`ball_hold_<name>_held_ball`, `max_credits_reached`), saved machine variables
(`replay_score`, `free_play`), the tilt's `warnings_to_tilt` (the operator
setting's name too), and `mode_will_start`, `mode_start` and `mode_stop`.

## From vukery 0.0.x

0.1.0 made these names shorter, and every yes or no a question (the tables'
vukery column). Before it, vukery used MPF's. 0.2.0 made state a question too (the last table).
