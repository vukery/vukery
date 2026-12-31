# Segment displays

!!! note "What works"
    Segment displays are built and tested on [Grand
    Prix](https://github.com/deathsave/grand-prix)'s four MyPinballs score
    displays: the text stack, modes' texts, flashing, and `vuk me` drawing
    them. vukery drives no segment display board itself: a game's own mode
    tells its board, on one of its [serial ports](../hardware/serial-ports.md).

Segment displays use MPF's `segment_displays:` section, usually in
`config/media.yaml`:

```yaml
segment_displays:
  display1:
    number: 1     # what its board calls it
  display2:
    number: 2
    size: 6       # six digits
    default_color: blue
```

## Settings

| Setting | Notes |
|---|---|
| `number` | What its board calls it, for the mode that tells the board. Default: none. |
| `size` | How many digits. Default `7`. |
| `default_color` | What its digits glow in `vuk me`: hex (`"2e8bff"`), `(red, green, blue)` or a color name, as [lights](lights.md#colors-and-fades) take. Default `ff6028`, orange-red. A board's own color is up to the board. |

## Showing text from a mode

```python
self.segment_display("display1", "1986")
self.segment_display("display1", self.player.score, is_flashing=True)
self.segment_display(["display1", "display2"], "6666666")   # several at once
self.segment_display("display1", "")                        # blank, over what's under it
self.segment_display("display1", None)                      # given back: what's under it shows
```

Text is digits and spaces, against the right: `"50"` on a seven-digit
display is `"     50"`, and a longer one loses its first digits.

It's shown at the mode's priority (plus `priority=`), and **given back when
the mode stops**, as [lights](lights.md#lighting-one-from-a-mode) are. So
two modes can show on the same display: the higher one shows, and when it's
over the other's is still there.

## The text stack

Each display keeps a stack of texts, as MPF's do: every text has a priority
and a key, and the highest priority shows (the latest, on a tie). A mode
that's always running, like a game's score displays, can keep several on a
display with its own keys:

```python
display = self.machine.segment_displays["display1"]
display.add_text(str(score), key="score")
display.add_text(str(rolling), priority=1, key="roll", is_flashing=False)
display.remove_text("roll")                                 # the score again
```

`display.text` is what it shows (`""` when blank), `display.flashing`
whether it's flashing, and `display.digits` its text against the right, one
character a digit.

## Telling the board

When what a display shows changes, it posts **`segment_display_changed`**
with `display` (its name), `number`, `text` and `flashing`. Nothing is
posted while what shows stays the same, so the board only hears what's new:

```python
class ScoreDisplays(Mode):
    is_game = False
    start_on = "reset_complete"

    @on.event("segment_display_changed")
    def tell_the_board(self, number, text, flashing):
        command = "2" if flashing else "1"
        self.serial_port("score_displays").write(f"{command}:{number}:{text}\n".encode())
```

## In `vuk me`

[Drag a segment display](../tools/dashboard.md#placing-switches-and-lights)
from the list into the backbox, where it is on your machine. It's drawn as
seven-segment digits, glowing in its `default_color`, that blink while it's
flashing. Unlit segments show faintly, as on the glass.

## Specs

```python
expect(game.segment_displays("display1")).to_show("1986")
expect(game.segment_displays("display1")).to_show("50", is_flashing=True)
expect(game.segment_displays("display2")).to_show("")     # blank
```

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `segment_displays:` with `number`, `size` and `default_color` | the same (`default_color` is one color, for `vuk me`) |
| `segment_display_player:` | `self.segment_display(...)` in a mode |
| `action: add` with `priority` and `key` | `self.segment_display(...)`, or `add_text(text, priority, key)` |
| `action: remove` | `self.segment_display(..., None)`, `remove_text(key)` (MPF's `remove_text_by_key`), or the mode stopping |
| `flashing: all` | `is_flashing=True` |
| a platform for the board (`mypinballs:`) | a mode that handles `segment_display_changed` and writes to a [serial port](../hardware/serial-ports.md) |
| MPF's segment display emulator in MPF-MC | `vuk me`, in the backbox |

Not here yet: colors per text or per digit, transitions, `flash_mask`, and
dots and commas.
