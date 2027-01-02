# Configuration reference

!!! note "What works"
    Complete for vukery <!--version-->0.4.25<!--/version-->: every setting it takes is on this page. Its specs
    fail when vukery gains a setting this page doesn't show.

Every config setting vukery supports, with its default and its choices, in
one machine: [`examples/reference`](https://github.com/vukery/vukery/tree/main/examples/reference).
The files below are that machine's own config, so this page is always what
vukery really accepts:

- **Complete:** each section keeps its list of settings in vukery's code,
  and the example's specs fail if a setting or a section is missing from
  the files below. A setting vukery doesn't list is refused when the
  machine starts, with its name.
- **Real:** the specs start the machine with this config and play a game;
  the FAST and CobraPin sections are parsed too.

The pages for each part (the [devices](../devices/coils.md),
[FAST](../hardware/fast.md), [CobraPin](../hardware/cobrapin.md), [sound](../media/sound.md),
[logging](../running/logging.md)…) explain how the settings work. Names are
MPF's, so an MPF machine config mostly carries over; sections that hold
game logic in MPF (`variable_player`, `slide_player`…) are Python in vukery,
in a [mode](../modes/index.md).

Each section is in [its conventional file](../getting-started/writing-a-game.md#which-file-each-section-goes-in),
as `vuk it --organize` leaves a machine. All of them are shared by every
environment.

## `config/machine.yaml`

The machine as a whole: its optional modes, balls, maintenance, settings and audits.

```yaml
--8<-- "examples/reference/config/machine.yaml"
```

## `config/switches.yaml`

Switches and switch groups.

```yaml
--8<-- "examples/reference/config/switches.yaml"
```

## `config/lights.yaml`

Lights and light groups.

```yaml
--8<-- "examples/reference/config/lights.yaml"
```

## `config/coils.yaml`

Coils, and the hardware rules that fire them: flippers and autofire coils.

```yaml
--8<-- "examples/reference/config/coils.yaml"
```

## `config/playfield.yaml`

The playfield and what balls go through: ball devices and drop targets.

```yaml
--8<-- "examples/reference/config/playfield.yaml"
```

## `config/game.yaml`

The game: balls, players, ball saves, ball holds and multiballs.

```yaml
--8<-- "examples/reference/config/game.yaml"
```

## `config/media.yaml`

What draws and plays: the media controller, displays, segment displays and the sound system.

```yaml
--8<-- "examples/reference/config/media.yaml"
```

## `config/sounds.yaml`

Sounds and sound pools.

```yaml
--8<-- "examples/reference/config/sounds.yaml"
```

## `config/hardware.yaml`

The game's own [serial ports](../hardware/serial-ports.md). The hardware
platform and its boards are in `environments/production.yaml`, below.

```yaml
--8<-- "examples/reference/config/hardware.yaml"
```

## `config/keyboard.yaml`

Vuk me's keys.

```yaml
--8<-- "examples/reference/config/keyboard.yaml"
```

## `config/environments/production.yaml`

Merged on top when `VUK_ENV=production`: the real machine's hardware
(`fast:`, `cobrapin:`, and the `system11:` A/C relay overlay for a
[System 11 machine](../hardware/system11.md)). `development` and `test`
run on simulated platforms named after them and need no `hardware:` section.

```yaml
--8<-- "examples/reference/config/environments/production.yaml"
```

## `config/dashboard.yaml`

`vuk me`'s layout, which `vuk me` keeps up to date as you drag things around.

```yaml
--8<-- "examples/reference/config/dashboard.yaml"
```
