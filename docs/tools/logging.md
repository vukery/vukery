# Logging

!!! note "0.0.x"
    Logging is built, tested, and started by `vuk me` and `vuk us`.

vukery's logs look like MPF's, but each environment writes to one file
instead of a new one every run, and every component can be switched on or
off.

## Where logs go

One file per environment, in the game's `log/` folder:

```text
log/development.log
log/production.log
```

Each run is appended after a separator line:

```text
===== vukery started 2026-11-25 21:04:10 (development) =====
2026-11-25 21:04:10,651 : INFO : fast.net : Connected to FP-CPU-002-2 with firmware v01.05
```

As each game ends, the log has every player's final score, so it's there even if the
display wasn't:

```text
2026-12-14 21:47:03,112 : INFO : modes.game : Game over. player 1: 1,240,550, player 2: 87,300
```

Files rotate when they reach 10 MB, and the last 5 are kept. The `test`
environment writes no file.

## The `logging:` config

```yaml
logging:
  level: info        # the default for every component
  console: info      # the most detail the console shows
  file: debug        # the most detail the log file gets
  components:        # per component; everything under a name follows it
    fast: debug      # all FAST logging
    fast.rgb: off    # except the RGB port
  max_file_mb: 10
  backups: 5
```

Levels are `off`, `error`, `warning`, `info` and `debug`.

### Component names

Every part of vukery logs under a dotted name. A level set on a name applies
to everything under it, so `fast: debug` covers `fast.net`, `fast.rgb`,
`fast.switch` and the rest.

| Name | What logs under it |
|---|---|
| `fast` | The FAST platform |
| `fast.net` | The NET port (switches, coils, I/O boards) |
| `fast.rgb` | The Nano's RGB (LED) port |
| `fast.switch` | Individual FAST switches |
| `fast.driver` | Individual FAST drivers (coils) |
| `fast.led` | FAST LEDs |
| `cobrapin` | The CobraPin platform, and a name for each chain (`cobrapin.0`): its boards, and at `debug` every message but the polls and the regular repeats (no news) |
| `cobrapin.0.lights` | A chain's lamp and LED changes, at `debug`: many a second in a light show, so they're named apart, to switch on alone when hunting a light |
| `devices.coil` | One name each (`devices.coil.c_kicker`): at `debug`, every pulse, on and off, with its strength |
| `devices.light` | One name each (`devices.light.l_ball1`): at `debug`, every color a mode puts on it or takes off, and which mode (a show's frames aren't: the show is); and, during a game, every change in what it shows, whatever changed it (`now ffffff (was 000000)`). Right after a switch's line, these say what the hit lit |
| `shows` | At `debug`, every show played (its mode, priority, how many times) and stopped |
| `media` | The media server: at `debug`, what each display shows, and every sound played |
| `events` | At `debug`, every event, with its arguments: a player variable's change is one (`player_score`) |
| `serial_ports` | The game's own [serial ports](../hardware/serial-ports.md), one name each (`serial_ports.score_displays`): what's written, and at `debug` what the board sends back |

More names are added as more of vukery is built.

**To log everything on a machine** while hunting a problem, `level: debug`
keeps it light: about 1 KB a second in a game, almost nothing in attract.
Give it room, so a game you want to read isn't rotated away:

```yaml
logging:
  level: debug
  max_file_mb: 50
  backups: 20               # 1 GB in all: days of play
  components:
    cobrapin.0.lights: info # a light show changes many lights a second
```

## Changing the level on the fly

`VUK_LOG` sets **one level for everything**. It overrides the whole
`logging:` config, components included:

```console
VUK_LOG=debug vuk us
```

It accepts `debug`, `info`, `warning` or `error`. To change one component,
use the `logging:` config.

## Coming from MPF

- **The line format is the same as MPF's.**
- **No more timestamped file per run.** vukery appends to one file per
  environment.
- **`debug: true` still works** on the settings that had it in MPF, such as
  `fast: net: debug: true`. It means the same as setting that component to
  `debug` in `logging:`.
- **MPF's `-v` and `-V` flags** become `VUK_LOG=debug`.
