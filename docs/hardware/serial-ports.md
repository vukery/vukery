# Serial ports

!!! note "What works"
    A game can **write** to its own serial ports. Reading what a board sends
    back isn't built: vukery reads it and logs it at `debug` level, then
    drops it.

Some boards in a machine have no vukery platform: a score display board, a
servo controller, a homemade gadget. A game drives one through a **serial
port** of its own. You name the port in the config, and a mode writes bytes
to it. The protocol is up to your code.

## Config

`serial_ports:` names each port, in `config/hardware.yaml`:

```yaml
serial_ports:
  score_displays:
    port: /dev/ttyUSB1    # the device (required)
    baud: 115200          # default: 115200
```

Keep this section in a shared file so every environment knows the port's
name, even the ones that never open it. A machine whose device has a
different path can set `port:` again in `config/environments/production.yaml`.

### Found by its USB ID

A USB board's device name (`/dev/ttyACM0`, `/dev/ttyUSB1`) can change from
one boot to the next, or from one computer to another. Give `port: auto` and
the board's `usb_id` instead, and vukery finds its port as it opens it, with
no udev rule:

```yaml
serial_ports:
  score_displays:
    port: auto
    usb_id: 2341:0043     # vendor:product, in hex: an Arduino Uno
```

`lsusb` shows the ID (`ID 2341:0043 Arduino SA Uno R3`). If no port has it,
the machine won't start, and says the board isn't connected. If two boards
share the ID (two Arduino Unos), vukery can't tell which is which: give each
one its `port:` from `/dev/serial/by-id/`, whose names stay the same.

## Writing to it

A mode gets the port by name and writes bytes to it:

```python
from vukery import Mode, on


class ScoreDisplays(Mode):
    start_on = "reset_complete"
    is_game = False             # always on, in games and out

    @on.event("player_score")
    def show_score(self, value=0):
        self.serial_port("score_displays").write(f"{value}\n".encode())
```

A name that isn't in `serial_ports:` is an error that lists the names that
are.

## When the port really opens

The environment decides, so game code never checks it:

| Environment | The port |
|---|---|
| `test` | Never opens. What's written is kept for specs. |
| `development` | Opens only with `--hardware` (`vuk us --hardware`). Otherwise what's written is kept and logged. |
| `production` | Opens as the machine starts. If it can't, the machine doesn't start, and the error names the port. |

If a port that opened fails while the game runs (say the board is
unplugged), vukery logs the error once and drops anything written after it.
The game plays on without the board.

## Testing it

In specs, the port never opens, and it keeps everything written to it in
`written`, a list of bytes with one entry per write:

```python
def it_shows_the_score(game):
    game.start_game()
    game.switch("s_left_sling")

    port = game.serial_port("score_displays")
    expect(port).to_have_written(b"10\n")
    expect(port).to_have_written(b"10\n", times=1)
    expect(port).not_to_have_written(b"20\n")
```

## Logging

Each port logs under `serial_ports.<name>` (`serial_ports.score_displays`):
the port opening at `info`, and each write, and what the board sends, at
`debug`. See [Logging](../running/logging.md).

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

MPF drives boards like these through a platform of their own (for example,
`mypinballs:` for MyPinballs segment displays) and a config player
(`segment_display_player:`). In vukery, a mode does that job: it writes the
board's commands to a port from `serial_ports:`. The mode is named for what
it does, like `ScoreDisplays`. For segment displays, vukery keeps what each
shows (`segment_displays:`) and posts `segment_display_changed`, so that
mode only has to tell the board: see [Segment
displays](../devices/segment-displays.md#telling-the-board).
