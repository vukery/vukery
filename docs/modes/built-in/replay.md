# Replay

!!! note "What works"
    Built: replay scores with levels, the award (an extra ball on free play),
    adjusting by the share of players who earn one or by the scores that
    earn one, a floor and rounding, the screen. In credit play a replay is
    a credit, with the [credits](credits.md) mode.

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
  [setting](../../running/settings-and-audits.md)), an extra ball. In credit
  play, a credit, which the [credits](credits.md) mode adds.
- **The screen** shows `REPLAY` and the player for `award_seconds`, over the
  game's scene.

## Adjusting

`adjust` says how the replay score moves. It's kept in the `replay_score`
machine variable, so it survives a restart, and starts at `starting_score`.

**`Replay.Percentage(every=50)`**, the default, is the operator's: the
`replay_auto` setting, which the mode adds, is the share of players who
should earn a replay (Off, 5, 10 (the default), 15, 20 or 25 percent).

- Every `every` player games (a 4 player game counts 4), the replay score
  goes up a tenth when more players than that earned one, and down a tenth
  when fewer did. Its counts are in `replay_games` and `replay_games_earned`.
- With `replay_auto` off, the replay score is always `starting_score`.

**`Replay.Growth(by=1.5, halved_after=50)`** follows the scores: a game with
a replay sets it to `by` times the best score that earned one, and
`halved_after` games in a row without one halve it (counted in
`replay_games_without`). It has no operator setting.

**`None`** keeps it at `starting_score`.

Either way the new score is rounded to `rounded_to` (to two figures when
it's `None`: 990,000 up a tenth is 1,100,000), and never goes below
`never_below`.

## Events

| Event | When | Arguments |
|---|---|---|
| `replay_awarded` | a player earns a replay | `player_num`, `level`, `score` (the score that earned it), `award` (`extra_ball` or `credit`) |
| `replay_score_adjusted` | adjusting changed the replay score | `score`, `prev_score` |

## Its settings

```python
# modes/replay/mode.py
from vukery.modes import Replay
from vukery.shows import sound


class CombatReplay(Replay):
    starting_score = 300_000
    levels = 2
    look = Replay.Look(show=sound("knocker"))
```

| Setting | Default |
|---|---|
| `starting_score` | `1_000_000` (where adjusting starts) |
| `levels` | `1` |
| `adjust` | `Replay.Percentage(every=50)`; `Replay.Growth(by=1.5, halved_after=50)`, or `None` |
| `never_below` | `0` |
| `rounded_to` | `None` (two figures) |
| `award_seconds` | `2` |
| `look` | `Replay.Look(scene=replay, show=None, extra_ball="EXTRA BALL", credit="CREDIT")`: `show` is played once as a replay is earned |
| `priority` | `900`: its scene goes over the game's |

Scenes read `{replay.score}` (the next replay score, any time, so attract can
show "REPLAY AT …"), and, while one is shown, `{replay.player}`,
`{replay.level}` and `{replay.award}` (the look's `extra_ball` or `credit`).

A replay that follows the scores, as
[Grand Prix](https://github.com/deathsave/grand-prix)'s does:

```python
class GrandPrixReplay(Replay):
    starting_score = 500_000
    adjust = Replay.Growth(by=1.5, halved_after=50)
    never_below = 150_000
    rounded_to = 10_000
    look = Replay.Look(
        scene=replay,
        show=replay_chimes,         # the chimes and the "replay" callout, in one show
        extra_ball="Extra ball",
        credit="Free game",
    )
```

## Its steps

Override any of these in the mode's subclass (see [changing a built-in mode](index.md#changing-one)). A step keeps the events it runs on; call `super()` to keep what it does.

| Step | When |
|---|---|
| `scored(value, player_num)` | a player's score changed: a level passed earns a replay |
| `award(player_num, level)` | a replay earned: an extra ball or a credit, and its look |
| `readjust()` | the game's over: its scene goes, and the replay score adjusts |

| Decision | Returns |
|---|---|
| `current_score` | level 1's replay score now |
| `rounded(score)` | a new replay score, rounded, and never below `never_below` |

It also tells `auto`: the share of players (percent) `Replay.Percentage`
aims for, the operator's setting (0 with any other `adjust`).

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../../getting-started/coming-from-mpf.md).

MPF games write replay as their own code, reacting to `player_score`. Such a
mode becomes a subclass of `Replay`, or replaces it: a mode named `replay`
that isn't a subclass runs instead.

vukery 0.0.x named `starting_score` `replay_score`, `current_score` `replay_at`,
and `readjust()` `adjust_replay()`.
