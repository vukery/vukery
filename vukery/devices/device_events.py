"""Devices doing something on events, each with an optional delay (MPF's ``event: 1s``)."""

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from vukery.core.events import Handler

if TYPE_CHECKING:
    from vukery.core.machine import Machine


def on_events(machine: Machine, events: tuple[tuple[str, float], ...], action: Callable[[], Any],
              priority: int = 1) -> list[Handler]:
    """Call ``action()`` on each event, after its delay (0: at once)."""
    def handler(delay: float) -> Callable[..., None]:
        def run(**_: Any) -> None:
            if delay > 0:
                machine.clock.call_later(delay, action)
            else:
                action()
        return run
    return [
        machine.events.add_handler(event, handler(delay), priority=priority)
        for event, delay in events
    ]
