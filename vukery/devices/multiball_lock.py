"""Multiball locks (MPF: ``multiball_locks:``): a ball hold that counts each player's locked balls.

Declared on a mode, as a ball hold is (``vukery.devices.parts``)::

    class Locks(Mode):
        lock = MultiballLock("bd_lock", balls=2, reset_on="mode_jailbreak_started")

While it's enabled, a ball landing in one of its devices is held, as a ball hold's, and counts
toward the player's lock: ``player.<name>_locked``. Each ball locked is replaced with another to
play on, from the trough (MPF's ``balls_to_replace``). Once the player has ``balls`` locked it's
full, and holds no more for them. A ball locked with none left in the trough to replace it (the
machine's every ball, locked) isn't replaced: it's still the one in play, and a multiball taking
the lock's balls lets it go too.

The count is the player's, not the balls': with more than one player, the hold lets its balls
go as the ball ends (a ball hold's ``reset_events``), and the player's are still locked. With
one, the next ball is theirs too, so it keeps them, until the game's last ball ends
(``will_keep_balls=False``: let them go each ball). ``Multiball(ball_locks=...)``, given
the lock's devices, takes the balls it holds first, then the rest from the trough.
``reset_count()``, or ``reset_on``'s events, start the player's count over.

**Shared by every player** (MPF's ``locked_ball_counting_strategy: physical_only``): the count
is the balls it holds, and it keeps them from ball to ball, whoever's playing, until the game
ends. A ball the next player locks adds to what's there, and their multiball takes them all.

Events (MPF's): ``multiball_lock_<name>_locked_ball`` (``balls_locked``: the player's; MPF's
``total_balls_locked``), and
``multiball_lock_<name>_full`` (``balls``).
"""

import dataclasses
from typing import TYPE_CHECKING, Any

from vukery.devices.ball_hold import BallHold, BallHoldConfig
from vukery.devices.device_events import on_events

if TYPE_CHECKING:
    from vukery.core.machine import Machine
    from vukery.devices.ball_device import BallDevice


BALL_RESETS = frozenset({"ball_starting", "ball_will_end"})     # one player's, kept


class MultiballLock(BallHold):
    """MPF's multiball lock: a ball hold that counts each player's locked balls, and is full at
    ``balls``. On a mode, ``MultiballLock(...)`` is one of these as the mode runs."""
    def __init__(
        self,
        config: BallHoldConfig,
        machine: Machine,
        reset_on: tuple[str, ...] = (),
        will_keep_balls: bool = True,
    ):
        self.will_keep_balls = will_keep_balls
        self._is_between_balls = False
        # balls it holds that the trough had none to replace: still the ones in play
        self.unreplaced = 0
        if will_keep_balls:
            kept = tuple(timed for timed in config.reset_events if timed[0] not in BALL_RESETS)
            config = dataclasses.replace(config, reset_events=kept)
        super().__init__(config, machine)
        self._keep_between_balls()
        self.configure_logging(f"devices.multiball_lock.{self.name}")
        on_events(machine, tuple((event, 0.0) for event in reset_on), self.reset_count)

    def _keep_between_balls(self) -> None:
        if self.will_keep_balls:
            self.machine.events.add_handler("ball_will_end", self._ball_will_end)
            self.machine.events.add_handler("ball_starting", self._ball_starting)

    def is_keeping(self) -> bool:
        """It keeps its balls as the ball ends: one player, whose next ball it is."""
        game = self.machine.game
        player = game.player if game is not None else None
        if not (self.will_keep_balls and self._is_between_balls and game and player):
            return False
        is_last = player.ball >= game.balls_per_game and not player.extra_balls
        return len(game.players) == 1 and not (is_last or game.is_slam_tilted or game.is_ending)

    def _ball_will_end(self, **_: Any) -> None:
        self._is_between_balls = True
        if not self.is_keeping():
            self.reset()

    def _ball_starting(self, **_: Any) -> None:
        self._is_between_balls = False
        game = self.machine.game
        if game is None or len(game.players) != 1:
            self.reset()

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
        """The current player has locked all the balls it takes."""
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
        self._replace(balls)
        events = self.machine.events
        events.post(f"multiball_lock_{self.name}_locked_ball", balls_locked=self.locked)
        if self.is_lock_full():
            events.post(f"multiball_lock_{self.name}_full", balls=self.locked)

    def _replace(self, balls: int) -> None:
        """Another to play on for each, from what the trough has: none, once every ball is
        locked, and that one's still the ball in play."""
        trough = self.machine.trough()
        replaced = min(balls, trough.available if trough is not None else 0)
        self.unreplaced += balls - replaced
        if replaced:
            self.machine.playfield.add_ball(replaced)

    def _player(self) -> Any:
        game = self.machine.game
        return game.player if game is not None else None


class SharedLock(MultiballLock):
    """A lock every player shares (MPF's ``physical_only``): what it holds is everyone's, kept
    from ball to ball until the game ends."""

    def __init__(
        self,
        config: BallHoldConfig,
        machine: Machine,
        reset_on: tuple[str, ...] = (),
        will_keep_balls: bool = True,
    ):
        super().__init__(config, machine, reset_on, will_keep_balls=True)   # always, shared
        del will_keep_balls

    @property
    def locked(self) -> int:
        """The balls it holds, whoever locked them."""
        return self.balls_held

    def is_keeping(self) -> bool:
        """It keeps its balls as each ball ends, but the game's last."""
        game = self.machine.game
        if not (self._is_between_balls and game and game.player):
            return False
        return not (_is_last_ball(game) or game.is_slam_tilted or game.is_ending)

    def _ball_starting(self, **_: Any) -> None:
        self._is_between_balls = False

    def count_from_none(self) -> None:
        """Nothing to start: the count is the lock's."""

    def reset_count(self) -> None:
        """Nothing to start over: the count is what it holds."""

    def _lock(self, balls: int) -> None:
        self.info_log("Locked %s ball(s): %s locked", balls, self.locked)
        self._replace(balls)
        events = self.machine.events
        events.post(f"multiball_lock_{self.name}_locked_ball", balls_locked=self.locked)
        if self.is_lock_full():
            events.post(f"multiball_lock_{self.name}_full", balls=self.locked)


def _is_last_ball(game: Any) -> bool:
    """The game's last player is on their last ball, with no extra ball to come."""
    player = game.player
    is_last_player = player is game.players[-1]
    return is_last_player and player.ball >= game.balls_per_game and not player.extra_balls
