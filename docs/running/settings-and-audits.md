# Settings, machine variables and audits

!!! note "What works"
    vukery keeps machine variables, operator settings and audits, and saves
    them in `data/`. The [maintenance mode](../modes/built-in/maintenance.md)
    changes settings and shows the audits on the machine, and `vuk what
    audits` prints them.

What a machine remembers between games and restarts lives in the game
folder's `data/`, beside the high scores:

| File | What's in it |
|---|---|
| `data/machine_vars.yaml` | machine variables that persist, settings and [coil strengths](../modes/built-in/maintenance.md#coil-strength) included |
| `data/audits.yaml` | the auditor's counts |
| `data/high_scores.yaml` | the [high score](../modes/built-in/high-score.md) tables |

A change is written within a second, and anything left is written when the
machine stops. **Switching the machine off at the wall is fine:**

- each file is written whole beside the old one and put on the disk (fsync)
  before it replaces it, so a power cut leaves the old file or the new one,
  never half of one;
- at worst, the change from the last second is lost;
- a file that can't be read (cut off by an older version) counts as missing:
  the machine starts it over from its defaults, and logs it.

Specs use a temporary `data/` folder.

## Machine variables

A machine variable belongs to the machine, not a player: the games played
since a service visit, the last winner's initials, a setting's value.

```yaml
machine_vars:
  games_since_service:
    initial_value: 0              # before it's ever set (default: 0, or "" for a str)
    value_type: int               # int (the default), float or str
    is_persistent: true                 # kept across restarts (default: true)
```

```python
class Service(Mode):
    is_game = False

    @on.event("game_ended")
    def count(self):
        games = self.machine.variables.get("games_since_service")
        self.machine.variables.set("games_since_service", games + 1)
```

- `variables.get(name, default=None)` and `variables.set(name, value)`.
  `set` posts MPF's `machine_var_<name>` with `value`, `prev_value` and
  `change`, if the value changed.
- A variable that isn't in `machine_vars:` is set the same way, and doesn't
  persist unless it's set with `is_persistent=True`.
- A file MPF saved (`master_volume: {value: 0.9, expire: null, ...}`) is
  read as is: each variable gets its `value`.

## Settings

Settings are what an operator changes: free play, balls per game, how hard
the tilt is. Each has a label, its choices, a default and an order, as in
MPF. Its value lives in a machine variable, so it survives a restart.

```yaml
settings:
  free_play:
    label: Free play              # required: what a menu shows
    sort: 100                     # required: a menu's order
    values:                       # required: each value and what it's called
      0: "No"
      1: "Yes"
    key_type: int                 # the values' type: str (the default), int or float
    default: 1                    # required: one of the values
    machine_var: free_play        # the variable it's kept in (default: the setting's name)
    settingType: standard         # MPF's grouping of settings (default: standard)
```

```python
if self.machine.settings.get("free_play"):
    ...
self.machine.settings.set("free_play", 0)          # must be one of its values
self.machine.settings.label("free_play")           # "No"
self.machine.settings.entries()                    # the standard settings, in sort order
```

**Built in:** every machine has these, unless `settings:` defines its own
of the same name:

- `volume`: how loud everything plays, `0` to `20` (full, the default),
  kept in MPF's `master_volume` machine variable from `0.0` to `1.0`
  (`settings.get("volume")` is `0.75` at 15). [Sound](../media/sound.md#how-sounds-are-mixed)
  multiplies every sound by it.
- `balls_per_game`: `1` to `5`, the game's
  [`game: balls_per_game`](../getting-started/writing-a-game.md) by
  default. The game plays the setting's.
- `free_play`: `0` Off, `1` On (on by default).

`settings.reset()` puts every setting back to its default (the maintenance
mode's RESET SETTINGS).

**Settings the built-in modes add:** [tilt](../modes/built-in/tilt.md)
adds `warnings_to_tilt`, [match](../modes/built-in/match.md) adds
`match_percentage`, [credits](../modes/built-in/credits.md) adds
`credits_pricing` (with several pricings), and [replay](../modes/built-in/replay.md) adds
`replay_auto`, when they're listed in `modes:`. A game's own `settings:`
entry of the same name takes the place of any. A mode of the game's own
adds one with `self.machine.settings.add(Setting(...))` (from
`vukery.core.variables`), as MPF's `add_setting`.

A saved value that isn't one of the setting's values (a choice that was
removed, say) reads as the default, with a warning.

## The auditor

**The auditor is on for every machine,** as in MPF, and keeps its counts in
`data/audits.yaml`. An `auditor:` section only changes its defaults.

**The totals** (vukery's): `games` and `balls` played and `seconds` of play,
counted as each game ends (a game cut short by a restart isn't). Audits MPF
kept start `games` from MPF's `game_ended` count; MPF didn't keep those
games' balls or time, so they're `untimed`, and the average game leaves
them out.

**MPF's audits,** from `game_starting` to `game_ended`:

- **switches:** how many times each one went active, and how many games each
  has gone without going active. A switch that hasn't gone active in a while is often a
  broken one.
- **events:** how many times each event in `events:` was posted
  (`game_started` and `game_ended` by default).
- **player:** at the end of each game, for each player variable in `player:`
  (`score` by default), the best values (`top`, 10 of them), the `average`,
  and the `total` number of players counted.

```yaml
auditor:
  events:
    - ball_started
    - game_ended
  num_player_top_records: 3
```

**When it counts, and when it writes:** MPF's audits count during games, from its
`enable_events` to its `disable_events` (`game_starting` and `game_ended`), and
`audit:` picks which of the three it keeps (all of them when it's left out). The
file is written soon after each change (`will_autosave`) and each audited event
(`autosave_events`), and at each `save_events` (`ball_ended`) anyway; the
`reset_audit_events` (`auditor_reset`, `factory_reset`) start the audits over.

`is_enabled: false` turns MPF's audits off; the totals are still kept. A game
migrated from MPF keeps its `data/audits.yaml`: vukery reads it as it is
(its `shots` are kept, though vukery doesn't count shots yet).

Every setting, with its default, is in the
[configuration reference](../reference/config.md). Two switch tags leave a
switch out: `no_audit` always, and `no_audit_free` on free play (the
`free_play` setting; a machine without it counts as free play), for coin
switches. A mode can count its own things with
`self.machine.auditor.audit("events", "jackpot")`; `auditor.get(category,
name)` reads one.

**Reading them:** `vuk what audits`, in the machine folder, prints the
counts, the best and average scores, and the switches that haven't gone active in
`missing_switch_min_games` games (10 by default):

```console
$ vuk what audits
Events:
        30  ball_started
...
Switches that haven't gone active in 10 games or more (broken? stuck?):
        14  s_left_sling
```

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `machine_vars:`, `settings:`, `auditor:` | the same sections and settings |
| `self.machine.variables.get_machine_var(name)` / `set_machine_var(name, value)` | `self.machine.variables.get(name)` / `.set(name, value)` |
| `self.machine.settings.get_setting_value(name)` / `set_setting_value` | `self.machine.settings.get(name)` / `.set(name, value)` |
| `get_setting_value_label`, `get_settings()` | `settings.label(name)`, `settings.entries()` |
| `add_setting(SettingEntry(...))` | `settings.add(Setting(...))` |
| `machine_var_<name>` | the same event |
| `self.machine.auditor.audit(...)`, `report_missing_switches()` | `audit(...)`, `missing_switches()` |
| `self.machine.auditor.audit_event(name)` (from a mode) | `self.machine.auditor.audit("events", name)` |
| `remove_machine_var(name)` | `self.machine.variables.remove(name)` |
| `data/machine_vars.yaml`, `data/audits.yaml` | the same files (machine variables are saved as `name: value`) |
| machine variable `expire_secs` | not yet |
| `audit: shots`, `audit_shots` | not yet ([shots](../modes/shots.md) aren't audited) |
| machine variables `audits_switches_<name>` and the like | not yet: read `machine.auditor.get(...)` |
| the service mode's settings and audits menus | the [maintenance mode](../modes/built-in/maintenance.md)'s adjustments and audits pages |
