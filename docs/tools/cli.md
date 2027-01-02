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
vuk up             # on a desktop Linux machine: run the game as a service, from boot
vuk on             # on the machine: start the game, or restart it if it's running
vuk off            # stop it
vuk what           # what's here? check your setup
vuk what docs      # where this vukery's own docs and examples are
vuk what fonts     # every font a text can use, to copy
vuk what audits    # what the machine has been doing, and switches that seem broken
vuk what survives  # each function broken in turn, and the ones no spec notices
vuk what weighs    # about how much memory the game takes on vukery-os
vuk --help
```

**In a machine folder, `vuk` runs the machine's own vukery,** the version in
its `uv.lock`: it hands off to `uv run vuk`, which installs it in `.venv/` the
first time. Elsewhere (`vuk it my_machine`, say) it's the `vuk` you
installed. See
[Each machine runs its own vukery](../getting-started/index.md#each-machine-runs-its-own-vukery).

- **`vuk it NAME`** creates a new machine folder, much like `rails new`: a
  commented machine config, a base mode, specs, asset folders, and a
  `pyproject.toml` that pins vukery. Leave out the name and it asks. See
  [Getting started](../getting-started/index.md#make-a-machine-vuk-it).
  **`vuk it .`** makes the folder you're in a machine: a game moving from MPF keeps its files.
  `vuk it` adds what isn't there and writes over nothing (it lists what it kept), and a folder
  whose `config/` has YAML keeps that as its config, with no example config, base mode or spec.
  A folder that's a vukery machine already is refused.
- **`vuk it --organize`**, in a machine folder, puts each config section in
  [its file](../getting-started/writing-a-game.md#which-file-each-section-goes-in)
  (`switches.yaml`, `lights.yaml`, `coils.yaml`…), saying what it moved. A
  section moves as text, with its comments. It loads the config before and
  after, and changes nothing if they differ. A section whose file already
  has one stays put, for you to merge. `config/environments/` isn't touched.
- **`vuk it --font NAME`**, in a machine folder, changes that machine: it
  makes `NAME` every text's font (`media: font:`, in the config file that
  has `media:`, or a new `config/media.yaml`).
  `NAME` is one `vuk what fonts` lists, spelled the same way (it suggests the
  right spelling if only the case differs). Only that line changes, or a
  `media:` section is added, so the file's comments stay. If an environment's
  file sets its own `media: font:`, it says so, since that one wins there.
  With a name, `vuk it fallout --font Wideg` makes the machine and sets its font.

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
| `VUK_ENV` | The [environment](../running/index.md#environments) | `development`, `test`, `production` | `development` |
| `VUK_LOG` | One log level for everything (see [Logging](../running/logging.md)) | `debug`, `info`, `warning`, `error` | from the `logging:` config |

```console
VUK_ENV=production vuk us
VUK_LOG=debug vuk us
```

## Commands

| Command | Status | What it does | MPF equivalent |
|---|---|---|---|
| `vuk what` | **works** | Shows versions, where vukery was installed from, pyglet, FFmpeg and how many fonts there are | `mpf diagnosis` |
| `vuk what docs` | **works** | Says where this vukery's own docs (a Markdown file a page) and [examples](../getting-started/examples.md) are: they come with it, so an agent reads the ones for the vukery a game has, not vukery.com's latest | |
| `vuk what fonts` | **works** | Lists the [fonts](../media/actors.md#fonts) a text can use, one name per line: the machine's own (`assets/fonts/`), then the computer's | |
| `vuk what screens` | **works** | Lists the monitors, numbered for a display's `screen:` | |
| `vuk what audits` | **works** | Prints the [audits](../running/settings-and-audits.md#the-auditor): events, switches, best and average scores, and switches that haven't closed in a while | MPF's service mode audits |
| `vuk what smells` | **works** | Lists [what's drifting](smells.md) in the game's code: unused, misspelled, copied, too big. `--strict` fails on [Sandi Metz's rules](smells.md#in-ci) broken, for CI | |
| `vuk what weighs` | **works** | Estimates the game's [memory on vukery-os](weighs.md), says what computer it wants, and lists pictures and videos bigger than they're drawn. `--trim` makes them the size they're drawn at | |
| `vuk what survives` | **works** | Breaks each function in `modes/` in turn, in a copy of the game, and lists the ones [no spec notices](../testing/index.md#finding-what-isnt-specced) and the ones no spec runs. A path (`vuk what survives modes/pit`) breaks only what's under it | |
| `vuk it NAME` | **works** | Creates a machine folder, ready to play and test | `mpf create_config` |
| `vuk it --organize` | **works** | In a machine folder: puts each config section in its file, by convention | |
| `vuk it --font NAME` | **works** | In a machine folder, or with a new machine's name: sets `media: font:`, every text's [font](../media/actors.md#fonts) | |
| `vuk me` | **works** on the simulated platforms | Runs the game with the [dashboard](dashboard.md), in a window | `mpf both` plus `mpf monitor` |
| `vuk me --from [ADDRESS]` | **works** | The dashboard [watching a machine](dashboard.md#watching-a-machine) that's running, over ssh: its switches, coils, lights, modes and displays, live. It changes nothing on the machine. | `mpf monitor` on a machine |
| `vuk you` | **works** | Runs the specs with pytest, always in the test environment, and measures coverage (`--no-cov` turns it off). The whole suite fails under [a coverage floor](../testing/index.md#a-coverage-floor) (`fail_under`), if you give one. The whole suite [runs on every core](../testing/index.md#every-core). In a machine folder it covers `modes/`; in vukery itself, the `vukery/` package. Extra arguments go to pytest (`vuk you -k scoring`). It keeps each spec's history in `tests/log/`, and finds the pick a [flaky spec](../testing/index.md#flaky-specs) fails on; `--entirely` looks for every spec that can fail by chance. | `mpf test` |
| `vuk us` | **works** | Runs the game and a full-screen media controller per display, on the development platform or on real hardware (`VUK_ENV=production`). On the development platform you can also type a switch name in the terminal to tap it. | `mpf`, `mpf game`, `mpf both` |
| `vuk up` | **works** on Linux | Sets a desktop Linux machine up to run the game as a systemd service, and starts it: `vuk us` in production, from boot, started again if it stops (see [Running a machine](../running/index.md#from-boot-vuk-up)). `--print` shows the files instead. On [vukery-os](../running/vukery-os.md), which runs the game itself, it says so and does nothing | |
| `vuk down` | **works** on Linux | Takes away the service, and all `vuk up` set up | |
| `vuk on` | **works** on Linux | Starts the game's service, `vuk up`'s or vukery-os's; if the game is running, restarts just the game, as RESTART in maintenance does ([how](../running/index.md#starting-restarting-and-stopping-vuk-on-and-vuk-off)). `--status` says whether it's running | |
| `vuk off` | **works** on Linux | Stops the game's service (it starts again at boot, or with `vuk on`) | |
| `vuk update` | **works** | Brings a game from git up to its newest release (or `main`'s tip, with no releases yet), as the maintenance menu's [UPDATE](../modes/built-in/maintenance.md#update) does, then vukery-os on a machine that runs it (for the next power-on). Restart the game to run it. | |
| `vuk in CODE` | **works** | Sends the game (and your SSH keys) to a machine that [vukery-os](../running/vukery-os.md) is installing: type the code its screen shows. It checks the machine's key against the code, then copies over SSH and brings back the machine's deploy key. `vuk in CODE ADDRESS` if `vukery-installer.local` isn't found. | |
| `vuk over` | **works** | Pulls a game the machine recorded and plays it again here, on virtual time, with its log: see [Replaying a game](over.md). `--list` lists them; `--logs` also pulls the machine's log for the game. | |
| `vuk playground` | **works**, with vukery-pg installed | Opens the table's design in [vukery-pg](playground.md), an editor in 3D, a package of its own: drawing and shaping the parts, placing the flippers, ball start and drain, playing a ball, and saving the design with its maps. Without it, says how to get it. | |
| `vuk out` | **works** | Draws each level's map in `assets/table/`, for [balls on the playfield](table.md), from the table's design, `assets/table/design.yaml`: see [Drawing the maps from a design](table.md#drawing-the-maps-from-a-design-vuk-out). | |
| `vuk with` | **works** | A Python prompt in the running game, or `vuk with FILE` to run a script in it: see [below](#vuk-with) | `mpf service` |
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

### `vuk with`

`vuk with` is Python inside the game that's running in this folder (`vuk me` or `vuk us`): a
prompt, or, given a file, a script run there.

```console
$ vuk with
>>> machine.game.player.score
12450
>>> machine.modes["base"].score(1000)
>>> await asyncio.sleep(2)        # let the game play on for two seconds
```

```python
# rehearse.py: vuk with rehearse.py plays this in the running game, as you watch
for _ in range(10):
    machine.set_switch("s_target", 1)
    await asyncio.sleep(0.05)
    machine.set_switch("s_target", 0)
    await asyncio.sleep(0.3)

print(machine.game.player.score)
```

- `machine` is the running machine, and `asyncio` is there too. Each `vuk with` keeps its own
  names.
- Up and down go through what was typed at the prompt, last time too: the game's
  `data/vuk-with-history` keeps its last 1,000 lines.
- `await` works at the top level: while code waits, the game plays on. Code that doesn't wait
  holds the game up while it runs, as the game's own code does.
- What the code prints comes back as it's printed, and at the prompt, an expression's value. An
  error comes back as its traceback; the game carries on. `vuk with FILE` exits with 1 after one.
- The game listens on `data/vuk-with.sock`, which only whoever runs the game can open. It does in
  development and production, never in specs. A socket's path can't be much over 100 characters,
  so a game in a very deep folder says `vuk with` can't connect, and plays on without it.
- `await machine.media.screenshots()` saves every window as a PNG, as it's next drawn, in the
  game's `data/screenshots/` (or a folder it's given), and gives their paths (`Path`s): `vuk me`'s as
  `dashboard.png`, with the displays in it, and each display's own window as `<display>.png`. It
  waits up to 3 seconds for them. It's how a coding agent sees the game it's playing:

  ```python
  # see.py: vuk with see.py, then look at data/screenshots/
  machine.set_switch("s_start", 1)
  await asyncio.sleep(0.1)
  machine.set_switch("s_start", 0)
  await asyncio.sleep(2)
  print(await machine.media.screenshots())
  ```

- It's the game's own code, so it can do anything the game can. Switches can be set from it only
  on the simulated platforms, as from `vuk me`; a coil it pulses on real hardware still keeps to
  its pulse and hold limits.

### Global options

| Option | What it does |
|---|---|
| `-C DIR` | The game folder (default: the current folder) |
| `--version` | Print vukery's version (`vukery <!--version-->0.4.26<!--/version-->`) |

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `-X` (smart virtual), `-x` (virtual), `-P` (production) | `VUK_ENV=development`, `VUK_ENV=test`, `VUK_ENV=production` |
| `-v`, `-V` (verbose logging) | `VUK_LOG=debug`, or per component in the `logging:` config |
| `-a`, `-A` (config cache) | not needed: vukery has no config cache |
| `-b` (no BCP) | not needed: vukery doesn't use BCP |
| `mpf build` | not needed: no production bundle |
| `mpf mc` | not needed: `vuk us` starts a media controller per display, and `vuk me` draws them itself |
