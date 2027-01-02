<img src="https://raw.githubusercontent.com/vukery/vukery/main/docs/images/logo.svg" alt="vuk_" width="240">

# Get VUKed!

[![specs](https://github.com/vukery/vukery/actions/workflows/specs.yml/badge.svg)](https://github.com/vukery/vukery/actions/workflows/specs.yml)
[![coverage](https://raw.githubusercontent.com/vukery/vukery/badges/coverage.svg)](https://github.com/vukery/vukery/actions/workflows/specs.yml)
[![types](https://github.com/vukery/vukery/actions/workflows/types.yml/badge.svg)](https://github.com/vukery/vukery/actions/workflows/types.yml)
[![lint](https://github.com/vukery/vukery/actions/workflows/lint.yml/badge.svg)](https://github.com/vukery/vukery/actions/workflows/lint.yml)
[![platforms](https://github.com/vukery/vukery/actions/workflows/platforms.yml/badge.svg)](https://github.com/vukery/vukery/actions/workflows/platforms.yml)
[![version](https://img.shields.io/github/v/tag/vukery/vukery?label=version&sort=semver)](https://github.com/vukery/vukery/blob/main/docs/changelog.md)

An AI-assisted total vukery of a pinball framework with a different mission.

*Pronounced "vuckery."*

<span class="gh-only">[Read the documentation](https://vukery.com)</span>

**A very opinionated pinball framework based on the
[Mission Pinball Framework](https://missionpinball.org) (MPF), built to be
simple, lean and LLM-friendly.**

MPF is the framework behind most homebrew pinball games and it has been this
way for some time (a decade more or less). `vukery` is an opinionated, leaner
departure from MPF: YAML where it makes sense (configs), and plain python for
game logic. A pinball machine should not need to depend on a mainstream video
game engine like Godot (or a UI toolkit like Kivy) for simple a/v IMHO.

This framework will not be the answer for all pinball projects, but if
successful, I hope it will make building simpler pinball games easier with an
emphasis on modular design, unit testing and a conventional deployment plan.

**Who it's for:** developers. People who don't mind writing a little Python
code, and tech-savvy LLM users who build games with an AI assistant. If
you'd rather build a game entirely from configuration, without code, MPF is
a great choice.

> **Status: <!--version-->0.4.24<!--/version-->.** A game engine, scoring, displays, sound and the
> FAST Nano, FAST Retro (on System 11), CobraPin and legacy OPP boards are in, with five
> example games.
> Two real machines play on it: [COMBAT](https://github.com/deathsave/combat)
> and [Grand Prix](https://github.com/deathsave/grand-prix) (see
> [Machines](https://github.com/vukery/vukery/blob/main/docs/reference/machines.md)). See the
> [status page](https://github.com/vukery/vukery/blob/main/docs/reference/status.md), and
> [Versions and upgrades](https://github.com/vukery/vukery/blob/main/docs/reference/versions.md) for what an upgrade can change.

## The opinions

- **Game logic is Python.** YAML describes the machine (hardware, wiring,
  devices, settings) and never contains `if` statements, scenes or shows.
  Shows are `@show` functions in their mode's `shows.py`.
- **Simple.** One way to do things, with names that say what they do.
  There's no `CustomCode`: everything that hooks into the machine is a
  `Mode`.
- **Lean.** Only what real games need. vukery rewrites a lot of MPF and
  copies files from it where useful, but never depends on the `mpf`
  package.
- **LLM-friendly.** Typed APIs, deterministic headless tests, and MPF's
  names, events and test API kept so an LLM can help migrate an MPF game. The
  names vukery changed, and what every MPF section becomes, are in
  [Coming from MPF](https://github.com/vukery/vukery/blob/main/docs/getting-started/coming-from-mpf.md).
  These docs come with vukery (`vuk what docs`), so an agent reads the ones for the version a
  game has.
- **Pinball basics are built in.** Attract, game, ball search, ball saves,
  tilt, bonus, high score, match, replay and a maintenance mode (switch,
  lamp and coil tests, settings, audits).
- **Modular.** One implementation of each part, with clean places to plug
  in your own media controller, hardware platform or mode library.
- **Rails-style conventions.** `assets/` folders, `development` / `test` /
  `production` environments, and a `modes/vukery/` folder for game-specific
  overrides.
- **No Godot, no Kivy, no BCP.** The media controller (scenes, shaders and
  sound) uses pyglet and talks to the engine over a small JSON protocol.

## Hardware

FAST Nano first (it runs [COMBAT](https://github.com/deathsave/combat)),
then [CobraPin](https://github.com/vukery/vukery/blob/main/docs/hardware/cobrapin.md), and
older OPP boards as legacy hardware (they run
[Grand Prix](https://github.com/deathsave/grand-prix)), and FAST's Retro controller on a
Williams System 11 (it runs Swords of Vengeance, a Swords of Fury rebuilt on it).

Every push tests them all, without the machines: the CobraPin and OPP specs
talk to mock boards that answer as Grand Prix's real ones did, in the same
pieces, and the FAST specs to MPF's mock FAST boards.

## The platform

vukery is one of three open projects, each MIT licensed, that together make a
machine:

- **[vukery](https://github.com/vukery/vukery)**: the framework. Write the game
  in Python, play it in a window on your computer with `vuk me`, and spec it on virtual time.
- **[vukery-os](https://github.com/vukery/vukery-os)**: a USB installer for the
  cabinet PC. Debian with only what a game needs, booting straight into the game,
  with updates that roll back if they don't boot. It runs both machines. See
  [Running a machine: vukery-os](https://github.com/vukery/vukery/blob/main/docs/running/vukery-os.md).
- **[vukery-hw](https://github.com/vukery/vukery-hw)**: low-cost controller
  boards, an ESP32-S3 node and small boards on patch cables. Designed, and not
  built yet: nothing there should go into a machine until it's been tested.

## Docs

The docs are at [vukery.com](https://vukery.com), built from the `docs/`
folder.

## Contributing

Issues are welcome, and read: bug reports, questions and ideas, especially
from people moving an MPF game over. Good ideas get built. vukery is an
AI-driven project, so changes come in through the way it's built, rather than
as pull requests. Want it different? **vuk yourself**: fork it, it's MIT
licensed. See
[CONTRIBUTING](https://github.com/vukery/vukery/blob/main/CONTRIBUTING.md).

## Credits and license

vukery is based on the [Mission Pinball Framework](https://github.com/missionpinball/mpf)
by the Mission Pinball Framework team and other contributors. MPF is a
wonderful project, and vukery wouldn't exist without it. vukery is just an
opinionated departure from it, not a replacement or a criticism. Code
brought in from MPF keeps its MIT notice and a permalink to its origin;
see [vukery/_mpf/NOTICE](https://github.com/vukery/vukery/blob/main/vukery/_mpf/NOTICE). vukery isn't affiliated with
or endorsed by the MPF project.

MIT licensed. See [LICENSE](https://github.com/vukery/vukery/blob/main/LICENSE).
