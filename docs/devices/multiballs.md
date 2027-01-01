# Multiballs

!!! note "What works"
    MPF's `multiballs:` device: ball counts (total or add), balls from ball
    locks first, shoot again with hurry-up and grace period, and the end.
    [Add-a-ball](#add-a-ball) too. Specced with MPF's multiball scenarios. The
    restart grace period, `replace_balls_in_play` and `source_playfield` aren't
    supported yet.

A multiball puts more balls in play.

## On a mode

Most belong to a mode, so declare it there:

```python
from vukery import Mode, Multiball


class Grooveline(Mode):
    start_on = "grooveline_lit"

    multiball = Multiball(balls=2, shoot_again=10)
```

It starts as the mode does, and stops giving balls back as it stops; `will_start_with_mode=False` leaves
that to the mode: it's enabled before `mode_start`, so `self.multiball.start()` works there, or
any time after while the mode runs. `shoot_again=-1` gives every ball back until it's stopped
(MPF's `-1`), the mode ending, say. **When it ends, so does the mode,** unless `will_stop_mode=False`: a mode that
goes on with one ball (a wizard mode's last stage, say) says so. It's named after the mode (give a second one a `name=`),
and it's the device itself: `self.multiball.stop()`.
A mode started on `ball_starting` can start one there: the ball being served counts already,
so `balls=2` with `will_add=True` puts 3 in play, and `balls=2` alone 2.
Times are in seconds.

## Add-a-ball

While it's running, a multiball can take more balls:

```python
from vukery import AddABall, Mode, Multiball


class Grooveline(Mode):
    start_on = "grooveline_lit"

    multiball = Multiball(
        balls=2,
        add_a_ball=AddABall(on="s_ramp_made_active", balls=1, shoot_again=5),
    )
```

- **`on`:** the events that add one (default: none). From code, `self.multiball.add_a_ball()`,
  or `add_a_ball(2)`.
- **`balls`:** how many each time (1).
- **`shoot_again`** (5), **`hurry_up_time`** and **`grace_period`** (0): if its own shoot again
  is over, drained balls come back again for this long. While it's still on, it simply goes on.
- Before it starts, and after it ends, nothing's added. `start_or_add_a_ball()` starts it, or adds a
  ball if it's running.

It posts `multiball_<name>_ball_added` (`balls`: in play now), for a callout, and
`ball_save_<name>_add_a_ball_timer_start` when its shoot again starts again.

## Locks

A multiball lock (MPF's `multiball_locks:`) is a [ball hold](ball-holds.md)
that counts each player's balls locked, declared on a mode as one is:

```python
from vukery import Mode, Multiball, MultiballLock


class Jailbreak(Mode):
    start_on = "jailbreak_lit"

    lock = MultiballLock("bd_jail", balls=2, reset_on="mode_jailbreak_started")
    multiball = Multiball(balls=3, ball_locks="bd_jail", will_start_with_mode=False)
```

- **Locking:** while it's enabled, a ball landing in its devices is held and counts toward the
  player's lock, `player.<name>_locked`. Each one is replaced with another to play on, from the
  trough. A lock that can hold every ball in the machine (three balls, a lock of three) can't
  replace the last: it's still the ball in play, and the multiball lets it go with the others.
- **Full:** once the player has `balls` locked, it holds no more for them, and
  `enable()` does nothing.
- **Between balls:** in a game of one, the next ball is the player's own, so the balls stay
  locked until the game's last ball ends. With more players, the hold lets its balls go as each
  ball ends, as a ball hold does, and the player's balls are still counted: on their next ball,
  the multiball takes what it's missing from the trough. `will_keep_balls=False` lets them go
  each ball, whoever's playing.
- **The multiball** takes the balls it holds first: give it the lock's devices as `ball_locks`.
- **Starting over:** `reset_on`'s events, or `self.lock.reset_count()`.
- **Shared by every player:** `locked_ball_counting_strategy="physical_only"` (MPF's) counts
  the balls the lock holds, whoever locked them, and keeps them from ball to ball until the
  game ends. The next player finds them there, a ball they lock adds to them, and their
  multiball takes them all. There's no player variable; `self.lock.locked` is the count.

| Setting | Default | |
|---|---|---|
| `lock_devices` | (required) | ball devices, or one |
| `balls` | `1` | the player's lock is full at this many |
| `reset_on` | | events that start the player's count over |
| `will_start_with_mode` | `true` | `false`: the mode enables it (`self.lock.enable()`) when it's lit |
| `will_keep_balls` | `true` | in a game of one, keep the balls from ball to ball; `false`: let them go as each ball ends |
| `locked_ball_counting_strategy` | `"virtual_only"` | each player's count; `"physical_only"`: what it holds, every player's |
| `name` | the mode's | its events and player variable |

Events (MPF's): `multiball_lock_<name>_locked_ball` (`balls_locked`, the player's) and
`multiball_lock_<name>_full` (`balls`), with its ball hold's
(`ball_hold_<name>_held_ball`…). `self.lock.locked` and `self.lock.is_lock_full()`
read it.

## In the config

[COMBAT](https://github.com/deathsave/combat)'s starts when its multiball
mode does:

```yaml
multiballs:
  multi_bombs:
    balls: 2
    shoot_again: 0              # no shoot again in COMBAT
    start_events: mode_multiball_started
```

From code:

```python
multiball = self.machine.multiballs["multi_bombs"]
multiball.start()
multiball.disable()       # it can't start (enable() again)
multiball.reset()         # off, and one still going is over for this ball
```

## How it works

- **Starting**, while it's enabled: up to `balls` balls in all, or `balls`
  more with `will_add`.
  They come from its `ball_locks` devices first, then from the trough. If the
  trough doesn't have enough, [ball holds](ball-holds.md) let go of theirs, so
  a multiball never waits for a ball the machine doesn't have.
- **Shoot again:** for `shoot_again` (10s by default; `0`: not at all), a
  ball that drains is given back, with `hurry_up_time` and `grace_period`
  as a [ball save](ball-saves.md)'s. `stop_events` end it early.
- **The end:** after shoot again, each drain is a ball lost, and the
  multiball ends when one ball is left, or with the player's ball, however
  that ended.
- **On and off:** enabled on `ball_started` and disabled on
  `ball_will_end`, unless `enable_events` and `disable_events` say
  otherwise.

## Settings

| Setting | Default | |
|---|---|---|
| `balls` | (required) | at least 2, or 1 with `will_add` |
| `will_add` | `false` | `true`: `balls` more than are in play, instead of that many in all |
| `ball_locks` | | ball devices to take balls from first (through a lock that holds them) |
| `shoot_again` | `10s` | `0`: not at all; `-1`: until it's stopped |
| `hurry_up_time` | `0` | before shoot again ends |
| `grace_period` | `0` | after it ends |
| `start_events` | | |
| `stop_events` | | end shoot again now |
| `enable_events` | `ball_started` | |
| `disable_events` | `ball_will_end` | |
| `reset_events` | `machine_reset_phase_3, ball_starting` | |
| `add_a_ball_events` | | a ball more, while it's running |
| `start_or_add_a_ball_events` | | start it, or a ball more if it's running |
| `balls_added` | `1` | each add-a-ball (vukery's) |
| `add_a_ball_shoot_again` | `5s` | drained balls back again, if shoot again was over |
| `add_a_ball_hurry_up_time`, `add_a_ball_grace_period` | `0` | as `hurry_up_time` and `grace_period` |

## Events

| Event | |
|---|---|
| `multiball_<name>_started` | it's started (`balls`: how many it added) |
| `multiball_<name>_shoot_again` | a ball that drained during shoot again is put back (`balls`) |
| `multiball_<name>_hurry_up` | shoot again is nearly over (`hurry_up_time` before its end) |
| `multiball_<name>_grace_period` | shoot again is over, but a drain within `grace_period` still comes back |
| `multiball_<name>_shoot_again_ended` | shoot again, and its grace period, are over |
| `multiball_<name>_ball_lost` | a ball drained once shoot again was over |
| `multiball_<name>_ended` | one ball is left |
| `multiball_<name>_ball_added` | add-a-ball put one in (`balls`: in play now); vukery's |
| `ball_save_<name>_timer_start`, `ball_save_<name>_add_a_ball_timer_start` | its ball save's clock starts (as MPF's) |

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

As with [ball holds](ball-holds.md#coming-from-mpf), vukery's config is the
machine's: name the mode's events where MPF relied on the mode running.

| MPF | vukery | Why |
|---|---|---|
| the mode's `stop_events: multiball_<name>_ended` | (nothing: a mode's multiball stops it as it ends) | every multiball mode said it; `will_stop_mode=False` for one that goes on |
| `add_a_ball_events`, `add_a_ball_shoot_again`… on a mode's multiball | `AddABall(on=…, shoot_again=…)` | one setting on `Multiball` for what only add-a-ball uses |
| one ball each add-a-ball | `balls_added` (`AddABall(balls=…)`) | a game that adds two at once says so |
| (nothing when a ball's added) | `multiball_<name>_ball_added` | something for a callout to wait for |

### Locks

A `MultiballLock` is MPF's `multiball_locks:` device, with these differences:

| MPF | vukery | Why |
|---|---|---|
| `multiball_locks:` in a mode's config | `MultiballLock(...)` on the mode, in Python | MPF's locks are only ever in a mode's config, and a mode here is its class: a lock is part of a rule, and runs with its mode, as a ball hold does |
| `balls_to_lock` (required) | `balls` (default 1) | a name doesn't repeat its place; most locks hold one |
| `enable_events`, `disable_events` | on with its mode, or `will_start_with_mode=False` and `self.lock.enable()` | what lights a lock is usually a rule (a chain full, no multiball running), better said in code than as a list of events |
| `reset_count_for_current_player_events` | `reset_on` | shorter; it's always the current player's |
| `reset_all_counts_events` | (none) | not needed yet: every game so far starts its players' counts over one at a time |
| `balls_to_replace` (`-1`: every one) | every locked ball is replaced | MPF's default; no game here locks a ball without giving another |
| `locked_ball_counting_strategy` (`virtual_only` by default) | the same, `virtual_only` or `physical_only` | MPF's two that games use; `min_virtual_physical` and `no_virtual` haven't been needed |
| `empty_lock_devices_on_ball_end` (`false`) | one player: the balls stay locked until the game's last ball ends. More: the lock lets them go as each ball ends. `will_keep_balls=False`: each ball, always | alone, the next ball is the player's own, so their balls wait in the lock, as MPF's do. With more players, another player's balls never sit in your lock (MPF lets the next player's shot knock one out, and counts it theirs): the holes let go and wait for those balls to drain, and the count stays the player's, so their multiball takes what it's missing from the trough |
| `source_devices`, `source_playfield` | (none) | a replacement comes from the trough, as `playfield.add_ball()` serves any ball |
| `priority` | (none) | a lock claims a ball before the ball device does; two holds on one device haven't come up |
| (none: MPF keeps the count inside the device) | `player.<name>_locked` | as a bank's or a ladder's: a scene, a spec or the game reads it like any player variable |
| `multiball_lock_<name>_locked_ball` (`total_balls_locked`), `_full` (`balls`) | the same events, with `balls_locked` | the events are MPF's; "total" adds nothing, as the count is all the player's locked. The ball hold's own events come too |
| a multiball's `ball_locks` | the same, given the lock's devices | it takes the balls through the lock, so the lock knows they've gone |
