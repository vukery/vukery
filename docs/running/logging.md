# Logging

!!! note "What works"
    Logging is built, tested, and started by `vuk me` and `vuk us`.

vukery's logs look like MPF's, but each environment writes to one file
instead of a new one every run, and every component can be switched on or
off.

**The file keeps everything (`debug`) by default,** so when something odd
happens on a machine, it's in the log afterwards, without having turned
anything on first. It's light: about 1 KB a second in a game. A machine
[on route](index.md#putting-a-machine-on-route) can log less.

## Where logs go

One file per environment, in the game's `log/` folder:

```text
log/development.log
log/production.log
```

Each run is appended after a line naming vukery's version and the game's: its
name, and its release and commit if it's a git checkout (`-dirty` with changes
not committed). Any log can be matched to the code that wrote it:

```text
===== vukery 0.0.120 started 2026-12-18 21:30:04 (production): grand-prix v0.3.35 (ce1861a) =====
2026-12-18 21:30:04,651 : INFO : fast.net : Connected to FP-CPU-002-2 with firmware v01.05
```

The game's name is `machine: name:` if the config gives one, else the git
repo's (the end of `origin`'s address), else the folder's. On
[vukery-os](vukery-os.md) the folder is `game/`, so a game in git is
named by its repo there too. Recordings and [`vuk over`](../tools/over.md) use the same
name.

```yaml
# config/machine.yaml
machine:
  name: grand-prix
```

Each game is easy to find: it has an id (when it started), and every ball says
whose it is. As the game ends, the log has every player's final score, so it's
there even if the display wasn't:

```text
2026-12-18 21:31:10,204 : INFO : modes.game : Game 2026-12-18-213110 started
2026-12-18 21:31:10,205 : INFO : modes.game : Player 1 added
2026-12-18 21:31:10,207 : INFO : modes.game : Player 1, ball 1
2026-12-18 21:31:12,880 : INFO : modes.game : Player 2 added
2026-12-18 21:33:41,019 : INFO : modes.game : Player 2, ball 1
2026-12-18 21:47:03,112 : INFO : modes.game : Game 2026-12-18-213110 over. player 1: 1,240,550, player 2: 87,300
```

Files rotate when they reach 50 MB, gzipped (`production.log.1.gz`, about a tenth
of the size), and the last 20 are kept: months of play. Read one with `zless` or
`zgrep`. The `test` environment writes no file.

Each game is also recorded in `log/recordings/`: what went into it, so
[`vuk over`](../tools/over.md) can play it again on your computer and pull this log's
lines for the same minutes.

The console shows `info`, so `vuk me` in a terminal says what's happening
without the detail. **In production it shows only warnings and errors:** the
service's console goes to the system journal (`journalctl -u vukery` on vukery-os), which
keeps what matters for a game that won't start, and the file has the rest.

## The `logging:` config

```yaml
logging:
  level: debug       # the default for every component (default: debug)
  console: info      # the most detail the console shows (default: info; production: warning)
  file: debug        # the most detail the log file gets (default: debug)
  components:        # per component; everything under a name follows it
    fast: info       # FAST's lines, but not its debug ones
    fast.rgb: off    # and nothing from the RGB port
  max_file_mb: 50    # (default: 50)
  backups: 20        # rotated files kept, gzipped (default: 20)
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
| `cobrapin.0.lights` | A chain's lamp and LED changes, at `debug`: many a second in a light show, so they're named apart, and off (`info`) unless the `logging:` config names them, to switch on when hunting a light |
| `devices.coil` | One name each (`devices.coil.c_kicker`): at `debug`, every pulse, on and off, with its strength |
| `devices.light` | One name each (`devices.light.l_ball1`): at `debug`, every color a mode puts on it or takes off, and which mode (a show's frames aren't: the show is); and, during a game, every change in what it shows, whatever changed it (`now ffffff (was 000000)`). Right after a switch's line, these say what the hit lit |
| `shows` | At `debug`, every show played (its mode, priority, how many times) and stopped |
| `media` | The media server: at `debug`, what each display shows, and every sound played |
| `modes` | One name each (`modes.base`): when it starts (with its priority) and stops, and what it [logs itself](#from-a-mode) |
| `events` | At `debug`, every event, with its arguments: a player variable's change is one (`player_score`) |
| `serial_ports` | The game's own [serial ports](../hardware/serial-ports.md), one name each (`serial_ports.score_displays`): what's written, and at `debug` what the board sends back |

More names are added as more of vukery is built.

!!! warning "Light changes are left out of the log, even at `debug`"
    A light show changes lights many times a second, so the lamp and LED
    messages sent to the boards are logged only when the config names them,
    one chain at a time. `level: debug`, `VUK_LOG=debug` and `is_debugging: true`
    don't turn them on. A run logging at `debug` says so in its log, once
    for each chain:

    ```text
    INFO : cobrapin.0 : Light changes aren't logged, even at debug: to log them, set logging: components: cobrapin.0.lights: debug
    ```

    To log them:

    ```yaml
    logging:
      components:
        cobrapin.0.lights: debug   # every lamp and LED change sent to chain 0's boards
        cobrapin.1.lights: debug   # and chain 1's
    ```

    What each light shows, and which mode or show put it there, is logged at
    `debug` either way (`devices.light`). See
    [CobraPin](../hardware/cobrapin.md#light-changes-in-the-log).

On FAST, the boards' traffic is logged with `is_debugging: true` on the port
(`fast: net: is_debugging: true`).

## From a mode

A mode logs under its own name (`modes.base`), at four levels, with `%s` for each
value as Python's logging does:

```python
self.info_log("Jackpot lit for %s seconds", LASTS)
self.debug_log("Lane %s lit", lane)
self.warning_log("No ball in the lock")
self.error_log("Lap %s is past the last", lap)
```

`info` and up are in the log by default; `debug` too, as the file keeps
everything. To log less for one mode, give its name in `logging: components:`.

## Changing the level on the fly

`VUK_LOG` sets **one level for everything**. It overrides the whole
`logging:` config, components included:

```console
VUK_LOG=debug vuk us
```

It accepts `debug`, `info`, `warning` or `error`. To change one component,
use the `logging:` config.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

- **The line format is the same as MPF's.**
- **No more timestamped file per run.** vukery appends to one file per
  environment.
- **MPF's `debug: true` is `is_debugging: true`,** on the settings that had it,
  such as `fast: net: is_debugging: true`. It means the same as setting that
  component to `debug` in `logging:`.
- **MPF's `-v` and `-V` flags** become `VUK_LOG=debug`.
