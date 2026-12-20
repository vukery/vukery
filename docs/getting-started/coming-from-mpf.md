# Coming from MPF

vukery keeps MPF's names wherever it can: events, the hardware's YAML, device
settings and most of a mode's. A game moving over (by hand, or with an LLM)
finds what it knows under the same name. Each page's **Coming from MPF** section
maps the rest of what it covers.

## Names vukery shortens

A name that repeats what its place already says is shorter in vukery's Python:
`BallHold(balls=1)`, since a ball hold's balls are the ones it holds. A yes or no
reads like a question (`is_game`). YAML keeps MPF's names, so MPF's config still
loads as it is.

| Where | MPF | vukery |
|---|---|---|
| a mode | `game_mode: false` | `is_game = False` |
| `Multiball(…)` on a mode | `ball_count` | `balls` |
| `BallSave(…)` on a mode | `balls_to_save` | `balls` |
| `BallHold(…)` on a mode | `balls_to_hold` | `balls` |
| `self.play_show(…)` | `show_tokens` | `tokens` |
| a segment display | `remove_text_by_key(key)` | `remove_text(key)` |
| the game | `end_game()` | `end()` |
| [bonus](../modes/built-in/bonus.md) | `end_bonus_event` | `end_event` |
| [credits](../modes/built-in/credits.md) | `max_credits` | `maximum` |
| [match](../modes/built-in/match.md) | `non_match_number_step` | `non_match_step` |
| [match](../modes/built-in/match.md) | (slides) | `seconds` |
| [tilt](../modes/built-in/tilt.md) | `tilt_warning_switch_tag`, `tilt_switch_tag`, `slam_tilt_switch_tag` | `warning_switch_tag`, `switch_tag`, `slam_switch_tag` |
| [tilt](../modes/built-in/tilt.md) | `tilt_warnings_player_var` | `warnings_player_var` |
| [replay](../modes/built-in/replay.md) | (its own code) | `starting_score`, `current_score`, `readjust()` |

## Yes or no reads like a question

A setting or an option that's yes or no starts with `is_`, `does_` or `has_`.
YAML keeps MPF's (`auto_launch: false`).

| Where | MPF | vukery |
|---|---|---|
| a mode | `stop_on_ball_end` | `does_stop_on_ball_end` |
| a mode | `use_wait_queue` | `does_use_wait_queue` |
| a built-in mode | (none) | `is_optional` |
| `Multiball(…)` | `ball_count_type: add` | `does_add=True` |
| `Multiball(…)`, `BallSave(…)`, `BallHold(…)` | (none) | `does_start_with_mode` |
| `BallSave(…)` | `only_last_ball` | `is_last_ball_only` |
| `BallSave(…)` | `auto_launch` | `does_auto_launch` |
| `Bank(…)` | `sequence_shots:` | `is_in_order` |
| `Bank(…)` | `reset_on_complete` | `does_reset_on_complete` |
| `Bank(…)`, `Ladder(…)` | (none) | `is_persistent` |
| `Score(…)`, `Award(…)` | `\|block` | `does_block` |
| `self.light(…)` | (none) | `is_exact` |
| `self.show_scene(…)` | a widget | `is_overlay` |
| `self.show_scene(…)`, `self.play_show(…)` | (none) | `does_outlast_mode` |
| `self.segment_display(…)`, `add_text(…)` | `flashing` | `is_flashing` |
| `.moves(…)` | `repeat` | `does_repeat`, `does_return`, `does_turn` |
| `.blinks(…)` | pulsate | `does_fade` |
| `machine.variables.set(…)` | `persist` | `is_persistent` |
| [bonus](../modes/built-in/bonus.md) | `keep_multiplier` | `does_keep_multiplier` |
| [bonus](../modes/built-in/bonus.md) `Entry(…)` | `reset_player_score_entry` | `does_reset` |
| [bonus](../modes/built-in/bonus.md) | `skip_if_zero`, `skip_if_negative` | `is_skipped_if_zero`, `is_skipped_if_negative` |
| specs: `GameRig(…)` | (none) | `does_simulate_balls`, `does_fill_troughs`, `has_dashboard` |
| specs: `game.drain(…)` | (none) | `is_saved=False` |
| specs: `expect(…).to_show(…)` | (none) | `is_flashing` |



**Kept as MPF has them,** though they repeat a word: the tilt's
`warnings_to_tilt` (the operator setting's name too), events like
`ball_hold_<name>_held_ball`, and `mode_start` and `mode_stop`.

A mode still setting one of the old class settings (`game_mode = False`,
`stop_on_ball_end = False`) is refused, with the new name: left alone, it would
do nothing. An old argument or method name fails as any unknown one does.

## From vukery 0.0.x

0.1.0 made these names shorter, and every yes or no a question (the tables'
vukery column). Before it, vukery used MPF's.
