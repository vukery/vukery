# Getting started

!!! note "What works"
    vukery runs games on its simulated platforms, on the FAST Nano
    ([COMBAT](https://github.com/deathsave/combat)), and on CobraPin and
    older OPP boards ([Grand Prix](https://github.com/deathsave/grand-prix)), and FAST
    Retro on a [System 11](../hardware/system11.md) (Swords of Vengeance). All three have
    played games on their machines. See [Status](../reference/status.md).

## What you need

- **Linux or macOS.** vukery doesn't support Windows, and won't: `vuk` stops
  with a message there. A machine runs Linux; macOS is for working on a game.
- **[uv](https://docs.astral.sh/uv/)**. It installs Python 3.15 for you, so
  your system's Python doesn't matter.
- **FFmpeg**, for video and sound in the media controller
  (`brew install ffmpeg` on macOS, `sudo apt install ffmpeg` on Ubuntu).
- For real hardware: the [FAST](../hardware/fast.md) or
  [CobraPin](../hardware/cobrapin.md) boards connected over USB.

## Install the `vuk` command

The latest version is **<!--version-->0.4.25<!--/version-->** ([what's new](../changelog.md)).

```console
uv tool install "vukery @ git+https://github.com/vukery/vukery"
vuk what
```

That installs the latest from `main`. To install one version and stay on it,
name its tag:

```console
uv tool install "vukery @ git+https://github.com/vukery/vukery@v0.4.25"
```

`vuk what` prints:
- the vukery version, and where it was installed from (git and the commit,
  or a folder);
- the Python and platform versions;
- pyglet's version;
- whether the `ffmpeg` command is there: vukery decodes videos, and every sound
  but `.wav`, with it.

To update, run `uv tool upgrade vukery`. To replace an install from somewhere
else (a local checkout, say), run the install again with `--force`.

## Make a machine: `vuk it`

```console
vuk it my_machine
cd my_machine
vuk me      # play it with the dashboard (the first time, installs its vukery); Esc stops it
vuk you     # run its specs
```

`vuk it` creates a complete, playable machine folder, much like `rails new`:

| Path | What's in it |
|---|---|
| `config/` | the machine, commented: a trough, flippers, slingshots and a target, each section in [its file](writing-a-game.md#which-file-each-section-goes-in) (`machine.yaml`, `switches.yaml`, `coils.yaml`, `playfield.yaml`, `game.yaml`, `keyboard.yaml`) |
| `config/environments/` | `development.yaml` (simulated) and `production.yaml` (where your hardware goes) |
| `modes/base/mode.py` | the base mode, with its scoring table |
| `modes/vukery/` | reserved for overrides of vukery itself |
| `AGENTS.md` | how vukery games are written, for coding agents ([Conventions](conventions.md)), and where they read these docs: the copy that came with the game's vukery (`vuk what docs`), so they match its version; `CLAUDE.md` links to it, for Claude Code |
| `assets/` | `sounds/`, `images/`, `videos/`, `shaders/` and `fonts/` |
| `tests/` | specs for the whole game flow |
| `pyproject.toml` | vukery, pinned to the version that made the machine, and ruff: `uv run ruff check` checks the code's layout (lines of 100 at most) and its imports |

From there, change `config/` to match your machine and add
modes: each folder in `modes/` with a `mode.py` is one, with no config entry.
`vuk it --font NAME` sets every text's font. See [Writing a game](writing-a-game.md), and the
[examples](examples.md) for more to copy.

The folder name is the machine's name: lowercase letters, digits, `-` and
`_`.
Run `vuk it` on its own and it asks for one.
In a folder that already has files (a game moving from MPF: `vuk it .` in it), `vuk it` adds
what isn't there and writes over nothing. A `config/` with YAML in it stays the machine's
config, with no example config, base mode or spec beside it.

## Each machine runs its own vukery

A machine pins its vukery in `pyproject.toml` (and `uv.lock`). Inside its
folder, `vuk` hands off to that one: it runs `uv run vuk …`, which, the first
time, installs the machine's Python and vukery in `.venv/`. So the `vuk` you
installed above runs any machine, at the version it was built for:

```console
vuk me                       # play it on your computer
VUK_ENV=production vuk us    # run it on the machine
vuk you                      # its specs
```

`vuk --version` in the folder prints the machine's version. `uv run vuk …`
does the same thing, and needs no `vuk` installed. To update a machine's
vukery, run `uv sync --upgrade-package vukery` there.

If you use pyenv, plain `python` in the folder will complain that version
3.15 isn't installed. pyenv reads the `.python-version` file that uv uses,
but uv manages this Python, not pyenv. Use `uv run …`, or activate the
environment first (`source .venv/bin/activate`).

## Working on vukery itself

```console
git clone https://github.com/vukery/vukery.git
cd vukery
uv sync
uv run vuk you                  # every spec, with how much of vukery they cover
uv run mkdocs build --strict    # the docs site, into site/
```

`uv sync` installs the right Python, creates `.venv/` and installs vukery,
its development tools and MkDocs. Tests are written as RSpec-style specs
(`describe_…` / `it_…`) and print as a tree:

```text
Fast nano:
  Coils:
    ✓ It pulses
    ✓ It refuses pulse power above one
```
