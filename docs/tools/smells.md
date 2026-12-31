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
`AGENTS.md` that `vuk it` writes says so.

## What it finds

| | |
|---|---|
| **Names that look misspelled** | a word in a switch, light, coil or tag that's a letter off one used more (`l_vdea_3` among the `l_veda` lights) |
| **Events nobody posts** | a `start_on`, `stop_on` or `@on.event` waiting for an event that nothing in the game or in vukery posts |
| **Events two things post** | two things whose names make the same event (a bank and a counter both named `lanes` post `lanes_complete`), or a name that makes one of vukery's own (a mystery named `extra_ball` posts `extra_ball_awarded`): what waits for it can't tell which happened. Switches and their tags, ball devices, drop targets, modes and the parts modes declare, each by the name it posts as |
| **Nothing uses** | switches, coils, lights, player variables, scenes, shows, sounds, pictures and videos that nothing names |
| **Display text in player variables** | text a scene could get from [`self.publish`](../media/scenes.md#values-from-modes) |
| **Colors without a name** | the same color typed in three files or more |
| **Written twice** | two functions with the same steps, whatever names and numbers are in them |
| **Classes doing too much**, **Functions doing too much**, **Too many parameters** | [Sandi Metz's rules](https://thoughtbot.com/blog/sandi-metz-rules-for-developers), for Python: a class over 100 lines of code, a function over 10 steps, and more than 4 parameters. See below |
| **Modes doing too much** | a mode that names five other modes or more, and one that imports from another mode |
| **Modes vuk me can't cue** | an [elevated](../modes/index.md#elevated-modes) mode with no `cue`, so `vuk me` and `game.cue` can't get to it (one built on a class with a `cue`, however far down, has one) |
| **Names that say Mode** | a class called something-`Mode` (`MultiballMode`): every mode is one. Name it for what it is; an overridden built-in, for the game (`CombatTilt`) |
| **Still MPF's YAML** | a YAML show in a mode's folder, or `ball_saves:`, `ball_holds:`, `multiballs:` or `player_vars:` in the config. They load, so an MPF game runs while it moves, but a vukery game writes them in Python: [`@show`s](../media/shows.md), and each declared on the mode it belongs to |
| **vukery has one** | a class named for one of vukery's parts (`Shot`, `Counter`, `Multiball`…), or for an MPF engine its parts replace (`Timer`, `ShotGroup`, `Accrual`…): use the part, or build it from parts as [Rules from parts](../modes/rules.md) shows |
| **Chance specs can't fix** | `import random`, where `self.machine.random` can be [fixed in a spec](../testing/writing-specs.md#fixing-what-chance-picks) |

A name the code builds counts as used: `f"l_lane_{n}"` is every `l_lane_`
light.

## Sandi Metz's rules

Small classes and functions are easier to read, to test and to change, so the
smells hold a game to [Sandi Metz's rules](https://thoughtbot.com/blog/sandi-metz-rules-for-developers),
as vukery holds itself:

- **A class: 100 lines of code at most.** Blank lines, comments and docstrings
  don't count. A mode past it is often two: a part of it can be a mode of its
  own, or a class in `modes/shared/`.
- **A function: 10 steps at most.** Her rule is five lines of Ruby. Here a step
  is a statement, so a call laid out one argument a line is one step; what's
  inside an `if`, a `for` or a `case` counts too. A function past it reads better
  as a few with names that say what they do.
- **4 parameters at most.** `self`, `cls`, `*args` and `**kwargs` aren't counted.
  More often means some of them belong together, as an object.

Her rule for breaking them: you may, if you can talk your pair into it. Here,
that's `# smells fine` on the class or `def` line, and why. A header over several lines can
have it on any of them, down to the `):` line, where `ruff format` moves it.

### In CI

```console
vuk what smells --strict
```

The same list, but it fails (exit 1) when something is past these three rules
and doesn't say why on its line. The other smells stay advice. In a GitHub
workflow, after the specs:

```yaml
      - run: uv run vuk you
      - run: uv run vuk what smells --strict
```

vukery holds its own code to them the same way, with a spec.

## On purpose

These are things to look at, not errors, so the command doesn't fail because of
them (but for [`--strict`](#in-ci) on Sandi Metz's rules). When one is right as it is, say so on the line it points to, and why; it's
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
