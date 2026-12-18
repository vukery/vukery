# What smells

```console
vuk what smells
```

Games grow a rule at a time, and what's left over is hard to see: a light
nobody lights anymore, a name with two letters swapped, the same eight lines in
two modes. `vuk what smells` reads the machine folder and lists what's worth a
look, with where it is. It runs nothing, and changes nothing.

```text
Nothing uses:

  modes/hunt/mode.py:12
      player variable hunted: nothing reads it
  config/lights.yaml:88
      l_old_ramp: no mode, device or group uses this light

Colors without a name:

  modes/hunt/shows.py:9
      ff8000 is typed 9 times in 5 files: name it in modes/shared/theme.py

3 things to look at. On purpose? Say so on its line: # smells fine
```

Run it before you commit. An LLM working on your machine should too: the
`CLAUDE.md` that `vuk it` writes says so.

## What it finds

| | |
|---|---|
| **Names that look misspelled** | a word in a switch, light, coil or tag that's a letter off one used more (`l_vdea_3` among the `l_veda` lights) |
| **Events nobody posts** | a `start_on`, `stop_on` or `@on.event` waiting for an event that nothing in the game or in vukery posts |
| **Nothing uses** | switches, coils, lights, player variables, scenes, shows, sounds, pictures and videos that nothing names |
| **Display text in player variables** | text a scene could get from [`self.publish`](../media/scenes.md#values-from-modes) |
| **Colors without a name** | the same color typed in three files or more |
| **Written twice** | two functions with the same steps, whatever names and numbers are in them |
| **Modes doing too much** | a `mode.py` over 300 lines, one that names five other modes or more, and one that imports from another mode |
| **Modes vuk me can't cue** | an [elevated](../modes/index.md#elevated-modes) mode with no `cue`, so `vuk me` and `game.cue` can't get to it |
| **Chance specs can't fix** | `import random`, where `self.machine.random` can be [fixed in a spec](../getting-started/testing.md#fixing-what-chance-picks) |

A name the code builds counts as used: `f"l_lane_{n}"` is every `l_lane_`
light.

## On purpose

These are things to look at, not errors, so the command never fails because of
them. When one is right as it is, say so on the line it points to, and why; it's
left out from then on:

```python
player_vars = {
    "hunts": 0,
    "best_hunt": 0,     # smells fine: the apron display will show it
}
```

```yaml
s_coin_door:            # smells fine: wired, for later
  number: 3208-12
```
