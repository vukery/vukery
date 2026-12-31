# Maintenance

!!! note "What works"
    Built: getting in with the buttons or service buttons, the switch, coil
    and light tests (grids, with where each is wired), the adjustments, coil
    strength and audits pages, items a game adds to the menu, and UPDATE and
    RESTART under `vuk up` or vukery-os.

A [built-in mode](index.md) for working on the machine from the machine
itself, with its buttons and its display, and no laptop. It's vukery's
counterpart of MPF's service mode. It opens any time, and **getting in during a
game ends that game** where it is.

```yaml
maintenance:
  is_enabled: true      # default: true in production and test, false in development
  hold: 2s           # how long the combo is held (default: 2s)
```

It's on by default in production and test, and off in development (turn it on
in `config/environments/development.yaml` to try it in `vuk me`). It isn't
listed in `modes:`.

**On location:** a machine made with `vuk it` sets `maintenance: enabled:
true` in `config/environments/production.yaml`. The comment above it
recommends turning it off on a machine left unattended without service
switches, so a player can't open it with the combo. That turns off the service
buttons too. What was set in it (the settings, the [coil strengths](#coil-strength))
still applies.

## Getting in and around

| | With the game's buttons | With service buttons |
|---|---|---|
| **Get in** (any time) | hold both flippers and start, in any order, for `hold` | enter |
| **Next / previous** | right flipper / left flipper | up / down |
| **Pick** | start | enter |
| **Back** (and out, from the menu) | both flippers together | esc |

- The buttons are the switches tagged `start`, `left_flipper` and
  `right_flipper`. Service buttons are switches tagged MPF's
  `service_enter`, `service_up`, `service_down` and `service_esc`.
- A game starts, and a player joins, as start is let go, so the combo never
  does either, whatever order the buttons went down in: a start press that had
  both flippers down with it at any time starts nothing, even given up on
  before `hold`. Start with one flipper down still does.
- While it's open, attract waits: no music, light show or attract scenes
  under the menu. It starts again as maintenance closes.
- **During a game,** getting in ends it at once, as
  [`abandon()`](attract-and-game.md) does: the flippers and ball saves go off,
  the game's modes stop and `game_ended` is posted, with no bonus, high scores
  or match. The scores are in the log. Its balls stay where they are: leaving
  maintenance, attract brings them home before the next game.
- If the combo doesn't open it, check the log: each button that goes active is
  there (`<<<<<<< s_flipper1 active >>>>>>>`). Start with only one flipper down
  starts a game, or says `A game can't start right now` while balls are
  missing.
- A flipper counts when it's let go: left alone steps back, right alone steps
  on, both together go back.
- It posts MPF's `service_mode_entered` and `service_mode_exited`. Ball saves
  turn off on the first, as in MPF.

## The menu

| Menu | Items |
|---|---|
| MAINTENANCE | TESTS, ADJUSTMENTS, [COIL STRENGTH](#coil-strength), AUDITS, then the game's own [items](#a-games-own-items), and [UPDATE](#update) and [RESTART](#restart) under `vuk up` or vukery-os |
| TESTS | SWITCHES, COILS, LIGHTS |

Both flippers (or esc) go back up a level, and out from the top.

![The maintenance menu, on TESTS](../../images/maintenance/menu.png)

*The menu: [COMBAT](https://github.com/deathsave/combat)'s, drawn at 1280x720, a standard 720p monitor. Every screen here is
[COMBAT](https://github.com/deathsave/combat) with the audits it kept on its
location.*

## The tests

Each test is a grid of every switch and coil, in the config's order, or
every light, by name (`l_ball2` before `l_ball10`, so lights with the same
start are together, whatever boards they're on), down the columns. **Each cell has the name, and under it, smaller, the board
and number it's wired to**: its `number` from the config (`bb0804-1` on FAST;
a light's channels when it has those instead of a number).

**The grids fit the display,** each test its own: cells as big as show them
all on one page (up to about twice 480 by 80 pixels, and never too tall for
a long name), or, when there are more than fit, as many cells of about 480 by
80 as the display holds, a page at a time. On [COMBAT](https://github.com/deathsave/combat)'s 1920x720 that's its
36 switches on one page of four columns of nine, and its coils in two big
columns; a 1080p display holds 56 a page. To choose yourself:

```yaml
maintenance:
  columns: 4
  rows: 9
```

![The switch test: two trough switches closed, one missing](../../images/maintenance/switches.png)

*The switch test: the trough's two balls hold their switches active (green),
and `s_rollover_top_6` hasn't gone active in 223 games (red).*

- **Switches:** a cell is white while its switch is inactive, **green** while
  it's active, and **red** when it hasn't gone active in
  [`missing_switch_min_games`](../../running/settings-and-audits.md#the-auditor)
  games: check it. Close any switch on the
  playfield and its cell turns green. With more than 36 switches, a flipper
  turns the page. With a [`switch_sound`](#its-settings), each switch that
  goes active plays it, so you hear it from the playfield without watching the
  display.
- **Coils:** a flipper moves to the next or previous coil (yellow), and
  start pulses it with its own pulse. The engine's
  [coil limits](../../devices/coils.md) apply, as everywhere. A flipper's
  `hold_coil` isn't listed: a hold winding isn't made to be pulsed on its
  own. A ball device's eject coil, with a ball in the device, ejects that
  ball through the device (the trough's goes to the plunger lane, say), so
  the ball is expected where it lands.
- **Lights:** a flipper moves to the next or previous light (yellow), and
  that light blinks on the playfield; everything else is off, shows
  included. **Start turns every light on,** to spot one that's out, and
  start again goes back to one at a time. On the way out, every light goes
  back to what it was showing.
![The coil test, on the right flipper](../../images/maintenance/coils.png)

*The coil test, on `c_flipper_main_2`: start pulses it. Its 13 coils fit
one page, so the cells are bigger.*

![The light test, on the bonus multiplier](../../images/maintenance/lights.png)

*The light test: `l_bonus_multiplier` blinks on the playfield. 106 lights
take four pages.*

- **Ball search is off** while the maintenance mode runs, so it doesn't
  start firing coils while you work.

## Adjustments

Each operator [setting](../../running/settings-and-audits.md), in its `sort`
order, with its value: the volume, balls per game and free play (every
machine has them), the ones the built-in modes add ([tilt](tilt.md)'s
`warnings_to_tilt`, [match](match.md)'s `match_percentage`,
[replay](replay.md)'s `replay_auto`), and the game's own `settings:`.

- The flippers step through them.
- **Start changes one:** the value turns yellow, the flippers choose
  among its values, and start saves it. Both flippers leave it as it was.
- A saved setting is a machine variable, so it's kept across restarts.
- **The volume comes first,** from 0 to 20 (full, by default). While it's
  being chosen, everything already playing (attract's music, say) plays at
  the choice, so you hear it before saving; both flippers put it back.
![Choosing the volume](../../images/maintenance/adjustments_volume.png)

*Choosing the volume: yellow while it's being changed, and everything
playing already plays at 17.*

- **Last, the resets,** each start, then start again (moving away cancels):
  - **RESET SETTINGS:** every setting back to its default;
  - **RESET HIGH SCORES:** the [high score](high-score.md) tables back to
    their `defaults` (with the high score mode).

## Coil strength

Every coil that's wired, with how hard it fires: SOFTEST, SOFT, NORMAL (the config's
pulse), STRONG or STRONGEST, and the milliseconds that makes.
[Coils](../../devices/coils.md#softer-or-stronger-on-the-machine) has what each one is.

- The flippers step through the coils.
- **Start changes one:** the strength turns yellow and the flippers choose. Start again
  saves it and **fires the coil**, to see. Both flippers leave it as it was.
- It's kept across restarts, and games play with it, flippers, slingshots and pop bumpers included.
- **RESET COIL STRENGTHS,** last, puts them all back to NORMAL: start, then start again.

**Changing a coil's pulse in the config clears its strength:** once `default_pulse_ms` or
`default_pulse_power` is different, that coil is back to NORMAL at the next start, and
the log says so. The other coils keep theirs. Each time vukery starts, the log lists
the coils that aren't at NORMAL.

![Making a coil stronger](../../images/maintenance/coil_strength.png)

*Making [COMBAT](https://github.com/deathsave/combat)'s trough eject stronger: yellow
while it's being chosen.*

## Audits

One line each, as `vuk what audits` prints them:

- **the totals:** GAMES PLAYED, BALLS PLAYED, PLAY TIME and the AVERAGE
  GAME, counted as each game ends;
- **the earnings,** the coins and the paid, free and awarded games (with the
  [credits](credits.md) mode);
- **the high scores,** each table's entries (with the
  [high score](high-score.md) mode).

Then the [auditor](../../running/settings-and-audits.md#the-auditor)'s (on
for every machine, unless `auditor: enabled: false`):

- each audited event and its count;
- each audited player variable's best value, average and players counted;
- the switches that haven't gone active in `missing_switch_min_games` games
  (broken? stuck?);

Last, **RESET AUDITS:** start, then start again, starts them all over (the
totals too). With credits, **RESET EARNINGS** does the same for the earnings,
once the cash box is emptied.

![A missing switch in the audits](../../images/maintenance/audits_missing.png)

*A switch that hasn't gone active in 223 games, from the audits MPF kept: check
it.*

## Restart

When [`vuk up`](../../running/index.md#from-boot-vuk-up)'s service runs the
machine, or [vukery-os](../../running/vukery-os.md)'s, the menu ends with **RESTART**.
vukery closes, which turns everything off, and the service starts it again about three seconds later, with the machine's config and
modes as they are then: after changing them over the network, say. Credits, settings,
audits and high scores are kept.

It isn't there when you run `vuk us` yourself, as nothing would start it again.

## Update

When the game came from git (its folder is a clone, as the
[vukery-os installer](../../running/vukery-os.md) makes it), **UPDATE** comes before
RESTART. It brings the game up to its newest release, the highest tag like `v0.3.17`, or,
in a repo with no releases yet, to the tip of `main`. The display says what it's doing
(FETCHING, INSTALLING), then restarts into the new version (`v0.3.17: RESTARTING`).
`vuk update` does the same from a terminal.

**On a machine that runs [vukery-os](../../running/vukery-os.md), UPDATE updates
vukery-os too,** once the game is done: it downloads vukery-os's newest release
into its other slot. Then it says `NEW VUKERY-OS INSTALLED, PRESS START TO REBOOT`,
and start reboots into it (and into a new game version, if there's one too).
Leave maintenance instead, and the next power-on runs it.

It only moves forward, and changes nothing when it can't:

| It says | Because |
|---|---|
| `UP TO DATE: v0.3.17` | the game is on it already |
| `LOCAL CHANGES` | files git tracks were changed on the machine: the log lists them |
| `AHEAD OF v0.3.17` | the game is past the newest release (on `main`, say) |
| `CAN'T REACH GIT` | no network, or the repo won't let the machine in (its deploy key) |
| `UPDATE FAILED` | the new version's packages didn't install (`uv sync --locked`): the game goes back to the version it had |
| `NEW VUKERY-OS INSTALLED, PRESS START TO REBOOT` | a new vukery-os is in the other slot: start reboots into it |
| `CAN'T REBOOT: SWITCH IT OFF AND ON` | this vukery-os (0.0.6) doesn't let the game reboot: power it off and on |
| `OS UP TO DATE` | vukery-os is on its newest release |
| `OS NEEDS SSH` | this vukery-os (0.0.5 or before) doesn't let the game update it: once, over SSH, `sudo vukery-os update` |
| `OS UPDATE FAILED` | it couldn't download it (the log says why): the machine runs the version it has |

Credits, settings, audits and high scores are in `data/`, which a game leaves out of git:
an update keeps them.

Over SSH (`git@github.com:you/game.git`), it never asks for anything, and it trusts the git
host the first time it sees it, as the installer does: a machine whose game was copied over by
hand needs nothing more than its key added to the repo.

**A GitHub, GitLab or Bitbucket SSH address it can't reach is tried again over https**
(`https://github.com/you/game.git`). A game sent with `vuk in` keeps the address the
computer cloned it with, and a machine with no key of its own still updates it, if the repo
is public. A private one needs the machine's key added to the repo.

## A game's own items

`items` adds menu items after vukery's. Picking one runs its action, given
the mode. What it returns, a short text, shows under the menu for
`message_seconds` (`DONE` if it returns nothing):

```python
from vukery.modes import Maintenance, MenuItem


def knock(mode):
    mode.machine.coils["c_knocker"].pulse()
    return "KNOCKED"


class CombatMaintenance(Maintenance):
    items = (MenuItem("FIRE KNOCKER", knock),)
```

## Its settings

`modes/maintenance/mode.py` changes the look, `message_seconds` (2),
`items`, `switch_sound` (none) and `font`. Its pages are for reading, so
they use the media controller's plain font and not the game's
(`media: font:`), unless you set one:

```python
from vukery.modes import Maintenance


class CombatMaintenance(Maintenance):
    message_seconds = 3
    font = "DejaVu Sans"
    switch_sound = "bullet_ping_pool"   # the switch test plays it as each switch goes active
```

Its `look`, a `Maintenance.Look`, has the seven screens (`menu`, `switches`, `coils`, `lights`,
`adjustments`, `strength`, `audits`), each a scene. They read:

- the menus: `{maintenance.title}`, `{maintenance.item}`,
  `{maintenance.position}` and `{maintenance.message}`;
- the tests: `{maintenance.cell_1}` and on (the names; `grid()` in
  `vukery.modes.maintenance` makes a test's page, any size),
  with `_number`, `_background`, `_color` and `_border` for each
  (`{maintenance.cell_1_number}`…), `{maintenance.position}` (the page) and
  `{maintenance.hint}`;
- adjustments and audits: `{maintenance.name}`, `{maintenance.value}` (and
  `{maintenance.value_color}`) and `{maintenance.position}`.

## Its steps

Override any of these in the mode's subclass (see [changing a built-in mode](index.md#changing-one)). A step keeps the events it runs on; call `super()` to keep what it does.

| Step | When |
|---|---|
| `exit()` | the menu's EXIT, or the door closing: maintenance stops |
| `start_update()` | the Update page's start: the game, then vukery-os, unless one is running |
| `switch_changed(name, state)` | a switch changes inside: the switch test shows it (and plays `switch_sound` as it goes active) |
| `cue(cue)` | a [cue](../index.md#cues) asks for it: it starts, with no game on |

| Decision | Returns |
|---|---|
| `menu(page)` | a menu's items: each one's label, and its page or the game's [item](#a-games-own-items) |
| `cells(page)` | how many cells a test's page has, from its grid |
| `is_in_use` | it's open or opening: attract waits, and no game starts or player joins |

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| the `service` mode, with the service door and buttons | `maintenance:`, with the game's buttons or the service buttons |
| `service_mode_entered`, `service_mode_exited` | the same events |
| switch, coil and light tests | the same three tests, as grids with where each is wired |
| settings and audits menus | the adjustments and audits pages (and `vuk what audits`) |
| factory reset, reset high scores | RESET SETTINGS and RESET HIGH SCORES, last in adjustments |
| entering during a game ends it | the same: no bonus, high scores or match |
