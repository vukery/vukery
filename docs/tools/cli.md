# The vuk command

`vuk` is vukery's command-line tool. Its commands follow MPF's, renamed so
each one does one thing.

```console
vuk it my_machine  # create a machine, ready to play and test
cd my_machine
vuk it --font Ubuntu  # change it: every text's font
vuk me             # play the game on your computer, with the dashboard
vuk us             # run the game the way a machine does: displays full screen
vuk you            # run the specs, with coverage
vuk on             # on the machine: run the game as a service, from boot
vuk off            # stop it
vuk what           # what's here? check your setup
vuk what fonts     # every font a text can use, to copy
vuk what audits    # what the machine has been doing, and switches that seem broken
vuk --help
```

- **`vuk it NAME`** creates a new machine folder, much like `rails new`: a
  commented machine config, a base mode, specs, asset folders, and a
  `pyproject.toml` that pins vukery. Leave out the name and it asks. See
  [Getting started](../getting-started/index.md#make-a-machine-vuk-it).
- **`vuk it --font NAME`**, in a machine folder, changes that machine: it
  makes `NAME` every text's font (`media: font:` in `config/machine.yaml`).
  `NAME` is one `vuk what fonts` lists, spelled the same way (it suggests the
  right spelling if only the case differs). Only that line changes, or a
  `media:` section is added, so the file's comments stay. If an environment's
  file sets its own `media: font:`, it says so, since that one wins there.
  `vuk it` takes a name or `--font`, not both.

`vuk me` and `vuk us` run the game whose `config/` folder is in the current
folder (or in the folder given with `-C DIR`):

- **`vuk me`** is for working on a game. The game runs with a
  [dashboard](dashboard.md) showing every switch, light, coil and mode, the
  displays, and a virtual playfield you click to play.
- **`vuk us`** is how a machine runs, usually with `VUK_ENV=production`: the
  game and its displays, full screen, with no dashboard.

Every command reads as "vuk ___": `it` (make one), `me` (on your computer),
`us` (for everyone), `you` (the specs), `on` and `off` (the service), `what`
(what's here?).

## Environment variables

vukery uses environment variables for the settings you change on the fly,
not command-line flags.

| Variable | What it sets | Values | Default |
|---|---|---|---|
| `VUK_ENV` | The [environment](#environments) | `development`, `test`, `production` | `development` |
| `VUK_LOG` | One log level for everything (see [Logging](logging.md)) | `debug`, `info`, `warning`, `error` | from the `logging:` config |

```console
VUK_ENV=production vuk us
VUK_LOG=debug vuk us
```

### Environments

- **development** (the default) uses simulated hardware unless you pass
  `--hardware`.
- **test** is what `vuk you` always uses. It never touches hardware.
- **production** runs the real machine.

## Commands

| Command | Status | What it does | MPF equivalent |
|---|---|---|---|
| `vuk what` | **works** | Shows versions, where vukery was installed from, pyglet, FFmpeg and how many fonts there are | `mpf diagnosis` |
| `vuk what fonts` | **works** | Lists the [fonts](../media/scenes.md#fonts) a text can use, one name per line: the machine's own (`assets/fonts/`), then the computer's | |
| `vuk what screens` | **works** | Lists the monitors, numbered for a display's `screen:` | |
| `vuk what audits` | **works** | Prints the [audits](../machine/settings-and-audits.md#the-auditor): events, switches, best and average scores, and switches that haven't closed in a while | MPF's service mode audits |
| `vuk it NAME` | **works** | Creates a machine folder, ready to play and test | `mpf create_config` |
| `vuk it --font NAME` | **works** | In a machine folder: sets `media: font:`, every text's [font](../media/scenes.md#fonts) | |
| `vuk me` | **works** on the simulated platforms | Runs the game with the [dashboard](dashboard.md), in a window | `mpf both` plus `mpf monitor` |
| `vuk you` | **works** | Runs the specs with pytest, always in the test environment, and measures coverage (`--no-cov` turns it off). In a machine folder it covers `modes/`; in vukery itself, the `vukery/` package. Extra arguments go to pytest (`vuk you -k scoring`). | `mpf test` |
| `vuk us` | **works** | Runs the game and a full-screen media controller per display, on the development platform or on real hardware (`VUK_ENV=production`). On the development platform you can also type a switch name in the terminal to tap it. | `mpf`, `mpf game`, `mpf both` |
| `vuk on` | **works** on Linux | Runs the game as a systemd service: `vuk us` in production, from boot, started again if it stops (see [Running a machine](#running-a-machine)). `--status` says whether it's running; `--print` shows the files it would install. | |
| `vuk off` | **works** on Linux | Stops the service (it starts again at boot, or with `vuk on`). `--remove` takes it away. | |
| `vuk up` | planned | What's up: a terminal view of a running game; works over SSH | `mpf -t` |
| `vuk with` | planned | A Python prompt in the running game | `mpf service` |
| `vuk around scan` | planned | Lists boards and firmware | `mpf hardware scan` |
| `vuk around switches` | planned | Shows switch changes live | |
| `vuk around lights` | planned | Walks every LED | |
| `vuk around coil NAME` | planned | Pulses one coil, after asking | |
| `vuk this mode\|show\|scene NAME` | planned | Adds a mode, show or scene | `mpf create_config` |
| `vuk knows` | planned | How it's wired: FAST wiring instructions from your config | `mpf wire` |
| `vuk that` | planned | Typed stubs from your machine config | |

A command that isn't built yet says so and exits with code 2.

### `vuk us` and `vuk me` options

The config decides whether media controllers start: `vuk us` starts one per
display in `displays:`, none without it. `vuk me` starts none, because the
dashboard shows the displays in its own panes. Sound will work the same way, from the
config. (MPF chose with `mpf game` versus `mpf both`, and `--no-sound`.)

| Option | Status | What it does | MPF flag |
|---|---|---|---|
| `--log-dir DIR` | works | Where log files go (default `log/`) | `-l` |
| `--hardware` | works | Allow real hardware in development | |
| `--preload` | planned | Load every asset at startup | `-f` |

### Global options

| Option | What it does |
|---|---|
| `-C DIR` | The game folder (default: the current folder) |
| `--version` | Print vukery's version |

## Running a machine

On the machine (Linux), once, in the game's folder:

```console
vuk on               # set the machine up and start the game (asks for your password: sudo)
```

That's all: a game needs no setup files of its own. `vuk on`:

- installs `vukery-<folder>.service`, which runs `uv run vuk us` with
  `VUK_ENV=production` in the game folder, as you, once the display is up. It
  keeps the screen from blanking, and starts the game again three seconds
  after it stops;
- installs udev rules (`99-vukery.rules`) so ModemManager doesn't probe the
  FAST boards' serial ports at boot;
- adds you to the `dialout` group for the serial ports, if you aren't in it
  (it counts from the next login);
- logs you in to the desktop at boot, on Xorg, with no screen blanking:
  - **Xubuntu (lightdm):** with no mouse cursor either
    (`/etc/lightdm/lightdm.conf.d/50-vukery.conf`);
  - **Ubuntu (GDM):** sets auto-login and turns Wayland off in
    `/etc/gdm3/custom.conf`, keeping your file as `custom.conf.vukery-backup`
    (`vuk off --remove` puts it back). The service also turns off GNOME's
    idle blanking and lock screen;
  - with another login manager, it says to turn on auto-login in its
    settings.

Then reboot once to see it all come up by itself.

```console
vuk on --status      # is it running?
journalctl -u vukery-combat -f   # follow its output
vuk off              # stop it; it starts again at the next boot
vuk off --remove     # take it all away (your group membership stays)
vuk on --print       # show the files vuk on writes, install nothing
```

Run `vuk on` again after changing the game: it rewrites the files and
restarts the service. `vuk us` stops cleanly on SIGTERM, which is how systemd
stops it. Only one `vuk us` can run the hardware at a time: a second one says
which process has it.

## Coming from MPF

| MPF | vukery |
|---|---|
| `-X` (smart virtual), `-x` (virtual), `-P` (production) | `VUK_ENV=development`, `VUK_ENV=test`, `VUK_ENV=production` |
| `-v`, `-V` (verbose logging) | `VUK_LOG=debug`, or per component in the `logging:` config |
| `-a`, `-A` (config cache) | not needed: vukery has no config cache |
| `-b` (no BCP) | not needed: vukery doesn't use BCP |
| `mpf build` | not needed: no production bundle |
| `mpf mc` | not needed: `vuk us` starts a media controller per display, and `vuk me` draws them itself |
