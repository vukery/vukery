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

A mode still setting one of the old class settings (`game_mode = False`) is
refused, with the new name: left alone, it would do nothing.

**Kept as MPF has them,** though they repeat a word: the tilt's
`warnings_to_tilt` (the operator setting's name too), events like
`ball_hold_<name>_held_ball`, and `mode_start` and `mode_stop`.

## From vukery 0.0.x

0.1.0 made these names shorter (the table's vukery column). Before it, vukery
used MPF's.
