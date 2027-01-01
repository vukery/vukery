# Carousels

A carousel shows scenes in turn, each for a while, and goes round again; the flippers turn it
by hand. Between games, it's the high scores and a game's tips; in a game, a status report.
Declared on its mode:

```python
from vukery import Carousel, Mode, on
from vukery.shows import sound

from .scenes import high_scores, tip


class Tips(Mode):
    start_on = "mode_attract_started"
    stop_on = "game_start"
    is_game = False

    carousel = Carousel(
        Carousel.Item(high_scores, seconds=15),
        *(Carousel.Item(tip, value=words) for words in TIPS),
        seconds=10,
        next_on="sw_right_flipper",
        back_on="sw_left_flipper",
        show=sound("whoosh"),
    )

    @on.event("carousel_tips_showing")
    def showing(self, value):
        if value is not None:
            self.publish(words=value)
```

- **Turning:** it shows the first item as its mode starts, then each in turn for its
  `seconds`, and goes round again.
- **By hand:** `next_on` and `back_on` (switches or events) turn it on or back, and the one
  that comes up gets its full time. From code: `self.carousel.next()`, `self.carousel.back()`.
- **Sliding:** each scene comes in from the side it's turned from, the right going on and the
  left going back, pushing out the one before, with `show` (a [show](../media/shows.md):
  `sound("whoosh")`, or lights and a sound together).
- **Items:** a scene, or `Carousel.Item(scene, seconds=..., value=...)`. Several can share a
  scene, each with its own `value`, which the mode publishes as it shows: the tips above are
  one scene with their own words.
- **Sometimes:** `Carousel.Item(last_scores, will_show=lambda mode: "player1_score" in
  mode.machine.variables)` is left out, turning either way, while its function of the mode says
  no: the last game's scores, once there's been a game. If none will, it stays as it is.
- **Jumping:** `self.carousel.show(index)` puts up that item at once: the credits, as a coin
  goes in (`@on.event("credits_added")`, say).
- **A menu:** `seconds=None` keeps each item up until it's turned, and `select_on` (switches
  or events: `flipper_cancel`, the start button) chooses the one showing, posting
  `carousel_<name>_selected` with its `index` and `value`; `self.carousel.select()` from code.
  What happens next is the mode's: start the mission the `value` names, then stop.
- **Later:** `will_start_with_mode=False` waits for `self.carousel.show()` (an animation first,
  then the carousel). Its scenes and delays end with its mode; its scenes needn't be listed in
  the mode's `scenes`.

| Setting | Default | |
|---|---|---|
| items | (required) | scenes, or `Carousel.Item`s, in order |
| `seconds` | `10` | how long each is up, unless its item says; `None`: until it's turned (a menu) |
| `next_on`, `back_on` | | switches or events that turn it |
| `select_on` | | switches or events that choose the one showing |
| `show` | | played as it turns, in place of the one before |
| `will_start_with_mode` | `true` | `false`: it waits for `show()` |
| `name` | the mode's | its events |

Events (vukery's): `carousel_<name>_showing` (`index`, `value`), as each one shows, and
`carousel_<name>_selected` (`index`, `value`), as one is chosen.
`self.carousel.showing` is the item that's up.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

| MPF | vukery | Why |
|---|---|---|
| attract's slides in a show, or a slide_player per event | `Carousel(...)` | a show steps on its own; a carousel can be turned by hand too, and slides each way |
| the `carousel` mode, `carousel_next_item` / `_previous_item` / `_select` | `next_on`, `back_on`, `select_on`, with `seconds=None` | one part, turning on its own or waiting for a choice |
| `carousel_item_selected`, `<mode>_<item>_selected` | `carousel_<name>_selected` (`index`, `value`) | the item's `value` says which |
| `carousel_item_highlighted` (`item`) | `carousel_<name>_showing` (`index`, `value`) | the mode publishes what its scene says |
| a conditional item, `item{condition}` | `Carousel.Item(..., will_show=lambda mode: ...)` | a function of the mode, asked as it turns |
