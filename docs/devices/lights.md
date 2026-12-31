# Lights

!!! note "What works"
    Lights are built and tested on the FAST Nano's RGB port: channel
    numbering, colors (hex, or MPF's color names), fades, RGBW, and MPF's
    priority stack (shows and modes restoring the color underneath).

Lights use the `lights:` section. Numbering matches MPF, so a migrated
config lights up the same LEDs.

```yaml
lights:
  l_shoot_again:
    number: 3-24          # Nano: LED port 3, LED 24 (both counted from 1)
  l_bonus_1:
    previous: l_shoot_again
    type: grb             # this strip's LEDs take green first
  l_insert:
    number: 151           # Nano: LED index 151 (0x97)
  l_rgbw:
    start_channel: 33-0   # first channel: LED 33, channel 0
    type: rgbw
  l_custom:
    channels:             # each color on any channel
      red:
        number: 40-0
      green:
        number: 40-2
      blue:
        number: 40-1
      white:
        number: 41-2
```

## Settings

| Setting | Notes |
|---|---|
| `number` | A light's LED. On a Nano: `port-led` (both counted from 1) or a plain index. |
| `type` | Channel order: `rgb` (default for 3 channels), `grb`, `rgbw`, `w` (default for 1 channel)… |
| `previous` | Continue on the channel right after another light's last one. Needs `type`. |
| `start_channel` | Start at a specific channel (`LED-channel`) and continue in sequence. Needs `type`. |
| `channels` | Name each color's channel yourself. Can't be combined with `number`. |
| `default_on_color` | Color for `on()`. Default `ffffff`. |
| `fade_ms` | Default fade time |
| `is_wired` | `false`: it's [not in the machine yet](switches.md#not-wired-yet). Default `true`. |
| `tags` | Names for the light. Each tag is a [light group](../modes/groups.md#groups) of the lights with it, in config order. Default none. |
| `subtype` | `led` (the default). On [CobraPin](../hardware/cobrapin.md), `incand` is a lamp and `matrix` is a legacy lamp on its own wing. On a [FAST Retro controller](../hardware/system11.md#matrix-lamps-and-gi-strings), `matrix` is a lamp in the lamp matrix and `gi` is a GI string. |

Use one of `number`, `previous`, `start_channel` or `channels`.

## Colors and fades

Colors are 6-digit hex strings (`"ff8800"`), `(red, green, blue)` with
each from 0 to 255, or one of MPF's color names, the web's: `orange`,
`red`, `aqua`, `off`…

```python
light.on()
light.color("112233")
light.color((100, 100, 100), fade_ms=100)
light.off()
```

A fade starts from the light's current color, including partway through
another fade.

## Lighting one from a mode

```python
self.light("l_spinner")                          # on, in its own color
self.light("l_spinner", "orange", fade_ms=200)
self.light(["l_lane_a", "l_lanes"], "red")       # several: lights, or light groups by name
self.light("l_spinner", "off")                   # dark, over anything below
self.light("l_spinner", None)                    # given back: what's below shows again
```

It's lit at the mode's priority (plus `priority=`), and **given back when the
mode stops**. So two modes can light the same light: the higher one shows, and
when it's over the other's is still there.

**Flashing, the first of a group, and lights worked out from the game:**

```python
self.light("l_pit_fuel", "red", flash=0.25)      # on and off, a quarter second each
self.light("l_pit_fuel", "aqua")                 # steady again: lighting it replaces the flash
self.light("l_explosions", "white", first=4)     # the first 4 of the group, in its order; the rest
                                                 #   given back (rest="off": dark)
self.light(on_now, "white", is_exact=True)        # these, and nothing else this mode lit
```

- `flash` is the seconds on, and off. A light lit again (steady, at another
  rate, or `None`) stops flashing. Lit again the same way, it's left alone and
  keeps its beat, so a mode can relight everything on each change:

  ```python
  @on.event("player_level_fuel")
  def show_level(self):
      low = self.player.level_fuel < FULL
      self.light("l_pit_fuel", "red", flash=0.25 if low else None)   # still low: same beat
  ```
- `first` lights a ladder, a count or a chain: `first=self.player.luxury_chain`.
- `is_exact` is for lights worked out from the game: a mode that sets the
  progress inserts from player variables says which are on, and the rest it
  lit go back by themselves.

For anything else that blinks or moves, play a [show](../media/shows.md).

## RGBW lights

For a light with red, green, blue and white channels, the shared part of the
color goes to the white channel and the rest stays on red, green and blue.
`ffffff` turns on only white, and `445566` sets white to `44`, green to `11`
and blue to `22`. This is MPF's default (`duck_rgb`).

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

- `number`, `previous`, `start_channel`, `channels` and `type` work the same.
- `tags` work too: each is a light group, so a show or a mode lights every light
  with the tag by its name.
- MPF's priority stack works the same: the highest priority's color shows, and
  what's under it comes back when it's given back.
- Color correction profiles and gamma aren't supported yet.
