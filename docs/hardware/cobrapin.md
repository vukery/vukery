# CobraPin hardware

!!! note "What works"
    Tested against mock boards, and playing games on a real machine:
    [Grand Prix](https://github.com/deathsave/grand-prix), with four legacy
    boards and a CobraPin. Not every coil and lamp there has been checked
    yet, so try a new machine with the coils' power off first.

vukery runs **CobraPin** boards, and the **older OPP boards** (the Cypress
ones) as legacy hardware, on their own or together in one machine. Its
support is ported from MPF's `opp` platform.

## Config

```yaml
hardware:
  platform: cobrapin

cobrapin:
  ports: auto             # or a device: /dev/ttyACM0
```

With more than one serial port, `chains:` gives each a name, which starts
the numbers of everything on it:

```yaml
cobrapin:
  chains:
    0:
      port: auto
      is_opp: true           # legacy OPP boards
    1: auto               # a CobraPin
```

| Setting | Default | |
|---|---|---|
| `ports` | | The serial port, or `auto`. With `chains:`, it can be left out. |
| `chains` | chain `0` on the one port | A name for each chain of boards, with its port: just the port, or `port:` and `is_opp:` |
| `baud` | `115200` | |
| `poll_hz` | `100` | How many times a second the switches are read, at most |
| `incand_update_hz` | `25` | How many times a second legacy boards' lamps are updated |
| `debug` | `false` | Log every serial message but the light changes (see [below](#light-changes-in-the-log)). The same as `cobrapin: debug` in [logging](../running/logging.md) |

**`auto` finds the board by its USB ID:** legacy boards on a chain with
`is_opp: true`, a CobraPin on one without. There's no need for udev rules that
name the ports. With two boards of the same kind (a CobraPin main board has a
port for each of its processors), `auto` can't tell them apart: give each
chain its link in `/dev/serial/by-id/`. Those always name the same board,
where `/dev/ttyACM0` and `/dev/ttyACM1` can change places from one boot to
the next.

## Legacy OPP boards: `is_opp: true`

Boards with firmware older than 2.1.0.0, such as the original Cypress ones,
run as legacy hardware. vukery asks for `is_opp: true` on their chain, so the
config says what's there, and stops at startup if it's missing. They're the
same to the game, except that:

- lamps are only on or off: any brightness is on, and a fade to off stays on
  until it ends;
- a coil always pulses at full power (`default_pulse_power` needs firmware
  2.3.0.5).

The oldest firmware vukery runs is 0.2.0.0. Every board on a chain needs the
same version.

On Linux, the kernel's `cytherm` driver (a USB thermometer) claims the same
USB ID as the Cypress boards, and then they have no serial port: the game stops
with "found no legacy OPP board". [vukery-os](../running/vukery-os.md) keeps it
away from them from the first moment of boot (0.0.8 and later: before, it could
still take them as the machine started). On another Linux,
[`vuk up`](../running/index.md#from-boot-vuk-up) does (it counts from the next
boot). Without either:

```console
echo "blacklist cytherm" | sudo tee /etc/modprobe.d/blacklist-cytherm.conf
```

## Numbers

A number is **chain-board-number**. Boards count from 0 along the chain:

```yaml
switches:
  s_trough1:
    number: 1-0-24        # chain 1, board 0, input 24
coils:
  c_trough_eject:
    number: 1-0-4         # chain 1, board 0, coil 4
lights:
  l_shoot_again:
    number: 1-0-0         # the first LED
  l_bonus_1:
    number: 0-2-8         # a lamp
    subtype: incand
```

With one chain, the chain can be left out (`0-24`), and so can board 0
(`24`).

| | Numbers on a board |
|---|---|
| Inputs | 0 to 31, 8 per wing |
| Coils | 0 to 15, 4 per wing (8 on an eight-coil wing, from 8 × the wing's place) |
| Lamps (`subtype: incand`) | 0 to 31, 8 per wing |
| LEDs | from 0 along the strip |

vukery reads what each board has at startup, and refuses a number that isn't
there. The message lists the ones that are.

## Coils and rules

`platform_settings: recycle_factor` (1 to 7, default 2) is how long a coil
rests after a pulse fired by a rule, in pulses.

In a hardware rule (a flipper, a slingshot, a pop bumper) the board fires the
coil by itself:

- the switch and the coil have to be on the same board;
- an NC switch can't fire a coil;
- an EOS switch can't end a pulse, so flippers need `will_use_eos: false`.

**The boards don't confirm what they're told,** and one that gets a garbled
message (a coil firing nearby can do it) drops it. So vukery says which
switches fire which coils again every second. A flipper whose rule got lost
works again within that second. Every light's color is said again each second
too, so a lost message can't leave one wrong for the rest of a game. If a light
still shows the wrong color after a second, look at its LED and wiring.

The game can fire a coil that has a rule, too. A coil shouldn't be set up
while it's on, so after a pulse that's not the rule's own, vukery waits for it
to end before the rule comes back. Meanwhile the switch fires that pulse.

The log says when each flipper goes on and off, and warns when a board's
answer is garbled or missing (`cobrapin.<chain>`). Look there first if a
flipper ever goes dead.

### When a flip goes missing

**The boards never say when a rule fires a coil,** so a flipper logs (debug, under
`devices.flipper.<name>`) each press of its button, with what its board was
last told to do with it, and how long it was held:

```text
devices.flipper.left_flipper : Pressed, 640 ms after it was let go; c_flipper1 (0-3-0, legacy OPP 0.3.0.1): input 24 fires it, 32 ms then hold 12/16, can cancel; told 0.42 s ago
devices.flipper.left_flipper : Let go after 182 ms
```

To get these lines for the game you just played, run
[`vuk over --logs`](../tools/over.md) on your computer: it pulls the
machine's log for that game's minutes, next to a replay of the game.

A press it logs that didn't flip the flipper is one the board dropped. vukery
reads the switches 100 times a second, so the times are good to about 10 ms.
How the boards' firmware handles a press (as the OPP firmware's source has it,
legacy boards included) says what to look for:

- **It fires once, on the moment a press settles:** when the input has read
  closed for 16 passes of the board's loop, which is far less than a
  millisecond. It doesn't fire again while the button stays down.
- **It lets go the moment the button reads open, even once,** with no
  debounce. A flipper's pulse can be cut short (`can cancel`) and its hold
  ends the same way.
- So **a button contact that chatters as it closes** can fire the coil, read
  open for a moment and cut the pulse, then settle closed without a new press
  to fire on. The flipper stays down until the button is let go and pressed
  again. A press the log shows held long enough that still didn't flip is most
  likely this: clean or adjust that button's switch.
- `Let go after 4 ms: shorter than its 32 ms pulse` is a press shorter than a
  pulse: a bounce, or a tap too short to flip.
- `Pressed while it's off: nothing fires it`: the press came while its rule
  was off, between balls (`ball_will_end` to `ball_started`) or in
  maintenance.

### Light changes in the log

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
    `debug` either way (`devices.light`).

Timed enables aren't available on these boards. A pulse is 255 ms at most.

## Safety

- **There's no watchdog.** If vukery stops, crashes or is restarted, it turns
  every coil off, as it stops or as it starts again. But if the computer
  itself freezes or loses power while a coil is held on, nothing tells the
  board to let go. Hold coils at the lowest power that works, and fuse them.
- **No rules left over:** the boards keep their rules when vukery stops, so
  it clears every one on every board as it starts, and its own as it stops.
- **Before vukery runs,** a board may fire coils by itself: its saved setup can
  let the input next to a coil fire it. vukery never changes what's saved on
  a board.
- **If the boards go quiet** for 2 seconds, or a port is unplugged, vukery
  stops the machine.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

- `platform: opp` and the `opp:` section become `cobrapin`. The settings in
  it and the switch, coil and light numbers are unchanged.
- Add `is_opp: true` to the chain of any board with firmware older than 2.1.0.0.
- `opp_coils:` settings (`recycle_factor`) are the same, in
  `platform_settings:`.
- Not built: the switch matrix, the lamp matrix, servos, and delayed pulses
  (kickbacks). On legacy boards, `subtype: matrix` means `incand`, as in MPF.
