# Events

Everything in a game talks through events: a switch goes active, a mode starts, a ball drains,
and whatever cares runs. vukery's events follow MPF's rules, so a game moving over does things in
the same order it did. This page covers those rules and the four kinds of event. The events
vukery posts are listed in the [API reference](../reference/api/events.md).

## Listening

A mode's method runs on an event with `@on.event`, for as long as the mode runs:

```python
from vukery import Mode, on


class Base(Mode):
    @on.event("ball_started")
    def serve(self):
        self.light("l_shoot_again")

    @on.event("multiball_frenzy_ended", "mode_frenzy_stopped")
    def after_frenzy(self, event):           # which one it was
        self.post("frenzy_over")
```

A method gets only the event's arguments it names ([Reacting to things](index.md#reacting-to-things)).
`priority=` is added to the mode's priority.

## Posting

`self.post("name", **arguments)` posts an event; anything can listen to it, in any mode. A
game's own events are named for what happened, in MPF's way: `frenzy_over`,
`jackpot_lit`. [`vuk what smells`](../tools/smells.md) lists events that something listens to
and nothing posts, the usual sign of a typo.

## The order things happen in

The same rules as MPF's:

1. **Posting never runs handlers right away.** The event is queued, and handled once the code
   that posted it is done.
2. **Handlers run highest priority first.** A mode's handlers run at the mode's priority plus
   their own; handlers of the same priority run in the order they were added.
3. **Events posted by a handler go first.** They're handled before the rest of the events
   that were already waiting.
4. **Callbacks run once the queue is empty,** newest first.

So a handler that posts `b` while `a` is being handled sees `b` handled before whatever was
queued after `a`. A spec's `game.post(...)` runs every handler before it returns.

## Four kinds of event

| Kind | Posted with | A handler can |
|---|---|---|
| normal | `self.post(...)`, `machine.events.post(...)` | only run |
| boolean | `machine.events.post_boolean(..., callback=)` | return `False`, which stops the rest, and the callback gets `ev_result=False` |
| relay | `machine.events.post_relay(..., callback=)` | return a dict, which changes the arguments the later handlers and the callback get |
| queue | `machine.events.post_queue(..., callback=)` | hold the event with its `queue` until it lets go; the callback runs after |

vukery posts a few of each kind, where MPF did:

- **boolean:** `request_to_start_game` (return `False` to refuse a start),
  `player_add_request`, `balldevice_balls_available`;
- **relay:** `ball_drain` (return `{"balls": 0}` to say the ball's been saved, as
  [ball saves](../devices/ball-saves.md) do), `balldevice_<name>_ball_enter`;
- **queue:** `game_starting`, `game_ending`, `player_adding`, `player_turn_starting`,
  `player_turn_ending`, `ball_starting`, `ball_ending`, `mode_<name>_starting` and
  `mode_<name>_stopping`, `balldevice_<name>_ball_eject_attempt`, `match_has_match` and
  `match_no_match`.

The API reference's [Events](../reference/api/events.md) page gives each event's kind.

### A relay

```python
@on.event("ball_drain", priority=2000)       # before the ball saves and the game count it
def swallow_drain(self, balls):
    if not self.is_saving:
        return {"balls": balls}
    return {"balls": balls - 1}
```

A relay handler that doesn't change anything returns nothing, or the arguments as they were.

### Queue events

Some events wait for their handlers before going on. A handler that takes `queue` can hold one
with `queue.wait()`, and lets it go on with `queue.clear()`, then or later. This is MPF's
`queue_relay_player`: a store open while a ball is waiting to be served keeps it in the trough
until the store closes:

```python
class Store(Mode):
    start_on = "store_open"
    stop_on = "store_closed"
    held = None

    @on.event("balldevice_bd_trough_ball_eject_attempt")
    def hold_the_ball(self, queue):
        queue.wait()                      # the trough waits, ball and all...
        self.held = queue

    def mode_stop(self):
        if self.held:
            self.held.clear()             # ...until the store closes
```

A held event stays held after the mode's handlers are gone, so the mode that holds it lets it
go as it stops. `queue.is_waiting` says whether it's still held. To post a queue event of your
own (MPF's `queue_event_player`), use `self.machine.events.post_queue(name, callback=...)`: the
callback runs once every handler has let it go. A mode started by a queue event can hold it
until the mode stops with [`will_use_wait_queue`](index.md#settings).

## Blocking

A handler in a mode that returns `BLOCK` stops the handlers of lower-priority modes for the same
event or switch: MPF's `|block`. vukery's own handlers (the game's, the devices') still run.

```python
from vukery import BLOCK, Mode, on


class Wizard(Mode):
    priority = 1000

    @on.switch("s_left_ramp")
    def ramp(self):
        self.score(1_000_000)
        return BLOCK          # the modes under it don't see this ramp
```

For scoring, a [scoring entry](scoring.md)'s `will_block=True` does the same without a handler.

## Testing events

```python
game.post("frenzy_over")                                  # post one, and run what it starts
expect(game).to_have_posted("jackpot_lit")
expect(game).to_have_posted("jackpot_lit", times=2)
expect(game.last_posted("grand_prix_leader_bonus")["value"]).to_equal(20000)
```

More in [Writing specs](../testing/writing-specs.md).

## Coming from MPF

What every MPF section becomes, and the names vukery changed, are in
[Coming from MPF](../getting-started/coming-from-mpf.md).

| MPF | vukery |
|---|---|
| `event_player: a: b` | `@on.event("a")` and `self.post("b")` |
| `event_player` with a delay (`b\|2s`) | `self.delay("b", 2, lambda: self.post("b"))` |
| conditional events (`ball_started{current_player.ball==1}`) | an `if` in the handler: `if self.player.ball == 1:` |
| `queue_event_player` | `self.machine.events.post_queue(..., callback=)` |
| `queue_relay_player` | a handler that takes `queue`, [holding it](#queue-events) |
| `\|block` on a handler | `return BLOCK` |
| `priority` on a handler (`ball_started.2`) | `@on.event("ball_started", priority=2)` |
| `self.machine.events.add_handler(...)` in custom code | `@on.event(...)` on a mode's method |
