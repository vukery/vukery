# Ball devices

!!! note "What works"
    MPF's ball devices: troughs, plunger lanes, kickers, VUKs and locks.
    Counting by ball switches (with MPF's count delays and a jam switch) or
    by an entrance switch, eject confirmation, retries, jam and retry
    pulses, giving up, missing balls, unexpected balls, chained ejects and
    collecting balls before a game. Specced with MPF's ball device
    scenarios. Hold-coil ejectors, `confirm_eject_type`,
    `player_controlled_eject_event` and playfield transfers aren't
    supported yet.

A ball device is anything that holds balls: the trough, the plunger lane, a
kicker, a lock. They use the `ball_devices:` section, with MPF's settings
and events, so an MPF config carries over:

```yaml
ball_devices:
  bd_trough:
    ball_switches: s_trough_1, s_trough_2
    tags: trough, home, drain
    eject_coil: c_trough_eject
    eject_targets: bd_shooter_lane
    eject_timeouts: 1s
    jam_switch: s_trough_jam
    eject_coil_jam_pulse: 15ms
  bd_shooter_lane:
    ball_switches: s_shooter_lane
    is_mechanical_eject: true        # the player shoots it
    eject_timeouts: 3s
  bd_gun:
    entrance_switch: s_kicker_gun # each time it goes active is a ball
    ball_capacity: 1
    eject_coil: c_kicker_gun
    eject_timeouts: 1s
```

Every setting, with its default, is in the
[configuration reference](../reference/config.md).

## Counting balls

- **`ball_switches`:** a ball per active switch. A switch counts once it's
  been active for `entrance_count_delay`, and stops counting once it's been
  inactive for `exit_count_delay` (500ms each), so a ball rolling over it
  doesn't count. A `jam_switch` counts as a ball too, listed in `ball_switches`
  as well (as MPF has it) or not: it's one ball either way.
- **`entrance_switch` and `ball_capacity`:** for a kicker whose switch the
  ball rolls over on the way in. Each time it goes active is one more ball, and
  an eject is one less. While it has room, it waits for the ball to settle
  (the switch opening, or 2 seconds) before ejecting.

## Balls coming in

A new ball is either **expected**, one another device sent here, which
confirms that device's eject, or **unexpected**, captured from the
playfield (`balldevice_captured_from_playfield`).

Either way, `balldevice_<name>_ball_enter` is posted as a relay with
`unclaimed_balls`. A [ball hold](ball-holds.md) claims balls by lowering it,
and so does the drain for the game (`ball_drain`). Balls nobody claims stay
in a trough, go from a drain to the trough, and are ejected to the
playfield from anything else (`will_auto_fire_on_unexpected_ball: false` lets a
plunger lane wait for the player instead).

## Ejecting

Ejects go one ball at a time, in order:

1. Wait for a ball, and for its count to be steady.
2. Post `balldevice_<name>_ball_eject_attempt` (a queue event: a mode can
   [hold it](../modes/index.md#holding-a-queue-event) to keep the ball), and wait
   for the target to have room.
3. Fire `eject_coil`, and wait up to `eject_timeouts` for the ball to leave.
4. Wait for it to get there: a device counts it, or, for the playfield, a
   playfield switch (tagged `playfield_active`, or an autofire coil's), a
   capture, or `eject_timeouts` passing without the ball coming back.
   `balldevice_<name>_ball_eject_success`.

If the ball doesn't leave, or comes back, that's
`balldevice_<name>_ball_eject_failed` (`retry: true`), and it tries again:

- with `eject_coil_jam_pulse` while the jam switch is active (the first
  three tries);
- with `eject_coil_retry_pulse` from try `retries_before_increasing_pulse`
  on (4);
- until `max_eject_attempts` (0: forever), then
  `balldevice_<name>_broken`.

A ball that never gets to a device within `ball_missing_timeouts` (20s) is
missing (`balldevice_<name>_ball_missing`, `balldevice_ball_missing`), and
counts as on the playfield. A player can shoot a ball out of a plunger lane
before it counts (500ms), so the trough's eject to it is never confirmed. If
a device captures that ball first (a kicker, say), the playfield remembers
it, and when the trough calls it missing it's counted once, not twice.
The device it never got to drops what it was going to do with it: a plunger
lane with an auto kicker that was to launch a ball save's ball doesn't launch
the next ball instead, which the player shoots.

A device tells the one it's ejecting to that a ball is coming before it
fires. If a ball gets there before the device has seen its own ball leave,
that's the ball: a ball that drained into the trough's spot just as the
trough ejected can hide that one left, but not that it reached the plunger
lane. The ball that took its place counts as drained.

**`is_mechanical_eject`** (MPF's `mechanical_eject`) means the player can shoot
the ball out too, as from a plunger lane. A ball served for the player to shoot
(a new ball: `add_ball(player_controlled=True)`) waits for them, as long as that
takes. With an eject coil, every other eject is still the coil's: a ball that
lands in a scoop is kicked out, and a launch asked for without the player
(`add_ball(player_controlled=False)`, a ball save's `is_auto_launch`) goes by
itself. A ball that leaves on its own counts as shot, not lost. A device
without an eject coil always waits for the player. If the
player plunges one of those first, while the lane is still busy with the ball
before it, that counts as its launch, so the next ball keeps its turn.

**Plunges.** A plunger lane posts `ball_plunged` (`device`) as a ball leaves
it, plunged or launched by its coil: a skill shot's start, an engine's rev.
It's a plunge once the lane's switch has stayed open for its
`exit_count_delay` (500ms by default), so a switch that bounces as the ball
settles isn't one: set it shorter (`80ms`) for a quicker `ball_plunged`.
A ball back in the lane, after a plunge, before its eject is confirmed (before it hits a
playfield switch, or within the lane's `eject_timeouts`) was a soft plunge:
`ball_rolled_back` (`device`), as well as MPF's
`balldevice_<name>_ball_eject_failed`. A skill shot gets its full time again
on it.

```python
@on.event("ball_plunged")
def rev(self):
    self.play_sound("rev")
```

**Ejects chain:** asking the plunger lane for a ball when it's empty asks
the trough for one first. From code:

```python
self.machine.ball_devices["bd_lock"].eject()          # one ball, to the playfield
self.machine.ball_devices["bd_lock"].eject_all()
self.machine.playfield.add_ball()                     # from the plunger lane, through the trough
```

`eject_events` does `eject()` on events (one ball, to the playfield), and `eject_all_events`
`eject_all()`.

## The playfield

The playfield counts the balls on it: one more for each confirmed eject to
it, one less for each capture. A ball caught before anything confirmed its
eject (plunged straight into a hole, or drained without touching a switch)
confirms the eject as it's caught, and the count stays where it was. [Ball search](ball-search.md) runs while it
has balls. `playfields: playfield: default_source_device` is the device it
serves balls from; by default, the one that ejects to the playfield on the
trough's way there.

**Clearing the field at startup** (after an update or a power cut): a second
after the machine starts, once the switches have been still long enough to
count, devices holding balls away from home (not tagged `home` or `trough`)
send them on. A plunger lane with an eject coil launches its ball; one without
waits for a player to shoot it. With `machine: balls_installed` set, if the
devices hold fewer balls than that (one is stuck on the playfield, say), a
[ball search](ball-search.md) starts to shake it loose, as it does whenever
attract starts.

A game can't start until every ball is home. If one isn't, devices holding
balls elsewhere send them on, as MPF's `collect_balls`. When a game starts or ends with every ball home, the
playfield has none, whatever it counted, so ball search stops.

**How many balls:** MPF's `machine:` section says how many the machine has.

```yaml
machine:
  balls_installed: 2      # default: as many as the home devices hold
  min_balls: 2            # a game needs at least this many found (default: 1)
```

- **`balls_installed`:** "every ball" means this many, less any a
  [ball search](ball-search.md) gave up on, so a trough with room for three
  can run two. With it set, the machine looks for missing balls at startup
  and whenever attract starts: if the devices hold fewer, a ball search starts.
- **`min_balls`:** with fewer balls found than this (in any device), a game
  doesn't start and a ball search starts instead. That keeps a machine
  missing balls from starting games it can't play.

The same section takes vukery's `name:`, the game's name in the logs and
recordings: see [Logging](../running/logging.md#where-logs-go).

## Simulated balls

On the `development` and `test` platforms, an eject moves the ball, as MPF's
smart_virtual platform does: it leaves the device's switch and lands in its
target device (over the entrance switch, for a kicker). A ball ejected to
the playfield is just gone.

## Events

MPF's, each naming its target, source and device:

| Event | |
|---|---|
| `balldevice_<name>_ball_enter` | balls came in (a relay: `new_balls`, `unclaimed_balls`, `device`) |
| `balldevice_<name>_ball_entered` | after it, once they're counted |
| `balldevice_captured_from_playfield` | an unexpected ball, from the playfield |
| `balldevice_<name>_ball_eject_attempt` | an eject is about to fire (a queue event) |
| `balldevice_<name>_ejecting_ball` | the eject coil fired |
| `balldevice_<name>_ball_eject_success` | the ball got where it was going |
| `balldevice_<name>_ball_eject_failed` | it didn't (`retry`, `num_attempts`) |
| `balldevice_<name>_broken` | it gave up trying |
| `balldevice_<name>_ball_missing`, `balldevice_ball_missing` | a ball it had is gone |
| `balldevice_balls_available` | a device has a ball for a device waiting for one |
| `playfield_ball_count_change` | the playfield's count changed (`balls`, `change`) |
| `playfield_active` | a playfield switch shows a ball is loose while none was counted: the ball served has arrived (MPF's event) |
| `unexpected_ball_on_playfield` | the same, when no ball was on its way to the playfield (MPF's event) |

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

- Settings and events keep MPF's names. Event arguments name devices
  (`target: bd_shooter_lane`) rather than passing objects.
- A ball that comes back during an eject to the playfield is retried at
  once, rather than when `eject_timeouts` runs out.
- `eject_coil_enable_time` is left out: a longer `default_pulse_ms` on the eject coil ejects
  as hard, and the error that refuses it says so.
- Not yet: `hold_coil` ejectors, `confirm_eject_type`, `player_controlled_eject_event`, `captures_from`,
  `target_on_unexpected_ball`, `request_ball_events`,
  `entrance_events`, `entrance_switch_full_timeout`, `ball_capacity` with
  `ball_switches`.
- `machine: balls_installed` is the number of balls, not a count of the
  balls seen since power-on. Not yet: `game: allow_start_with_loose_balls`
  and `allow_start_with_ball_in_drain`.
