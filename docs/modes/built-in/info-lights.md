# Info lights

The lights behind the backglass that tell the players the state of the game: the ball in play,
the players in it, whose turn it is, shoot again, tilt, game over and the match. MPF's
`info_lights:`, with two more.

An optional built-in mode: list `info_lights` in `modes:`, and name its lights:

```yaml
# config/machine.yaml
modes:
  - info_lights

# config/lights.yaml
info_lights:
  ball_1: l_backbox_ball1         # the ball in play: ball_1, ball_2…
  ball_2: l_backbox_ball2
  ball_3: l_backbox_ball3
  player_1: l_backbox_players_in1 # each player in the game
  player_2: l_backbox_players_in2
  up_1: l_backbox_player_up1      # whose turn it is
  up_2: l_backbox_player_up2
  shoot_again: l_backbox_shoot_again
  tilt: l_backbox_tilt
  game_over: l_backbox_game_over
  match_00: l_match00             # the match number drawn: match_00, match_10…
```

A light is its name, or MPF's `{light: name}`. Leave out any the machine doesn't have.

## What lights when

| Key | Lit |
|---|---|
| `ball_<n>` | while ball `n` is the one in play |
| `player_<n>` | from the moment player `n` is added, for the whole game |
| `up_<n>` | while it's player `n`'s turn |
| `shoot_again` | while the player up has an extra ball |
| `tilt` | from a tilt until the next ball |
| `game_over` | between games, flashing |
| `match_<nn>` | the number the [match](match.md) drew, until the next game starts |

## Changing it

A subclass in `modes/info_lights/mode.py` changes how they look:

| | |
|---|---|
| `flash_every` | game over's flash, in seconds (0.5) |
| `show_game_over(light)` | step: between games. Flashes `light` |
| `show_tilt(light)` | step: a tilt. Lights `light` until the next ball |
| `show_tilt_warning(light, warnings)` | step: a tilt warning (`warnings` so far). Nothing, as MPF's |

```python
# modes/info_lights/mode.py
from vukery.modes import InfoLights
from vukery.shows import flash


class GrandPrixInfoLights(InfoLights):
    def show_game_over(self, light):
        self.light(light)                           # steady

    def show_tilt_warning(self, light, warnings):   # a blink for each warning
        self.play_show(flash(light, every=0.06), loops=3 * warnings, key="tilt")
```

A tilt's show, given `key="tilt"`, ends as the next ball starts.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../../getting-started/coming-from-mpf.md).

| MPF | vukery | Why |
|---|---|---|
| `info_lights:` lights them on its own | listed in `modes:` too, as every optional built-in | one way to turn a built-in on |
| `player_<n>` only | `up_<n>` too, and `shoot_again` | most backglasses light whose turn it is, and shoot again |
| its look is fixed | `show_game_over`, `show_tilt` and `show_tilt_warning` steps | a game blinks its tilt, or keeps game over steady |
