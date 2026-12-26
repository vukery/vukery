"""Multiball locks (MPF: ``multiball_locks:``): a ball hold that counts each player's locked balls.

Declared on a mode, as a ball hold is (``vukery.devices.parts``)::

    class Locks(Mode):
        lock = MultiballLock("bd_lock", balls=2, reset_on="mode_jailbreak_started")

While it's enabled, a ball landing in one of its devices is held, as a ball hold's, and counts
toward the player's lock: ``player.<name>_locked``. Each ball locked is replaced with another to
play on, from the trough (MPF's ``balls_to_replace``). Once the player has ``balls`` locked it's
full, and holds no more for them.

The count is the player's, not the balls': the hold lets its balls go as the ball ends (a ball
hold's ``reset_events``), and the player's are still locked. ``Multiball(ball_locks=...)``, given
the lock's devices, takes the balls it holds first, then the rest from the trough.
``reset_count()``, or ``reset_on``'s events, start the player's count over.

Events (MPF's): ``multiball_lock_<name>_locked_ball`` (``balls_locked``: the player's; MPF's
``total_balls_locked``), and
``multiball_lock_<name>_full`` (``balls``).
"""

from typing import TYPE_CHECKING, Any

from vukery.devices.ball_hold import BallHold, BallHoldConfig
from vukery.devices.device_events import on_events

if TYPE_CHECKING:
    from vukery.core.machine import Machine
    from vukery.devices.ball_device import BallDevice


class MultiballLock(BallHold):
    def __init__(self, config: BallHoldConfig, machine: Machine, reset_on: tuple[str, ...] = ()):
        super().__init__(config, machine)
        self.configure_logging(f"devices.multiball_lock.{self.name}")
        on_events(machine, tuple((event, 0.0) for event in reset_on), self.reset_count)

    def __repr__(self) -> str:
        return f"<MultiballLock {self.name}: {self.locked}/{self.config.balls} locked>"

    @property
    def locked(self) -> int:
        """The player's balls locked: whether or not it still holds them."""
        player = self._player()
        return player.get(self.variable, 0) if player is not None else 0

    @property
    def variable(self) -> str:
        return f"{self.name}_locked"

    def is_lock_full(self) -> bool:
        return self.locked >= self.config.balls

    def enable(self) -> None:
        """Hold balls, unless the player's lock is full already."""
        if not self.is_lock_full():
            super().enable()

    def count_from_none(self) -> None:
        """The player's count is there to read from the start (``player.<name>_locked``)."""
        player = self._player()
        if player is not None and player.get(self.variable) is None:
            player.put(self.variable, 0)

    def reset_count(self) -> None:
        """The player has none locked."""
        player = self._player()
        if player is not None:
            player.put(self.variable, 0)

    def _hold(self, hold_device: BallDevice, unclaimed_balls: int = 0, **_: Any) -> dict[str, Any]:
        room = max(self.config.balls - self.locked, 0)
        offered = min(unclaimed_balls, room)
        held = offered - super()._hold(hold_device, unclaimed_balls=offered)["unclaimed_balls"]
        if held:
            self._lock(held)
        return {"unclaimed_balls": unclaimed_balls - held}

    def _lock(self, balls: int) -> None:
        player = self._player()
        if player is None:
            return
        player.put(self.variable, self.locked + balls)
        self.info_log("Locked %s ball(s): %s locked", balls, self.locked)
        self.machine.playfield.add_ball(balls)          # another to play on
        events = self.machine.events
        events.post(f"multiball_lock_{self.name}_locked_ball", balls_locked=self.locked)
        if self.is_lock_full():
            events.post(f"multiball_lock_{self.name}_full", balls=self.locked)

    def _player(self) -> Any:
        game = self.machine.game
        return game.player if game is not None else None
