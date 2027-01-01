# Attract and game

The core modes: every machine runs them, and a game can't replace them,
only [change them with a subclass](index.md#changing-one), in
`modes/attract/mode.py`, `modes/game/mode.py` or `modes/final_scores/mode.py`. None has to be
listed in `modes:`, and a folder for one is picked up on its own.

## Attract

Attract runs between games (priority 10), from `reset_complete`, and after each game
once its [final scores](#final-scores) have been up, until `game_start`. While [maintenance](maintenance.md) is open
it waits: it stops as maintenance opens and starts again as it closes, so
nothing plays under the menu. A switch tagged `start` asks to start a
game as it's let go, not as it goes down, so start held with both flippers
opens maintenance whatever order the three went down in:
`request_to_start_game` is a boolean event, so any mode can refuse
(credits does with none, and a game can when not every ball is home). If
nothing refuses, attract posts `game_start`. What attract shows is the
game's: a mode of its own started on `mode_attract_started`, or attract's
subclass.

### Its steps

| Step | When |
|---|---|
| `start_pressed()` | the start button goes down: nothing starts yet |
| `start_released()` | the start button, let go after going down in attract: asks `request_to_start_game`, then posts `game_start` |

```python
# modes/attract/mode.py
from vukery.modes import Attract


class ClickyAttract(Attract):
    def start_pressed(self):
        self.play_sound("start_click")    # every press, even one a mode refuses
        super().start_pressed()
```

## Final scores

As a game ends (`game_ended`), its scores stay on the displays for `scores_for` seconds (10)
before attract starts: nothing started on `mode_attract_started` goes over them. What shows the
scores is the game's (its score displays, say), and keeps them up until `final_scores_ended`.
Start still starts a game meanwhile, as in attract, and the maintenance combo still opens
maintenance. Then it posts `final_scores_ended`, and attract starts. Something between games
that isn't over the scores (a screen's animation, on a machine whose scores are in the
backbox) can start on `mode_final_scores_started` as well as `mode_attract_started`.

| Step | When |
|---|---|
| `shown()` | the scores have been up for `scores_for` seconds: it stops, and posts `final_scores_ended` |

**The last game's scores stay for attract** as machine variables, MPF's `player1_score`,
`player2_score`…, set as the game ends (after `game_ending`) and kept across restarts. A number
with no player in that game has none, so attract can ask how many played:

```python
variables = self.machine.variables
played = sum(f"player{number}_score" in variables for number in range(1, 5))
```

A scene shows them with `{players[1].score}`… until the next game starts (or a mode publishes
them, after a restart).

```python
# modes/final_scores/mode.py
from vukery.modes import FinalScores


class LongerScores(FinalScores):
    scores_for = 20.0
```

## Game

Game runs a game (priority 20), from `game_start` to `game_ended`: the
players, each one's turns and balls, and the events MPF posts for each, in
[the same order](../../getting-started/writing-a-game.md#the-events-a-game-posts).
How many balls and players are the `game:` section's `balls_per_game` and
`max_players`, and the operator's `balls_per_game` setting.

`self.machine.game` is the game while one is on. It tells `players` (each a
`Player`), `player` (whose turn it is), `balls_in_play` (the ball being served
counts from `ball_starting` on), `is_tilted` and
`is_slam_tilted` (set by [tilt](tilt.md)) and `id` (when it started, as the log
names it).

**`mode_game_started` comes before there's a player:** the game mode has started, but the
first player joins at `game_starting`. Code that needs `self.player` (a game's own setup) runs
on `game_started`, or on `ball_started`.

Two questions say where the ball is, so a mode doesn't keep flags of its own:

- `is_ball_ending`: from `ball_will_end` until the next ball starts (its
  handlers already see it true);
- `is_ball_in_play`: a ball is out and still counts: it isn't ending, and it
  isn't tilted.

```python
@on.event("mode_luxury_stopped")
def luxury_over(self):
    if self.machine.game.is_ball_in_play:     # not as the ball ends, or tilted
        self.post("grooveline_qualifier_hit")    # the next multiball, at once
```

### Its steps

| Step | When |
|---|---|
| `start_pressed()` | the start button goes down: nothing happens yet |
| `start_released()` | the start button, let go during the first ball: a player joins (`player_add_request`, which any mode can refuse), up to `max_players` |
| `flipper_pressed(side)` | a flipper button (`left_flipper_pressed`, `right_flipper_pressed`): with both down, posts `flipper_cancel` with the `side` pressed second (what hurries the bonus) |
| `ball_drained(balls)` | `ball_drain`, after anything (a ball save) that keeps balls: the last one in play ends the ball |
| `end_ball()` | the ball ends now (a tilt does this) |
| `end()` | the game ends after this ball, which ends now (ball search giving up does this; MPF's `end_game()`) |
| `abandon()` | the game stops where it is: `ball_will_end`, its modes stop, `game_ended`; no bonus, high scores or match (maintenance does this, entered mid-game) |

| Decision | Returns |
|---|---|
| `balls_per_game` | balls each player gets: the operator's setting |
| `max_players` | the most players a game takes |

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../../getting-started/coming-from-mpf.md).

MPF's `attract` and `game` modes, with the same events. MPF's
`add_player_switch_tag` and `start_game_switch_tag` are the `start` tag here.
