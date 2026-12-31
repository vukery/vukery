# Rules from parts

vukery has few parts, and they're meant to be combined: a mode's `@on` handlers, its
[player variables](index.md#player-variables), `delay` and `every`, a
[`Bank`, `Ladder` or `Counter`](groups.md), a keyed [show](../media/shows.md). Most of MPF's
logic blocks (state machines, timers, sequence shots, combos, spinners) are a few lines of a
mode built from them, not parts of their own. Every game also has a bit of its own code for what
only it does, and that's expected.

Each recipe below comes from a game that does it for real:
[COMBAT](https://github.com/deathsave/combat),
[Grand Prix](https://github.com/deathsave/grand-prix) or vukery's own
[Comet Chasers](../getting-started/examples.md#examplescomets). A game with something slightly
different borrows the idea and changes the lines.

## State machines

States in a line are a `Ladder` or a `Counter`. States that branch are a player variable, `match`
in the handlers that move it, and a keyed show for each state: see
[State machines](groups.md#state-machines). Comet Chasers' meteors are one: the comet is dark,
lit once the meteors are down, and storming once the scope catches the ball, until Comet Storm is
over ([`modes/meteors/mode.py`](https://github.com/vukery/vukery/blob/main/examples/comets/modes/meteors/mode.py)).

## Timers and hurry-ups

A mode is its own timer: `stop_after` ends it that many seconds after it starts, and
`self.stop(after=...)` sets the clock again, replacing the one on its way. `self.delay` calls
something once, later, and `self.every` again and again; a second `delay` under the same name
replaces the first. A value that counts down (a hurry-up's worth) is
[`self.count_from`](../media/scenes.md#counting), which a scene shows as it goes, and its
`.value` is what to pay. Grand Prix's Under Red, cut down:

```python
from vukery import Mode, on

from .scenes import under_red

WORTH, LEAST, LASTS = 50_000, 5_000, 20


class UnderRed(Mode):
    start_on = "red_flag"
    stop_after = LASTS                    # the timer: the mode ends with it
    scenes = (under_red,)

    def mode_start(self):
        # {under_red.worth}, from 50,000 down to 5,000 over 20 seconds
        self.worth = self.count_from("worth", WORTH, to=LEAST, seconds=LASTS)
        self.show_scene(under_red)
        self.every("remind", 5, lambda: self.play_sound("red_flag_reminder"))

    @on.switch("s_hole_grand")
    def made_it(self):
        self.score(self.worth.value)
        self.stop()
```

### MPF's timer, with its control events

A `timers:` entry that ticks, is started, paused and given more time by events, and
posts its own events, is a small mode of its own: `self.every` is the tick, and
cancelling it is the pause.

```python
from vukery import Mode, on

TICKS, MORE = 30, 10


class Hurry(Mode):
    start_on = "hurry_start"                  # MPF's start_running control event

    def mode_start(self):
        self.left = TICKS
        self.every("tick", 1, self.tick)

    def tick(self):
        self.left -= 1
        self.post("timer_hurry_tick", ticks_remaining=self.left)
        if self.left <= 0:
            self.post("timer_hurry_complete")
            self.stop()

    @on.event("hurry_add")                    # add, as MPF's add control event
    def add(self):
        self.left += MORE

    @on.event("hurry_pause")                  # stop, without ending it
    def pause(self):
        self.cancel_delay("tick")

    @on.event("hurry_resume")
    def resume(self):
        self.every("tick", 1, self.tick)
```

`timer_hurry_tick` and `timer_hurry_complete` are MPF's names, so a scene or a show
already listening for them works. A timer that only ends something is `stop_after`.

## Both flippers held

Both flipper buttons down post `flipper_cancel`, with `side`: the flipper pressed second,
`"left"` or `"right"` (MPF's `triggering_switch`). Held is a delay that letting either go
cancels. Grand Prix's tire change:

```python
    @on.event("flipper_cancel")                   # both flippers down
    def both_down(self):
        self.delay("hold", 1.5, self.change)

    @on.event("sw_left_flipper_inactive", "sw_right_flipper_inactive")
    def let_go(self):
        self.cancel_delay("hold")
```

## Shots in a row

A `Bank` with `is_in_order=True` lights only the next of its shots, and is complete once the last
is lit. For a time limit between them, a delay starts the bank over, and each shot in order
starts the delay again:

```python
from vukery import Bank, Mode, on


class Orbits(Mode):
    start_on = "ball_started"

    orbit = Bank(("s_orbit_left", "s_orbit_top", "s_orbit_right"), "l_orbit", is_in_order=True)
    scoring = {"orbit_complete": 25_000}

    @on.event("orbit_hit")
    def hit(self, lit):
        if lit:                                       # the next one, in order
            self.delay("orbit", 3, self.orbit.reset)
```

## Combos

A shot soon after another is a yes or no that a delay turns back off:

```python
class Combos(Mode):
    start_on = "ball_started"

    def mode_start(self):
        self.is_combo_on = False

    @on.switch("s_left_ramp")
    def left_ramp(self):
        self.is_combo_on = True
        self.delay("combo", 4, self.over)

    @on.switch("s_right_ramp")
    def right_ramp(self):
        if self.is_combo_on:
            self.score(50_000)
            self.post("ramps_combo")
        self.over()

    def over(self):
        self.is_combo_on = False
```

## Spinners

A spin is a switch hit: score it in `scoring`, and count spins toward something with a `Counter`,
which keeps each player's count and posts `<name>_complete`. Grand Prix's spins count by the
player's multiplier, so they keep the count in a player variable and add it up themselves.

```python
from vukery import Counter, Mode, on

from .shows import chimes


class Spins(Mode):
    start_on = "ball_started"

    scoring = {"s_spinner": 100}
    spins = Counter(40)                     # every 40 spins

    @on.switch("s_spinner")
    def spun(self):
        self.spins.advance()

    @on.event("spins_complete")
    def counted(self):
        self.spins.reset()
        self.play_show(chimes)
        self.post("luxury_step")
```

## Chimes and other coils in time

A coil pulses from a show's step, so chimes (or a knocker, or a shaker motor's bursts) are a
`@show` in the mode's `shows.py`. Grand Prix's replay:

```python
from vukery.shows import show, step


@show
def replay_chimes():
    """They roll down, twice, as the callout plays."""
    yield step(0, sounds="replay")
    for _ in range(2):
        yield step(0.12, coils="c_chime3")
        yield step(0.12, coils="c_chime2")
        yield step(0.3, coils="c_chime1")
```

One pulse from code is `self.pulse("c_chime1")`.

## Relays from events

MPF's `digital_outputs:` are just coils turned on and off by events. Keep the
coil and its limits in `coils.yaml` (`can_enable: true` for a coil that holds
on at full power) and put the events in a small mode, as Grand Prix and
[COMBAT](https://github.com/deathsave/combat) do for their relays:

```python
from vukery import Mode, on


class GiRelay(Mode):
    start_on = "game_started"
    stop_on = "game_ended"

    @on.event("game_started", "enable_gi")
    def gi_on(self):
        self.machine.coils["c_gi_relay"].enable()

    @on.event("disable_gi", "service_mode_entered")
    def gi_off(self):
        self.machine.coils["c_gi_relay"].disable()
```

If the physical relay is inverted (energizing it turns GI *off*), swap what the
two handlers do. On a System 11 machine with a FAST Retro controller, more
relay and diverter examples — including inversions and System 11 GI strings —
are on the [System 11 page](../hardware/system11.md#digital-outputs-gi-relays-and-diverters-belong-in-python-modes).

## Gates and diverters

A gate held open is a coil enabled, within its [hold limits](../devices/coils.md#limits-are-enforced),
and a delay that lets it go. Grand Prix's loop gate opens as the ball is plunged and shuts once
the ball is through, or after a few seconds:

```python
class LoopGate(Mode):
    start_on = "ball_started"

    def mode_stop(self):
        self.shut()

    @on.event("ball_plunged")
    def open(self):
        self.machine.coils["c_loop_gate"].enable()
        self.delay("shut", 4, self.shut)

    @on.switch("s_grooveline")                    # the ball is through
    def shut(self):
        self.cancel_delay("shut")
        self.machine.coils["c_loop_gate"].disable()
```

## Achievements and picking by chance

An achievement is a state machine of its own (unlit, lit, started, done), kept for the player.
Choosing the next one with the flippers is a [`Carousel`](carousels.md), as Grand Prix's tips
are; choosing by chance, with weights, is a [`Mystery`](mystery.md). Anything else left to chance
is `self.machine.random` (Python's `random.Random`: `choice`, `randint`), which a spec can
[fix](../testing/writing-specs.md#fixing-what-chance-picks).

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `state_machines:` | a `Ladder` or `Counter` in a line; branching, a player variable, `match` and a keyed show ([State machines](groups.md#state-machines)) |
| `timers:` | `stop_after`, `self.stop(after=)`, `self.delay`, `self.every`, `self.count_from`; with control events, [a small mode](#mpfs-timer-with-its-control-events) |
| `shot_groups:` with `rotate_left_events` | a `Bank` with `rotate_left_on` / `rotate_right_on` ([lane change](groups.md#banks)) |
| `shot_profiles:` with more states than lit and unlit | a `Ladder` on the shot's light, or a [state machine](groups.md#state-machines) |
| `accruals:` (each, in any order) | a `Bank` |
| `counters:` | a `Counter` |
| `combo_switches:` (both flippers) | `flipper_cancel`, a delay, cancelled on either flipper's `_inactive` |
| `sequence_shots:` | `Bank(..., is_in_order=True)`, a delay to start it over |
| `spinners:` | the switch in `scoring`, and a `Counter` |
| `score_queues:`, chimes | a `@show` with `coils=`, or `self.pulse` |
| `digital_outputs:` | a small mode with `@on.event` calling `enable()` and `disable()` ([Relays from events](#relays-from-events)) |
| `diverters:` held by a coil | `enable()`, a delay, `disable()` |
| `achievements:`, `achievement_groups:` | a state machine each; a `Carousel` to pick one |
| `random_event_player:` | `self.machine.random`, or a `Mystery` |
