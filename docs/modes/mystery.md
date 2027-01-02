# Mystery awards

!!! note "What works"
    Built: prizes by chance with weights, the next prize when one can't be given,
    never the same twice in a row (if asked), a spin with vukery's own tick and the
    prizes' scenes in a reel (or the word MYSTERY), or none at all. Later: a fixed order, for competition play.

A mystery gives one of its prizes, by chance. Each prize is what it adds to the
player, its event, and what it plays and shows. It's declared on the mode where
it's awarded, like a [bank or a ladder](groups.md):

```python
# modes/mystery_hole/mode.py
from vukery import Award, Mode, Mystery, Prize, Score, on
from vukery.shows import sound

from .scenes import big_points
from .shows import lock_lit


def no_extra_ball_yet(mode):
    return not mode.player.extra_balls


class MysteryHole(Mode):
    """The mystery hole gives one of these, at random."""

    start_on = "ball_started"

    mystery = Mystery(
        Prize(
            Award(extra_balls=1),
            "mystery_extra_ball",
            show=sound("extra_ball"),
            can_award=no_extra_ball_yet,
        ),
        Prize(Score(50_000), "mystery_big_points", show=sound("big_points"), scene=big_points),
        Prize(None, "mystery_light_lock", show=lock_lit, weight=2),     # its lights and sound
        (5000, "mystery_small_points", sound("ding")),
    )

    @on.switch("s_mystery_hole")
    def collect(self):
        self.mystery.spin()
```

## Prizes

`Prize(award, event, show=None, scene=None, weight=1, can_award=None)`:

| | |
|---|---|
| `award` | what it adds to the player, as in a mode's [`scoring`](scoring.md): points, `Score(...)`, `Award(...)`, a function of the mode, or a tuple of them. `None` adds nothing |
| `event` | posted when it's the prize. Other modes react to it: the lock mode lights the lock on `mystery_light_lock` |
| `show` | plays when it's the prize, as its scene arrives: a [show](../media/shows.md), `sound("ding")` for just a sound |
| `scene` | turns in the reel as it spins, and slides in when it's the prize, staying up for 3 seconds. A scene function needn't be listed in the mode's `scenes` |
| `weight` | its tickets in the draw: a prize with `weight=2` comes up twice as often as one with 1 |
| `can_award` | a function of the mode: when it says no, the prize can't be given (an extra ball when one's lit already), and landing on it gives the next one that can |

A plain tuple is a prize too, in the same order: `(5000, "mystery_small_points", sound("ding"))`.

**The event does the work** for a prize that isn't points: a mode never reaches into
another, so the mode the prize belongs to reacts to its event.

**A prize it can't give passes to the next.** Landing on one, it gives the next prize in
the list that it can, going round to the first after the last. The others keep their own
chances, and the one listed after it gets its tickets too: list them in the order you'd
want them given.

## Spinning

`spin()` spins for 5 seconds, then lands, and nothing's awarded until it has. It spins like
a slot machine's reel, fast at first and slowing to a stop: the prizes' scenes turn past, each
sliding in from the right and pushing out the one before, and it ticks as each arrives in the
middle. They're 0.03 seconds apart at first, a blur, and 1 second apart by the end.

**How it slows** is `slows`:

| `slows` | |
|---|---|
| `"late"` | the default: fast for a couple of seconds, then it brakes |
| `"evenly"` | a little slower each tick, all the way |
| `"early"` | it brakes at once, then crawls to a stop |
| a function | of how far through its spin it is, from 0 to 1, giving how far it has slowed, from 0 (fastest) to 1 (slowest): `slows=lambda done: done ** 2` |

When it lands, the prize's scene slides in and stays up for 3 seconds: MYSTERY, for a prize
with none. The prize is paid, its show plays as its scene arrives, and its
event is posted.
A `spin()` while it's spinning changes nothing.

| `Mystery(...)` | Default | |
|---|---|---|
| `spins_for` | `5.0` | seconds it spins. `0` lands at once, with nothing to spin |
| `show` | `sound("mystery_tick")` | plays on each tick as it spins: by default vukery's own sound, a prize wheel's peg, unless the game has a sound named `mystery_tick`. Any [show](../media/shows.md) instead (a light that blinks with each tick); `None`: quiet |
| `scene` | the prizes' scenes, in a reel | what shows while it spins: the word MYSTERY, in the game's [font](../media/actors.md#fonts), for each prize with no scene, and it's what lands for that prize too. A scene of its own shows instead, and `None` shows nothing |
| `slows` | `"late"` | how it slows, above |
| `is_repeatable` | `True` | `False`: never the same prize twice in a row: landing on the last one gives the next, unless it's the only one it can give |
| `name` | the attribute's | its events |

**Its events:** `<name>_spinning` as it starts spinning, the prize's own event, then
`<name>_awarded` (`prize`: the prize's event). A ball hold in the hole can release on
`<name>_awarded`, so the ball waits for the prize.

**A mystery that decides at once** (`spins_for=0`) is a weighted draw of events, with
their shows and points: Grand Prix's Racing Gods decide the car's fate this way.

## Testing

A spec fixes the prize by its event, as any pick by chance:

```python
def it_lights_the_lock(game):
    game.start_game()
    game.random("mystery_light_lock")
    game.switch("s_mystery_hole")
    game.advance(5.1)
    expect(game.lights("l_lock")).to_be_on()
```

`self.mystery.draw()` is its tickets, a prize for each, and `self.mystery.given_for(prize)` what it
gives when it lands on one.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

MPF has no mystery device: a game builds one from a `random_event_player` and
`show_player`s and `sound_player`s on each of its events. In vukery it's one `Mystery` on
the mode, and its picks are the machine's (`machine.random`), so specs can fix them.
