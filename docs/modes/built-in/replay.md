# Replay

!!! note "0.0.x"
    Built: replay scores with levels, the award (an extra ball on free play),
    auto-adjusting, the screen. A credit in credit play comes with the credits
    mode (planned): the event is posted now.

An optional [built-in mode](index.md). MPF has no replay mode, so games
write their own. List it in `modes:` to use it:

```yaml
modes:
  - replay
```

It runs during games:

- **A replay** is earned when a player's score passes the replay score.
- **Levels:** with `levels` above 1, level 2 is at twice the replay score,
  level 3 at three times, and so on. Each level is earned once per player
  per game, and passing two at once earns both.
- **What it awards:** on free play (the `free_play`
  [setting](../../machine/settings-and-audits.md)), an extra ball. In credit
  play, a credit, which the credits mode will add (planned).
- **The screen** shows `REPLAY` and the player for `award_seconds`, over the
  game's scene.

## Auto-adjusting

The `replay_auto` operator setting, which the mode adds, is the share of
players who should earn a replay: Off, 5, 10 (the default), 15, 20 or 25
percent.

- Every `adjust_games` player games (50; a 4 player game counts 4), the
  replay score goes up a tenth when more players than that earned one, and
  down a tenth when fewer did. It's rounded to two figures (990,000 up a
  tenth is 1,100,000).
- It's kept in the `replay_score` machine variable, so it survives a
  restart, with its counts in `replay_games` and `replay_games_earned`.
- With `replay_auto` off, the replay score is always `replay_score`.

## Events

| Event | When | Arguments |
|---|---|---|
| `replay_awarded` | a player earns a replay | `player_num`, `level`, `score` (the score that earned it), `award` (`extra_ball` or `credit`) |
| `replay_score_adjusted` | auto-adjusting changed the replay score | `score`, `prev_score` |

## Customizing it

```python
# modes/replay/mode.py
from vukery.modes import Replay


class CombatReplay(Replay):
    replay_score = 300_000
    levels = 2
    look = Replay.Look(sound="knocker")
```

| Setting | Default |
|---|---|
| `replay_score` | `1_000_000` (where auto-adjusting starts) |
| `levels` | `1` |
| `adjust_games` | `50` |
| `award_seconds` | `2` |
| `look` | `Replay.Look(scene=replay, sound=None)` |

Scenes read `{replay.score}` (the next replay score, any time, so attract can
show "REPLAY AT …"), and, while one is shown, `{replay.player}` and
`{replay.level}`.

## Coming from MPF

MPF games write replay as their own code, reacting to `player_score`. Such a
mode becomes a subclass of `Replay`, or replaces it: a mode named `replay`
that isn't a subclass runs instead.
