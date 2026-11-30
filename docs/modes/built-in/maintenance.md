# Maintenance

!!! note "0.0.x"
    Built: getting in with the buttons or service buttons, the switch, lamp
    and coil tests, the settings and audits pages, and items a game adds to
    the menu.

A [built-in mode](index.md) for working on the machine from the machine
itself, with its buttons and its display, and no laptop. It's vukery's
counterpart of MPF's service mode, and it only opens **between games**.

```yaml
maintenance:
  enabled: true      # default: true in production and test, false in development
  hold: 2s           # how long the combo is held (default: 2s)
```

It's on by default in production and test, and off in development (turn it on
in `config/environments/development.yaml` to try it in `vuk me`). It isn't
listed in `modes:`.

**On location:** a machine made with `vuk it` sets `maintenance: enabled:
true` in `config/environments/production.yaml`. The comment above it
recommends turning it off on a machine left unattended without service
switches, so a player can't open it with the combo.

## Getting in and around

| | With the game's buttons | With service buttons |
|---|---|---|
| **Get in** (in attract) | hold both flippers, then hold start too, for `hold` | enter |
| **Next / previous** | right flipper / left flipper | up / down |
| **Pick** | start | enter |
| **Back** (and out, from the menu) | both flippers together | esc |

- The buttons are the switches tagged `start`, `left_flipper` and
  `right_flipper`. Service buttons are switches tagged MPF's
  `service_enter`, `service_up`, `service_down` and `service_esc`.
- Start pressed while both flippers are down doesn't start a game, so the
  combo never starts one. Start with one flipper down still does.
- A flipper counts when it's let go: left alone steps back, right alone steps
  on, both together go back.
- It posts MPF's `service_mode_entered` and `service_mode_exited`. Ball saves
  turn off on the first, as in MPF.

## The menu

SWITCH TEST, LAMP TEST, COIL TEST, SETTINGS and AUDITS, then the game's own
[items](#a-games-own-items).

## The tests

- **Switch test:** a grid of ten bordered slots, two columns of five (the
  left column first). A switch takes the next empty slot the first time it
  closes, and keeps it. A slot is green with black text while its switch is
  active, and black with white text once it opens. When all ten are taken, a
  new switch takes the slot of the inactive switch that was hit longest ago,
  so switches that stay closed (balls sitting in the trough) are never pushed
  out. The switches already active when the test starts fill the first slots
  (not the buttons held to pick it). With more active switches than slots,
  the screen counts the ones it has no room for.
- **Lamp test:** one light at a time, white, with its name, in the config's
  order. Everything else is off, shows included. The flippers step through
  them. Start runs through them by itself (`lamp_test_seconds` each, then it
  stops on the last one), and start again stops it. On the way out, every
  light goes back to what it was showing.
- **Coil test:** pick a coil, and start pulses it with its own pulse. The
  engine's [coil limits](../../devices/coils.md) apply, as everywhere. A
  flipper's `hold_coil` isn't listed: a hold winding isn't made to be pulsed
  on its own. A ball device's eject coil, with a ball in the device, ejects
  that ball through the device (the trough's goes to the plunger lane, say),
  so the ball is expected where it lands.
- **Ball search is off** while the maintenance mode runs, so it doesn't
  start firing coils while you work.

## Settings

Each operator [setting](../../machine/settings-and-audits.md), in its `sort`
order, with its value: free play (every machine has it), the ones the
built-in modes add ([match](match.md)'s `match_percentage`,
[replay](replay.md)'s `replay_auto`), and the game's own `settings:`.

- The flippers step through them.
- **Start changes one:** the value turns yellow, the flippers choose
  among its values, and start saves it. Both flippers leave it as it was.
- A saved setting is a machine variable, so it's kept across restarts.

## Audits

With an [`auditor:`](../../machine/settings-and-audits.md#the-auditor)
section, one line each, as `vuk what audits` prints them:

- each audited event and its count;
- each audited player variable's best value, average and players counted;
- the switches that haven't closed in `missing_switch_min_games` games
  (broken? stuck?);
- last, **RESET AUDITS:** start, then start again, starts them over.

Without an `auditor:` section, the page says so.

## A game's own items

`items` adds menu items after vukery's. Picking one runs its action, given
the mode. What it returns, a short text, shows under the menu for
`message_seconds` (`DONE` if it returns nothing):

```python
from vukery.modes import Maintenance, MenuItem


def clear_high_scores(mode):
    mode.post("high_score_reset")
    return "CLEARED"


class CombatMaintenance(Maintenance):
    items = (MenuItem("CLEAR HIGH SCORES", clear_high_scores),)
```

## Customizing

`modes/maintenance/mode.py` changes the look, `lamp_test_seconds`,
`message_seconds` (2) and `items`:

```python
from vukery.modes import Maintenance


class CombatMaintenance(Maintenance):
    lamp_test_seconds = 0.5
```

Its `look` has the six screens (`menu`, `switches`, `lamps`, `coils`,
`settings`, `audits`), each a scene. They read `{maintenance.item}`,
`{maintenance.position}`, `{maintenance.message}`, `{maintenance.name}`,
`{maintenance.value}` (and `{maintenance.value_color}`),
`{maintenance.switch_1}` to `{maintenance.switch_10}` (with
`{maintenance.switch_1_background}` and `{maintenance.switch_1_color}` and so
on), and `{maintenance.more}`.

## Coming from MPF

| MPF | vukery |
|---|---|
| the `service` mode, with the service door and buttons | `maintenance:`, between games, with the game's buttons or the service buttons |
| `service_mode_entered`, `service_mode_exited` | the same events |
| switch, coil and light tests | the same three tests |
| settings and audits menus | the settings and audits pages (and `vuk what audits`) |
| entering during a game ends it | it opens only between games |
