"""A number a mode publishes as it goes from one value to another: a hurry-up's worth counting down,
a bonus counting up. ``Mode.count_from`` starts one."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from vukery.core.modes import Mode


@dataclass(frozen=True)
class Span:
    """From ``start`` to ``end`` over ``seconds``, in ``step``s."""

    start: int
    end: int
    seconds: float
    step: int


class Count:
    """``value`` is what it's at now; it's published as ``{<mode>.<name>}``, with commas, every
    ``every`` seconds."""

    def __init__(self, mode: Mode, name: str, span: Span, every: float) -> None:
        self.mode, self.name = mode, name
        self.start, self.end = span.start, span.end
        self.seconds, self.step = span.seconds, span.step
        self.started_at = mode.machine.clock.now()
        self._timer = f"count:{name}"

        self._publish()
        if span.seconds > 0:
            mode.every(self._timer, every, self._tick)

    def __repr__(self) -> str:
        return f"<Count {self.name}: {self.value:,}>"

    @property
    def is_done(self) -> bool:
        return self.mode.machine.clock.now() - self.started_at >= self.seconds

    @property
    def value(self) -> int:
        if self.is_done:
            return self.end

        gone = (self.mode.machine.clock.now() - self.started_at) / self.seconds
        exact = self.start + (self.end - self.start) * gone
        return int(exact) // self.step * self.step

    def stop(self) -> None:
        """Publish no more (a hurry-up that's run out, blanked)."""
        self.mode.cancel_delay(self._timer)

    def finish(self) -> None:
        """Straight to the end (a hurried bonus)."""
        self.started_at -= self.seconds
        self._tick()

    def _tick(self) -> None:
        self._publish()
        if self.is_done:
            self.mode.cancel_delay(self._timer)

    def _publish(self) -> None:
        self.mode.publish(**{self.name: f"{self.value:,}"})
