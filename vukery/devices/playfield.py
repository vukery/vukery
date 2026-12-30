"""The playfield (MPF: ``playfields: playfield:``): the balls on it, and the balls on their way to
it.

As MPF's playfield device:

- **Its ball count** goes up when a device's eject to the playfield is
  confirmed, and down when a device captures a ball from it (a drain, a
  kicker). Ball search runs while it has balls.
- **An eject to the playfield is confirmed** by a playfield switch (one
  tagged ``playfield_active``, or an autofire coil's) while the playfield
  thinks it has no balls, or by a device capturing a ball then, or by the
  eject timeout passing without the ball coming back.
- **``add_ball()``** serves balls: from ``default_source_device`` (by default,
  the device that ejects to the playfield on the trough's way there), which
  asks the devices before it for a ball if it has none.

Events: ``playfield_ball_count_change`` (``balls``, ``change``); ``playfield_active`` when a
playfield switch shows a ball is loose while none was counted, and
``unexpected_ball_on_playfield`` then if none was on its way (MPF's events).
"""

import asyncio
from typing import TYPE_CHECKING

from vukery.core.errors import ConfigError
from vukery.core.log import Logs

if TYPE_CHECKING:
    from vukery.core.machine import Machine
    from vukery.devices.ball_device import BallDevice

NAME = "playfield"


class Incoming:
    """A ball on its way from a device to a target, confirmed when it gets there."""

    def __init__(
        self,
        source: BallDevice,
        target: BallDevice | Playfield,
        loop: asyncio.AbstractEventLoop,
    ):
        self.source = source
        self.target = target
        self.confirmed: asyncio.Future[bool] = loop.create_future()
        self.state = "left_device"   # then arrived, or lost
        self.is_caught = False       # captured as it arrived: never counted on the playfield

    def arrived(self) -> None:
        if self.state != "left_device":
            return
        self.state = "arrived"
        self.confirmed.set_result(True)
        self.target.forget(self)

    def did_not_arrive(self) -> None:
        if self.state != "left_device":
            return
        self.state = "lost"
        self.target.forget(self)


class Playfield(Logs):
    """The one playfield, named ``playfield`` as in MPF."""

    name = NAME
    is_playfield = True

    def __init__(self, machine: Machine, default_source_device: str | None = None):
        self.machine = machine
        self.configure_logging("devices.playfield")
        self._balls = 0
        # balls on it, or on their way, not promised elsewhere (MPF)
        self.available = 0
        self.incoming: list[Incoming] = []
        # balls captured from it while it counted none and none was on its way: a ball whose
        # eject to a device wasn't confirmed (shot through a plunger lane before it was counted)
        self.uncounted = 0
        self._default_source_name = default_source_device

    # --- the count

    @property
    def balls(self) -> int:
        return self._balls

    @balls.setter
    def balls(self, balls: int) -> None:
        balls = max(balls, 0)
        change, self._balls = balls - self._balls, balls
        if change:
            self.debug_log("Balls on the playfield: %s (%+d)", balls, change)
            self.machine.events.post("playfield_ball_count_change", balls=balls, change=change)
        self.machine.ball_search.balls_on_playfield(balls)

    def eject_confirmed(self, incoming: Incoming) -> None:
        """A device's eject to the playfield was confirmed: one more ball on it, unless a device
        caught it as it got here."""
        if not incoming.is_caught:
            self.balls += 1

    def captured(self) -> None:
        """A device captured a ball from the playfield. If it thought it had none, it's the ball on
        its way, caught before anything confirmed it (a plunge straight into a hole): it arrived
        and left at once, so the count stays. With none on its way, it's a ball it never
        counted."""
        self.available -= 1

        if self._balls <= 0 and self.incoming:
            caught = self.incoming[0]
            caught.is_caught = True
            caught.arrived()
            return
        if self._balls <= 0:
            self.uncounted += 1
        self.balls -= 1

    def add_missing(self, balls: int) -> None:
        """A device lost track of a ball: it's on the playfield (MPF's ball_missing_target).
        Unless the playfield already had it: a ball captured while it counted none."""
        found = min(balls, self.uncounted)
        if found:
            self.uncounted -= found
            balls -= found
            self.info_log("The missing ball was already in play: counted once")
        self.available += balls
        self.balls += balls

    def lost(self, balls: int) -> None:
        """Ball search gave up on these."""
        self.available -= balls
        self.balls -= balls

    # --- balls on their way

    def will_ball_return(self) -> bool:
        """Will a ball that drains now come back? A ball save is on, or a multiball's shoot
        again."""
        saves = self.machine.ball_saves.values()
        multiballs = self.machine.multiballs.values()
        return any(save.is_enabled for save in saves) or any(
            each.is_shooting_again for each in multiballs
        )

    def is_ready_to_receive(self) -> bool:
        return True

    def expect_ball(self, source: BallDevice) -> Incoming:
        incoming = Incoming(source, self, self.machine.loop)
        self.incoming.append(incoming)
        return incoming

    def forget(self, incoming: Incoming) -> None:
        if incoming in self.incoming:
            self.incoming.remove(incoming)

    def ball_arrived(self) -> None:
        """Confirm the first ball on its way here."""
        if self.incoming:
            self.incoming[0].arrived()

    def switch_hit(self) -> None:
        """A playfield switch: a ball's here. While it thought it had none, that confirms an
        eject, and posts ``playfield_active`` (and ``unexpected_ball_on_playfield`` if no ball
        was on its way), as MPF's playfield does."""
        if self._balls <= 0:
            self._now_active()
        self.machine.ball_search.playfield_active()

    def _now_active(self) -> None:
        was_expected = bool(self.incoming)
        self.ball_arrived()
        self.machine.events.post("playfield_active")
        if not was_expected:
            self.machine.events.post("unexpected_ball_on_playfield")

    # --- serving balls

    def forget_requests(self) -> None:
        """Nobody's waiting for a ball any more: what was asked for and never came."""
        for device in self.machine.ball_devices.values():
            device.forget_requests()

    def add_ball(
        self,
        balls: int = 1,
        source_device: BallDevice | None = None,
        player_controlled: bool = False,
    ) -> bool:
        """Serve balls to the playfield (MPF's ``add_ball``). A player-controlled ball waits in a
        plunger lane (``is_mechanical_eject``) for the player to shoot it."""
        if balls <= 0:
            return False
        source = source_device or _source_device(self, self._default_source_name)
        self.debug_log(
            "Adding %s ball(s) from %s%s",
            balls,
            source.name,
            " (player-controlled)" if player_controlled else "",
        )
        for _ in range(balls):
            source.setup_eject(
                self,
                player_controlled=player_controlled and source.config.is_mechanical_eject,
            )
        return True


def _source_device(playfield: Playfield, name: str | None) -> BallDevice:
    """``default_source_device`` (``name``), or the device that ejects here on the trough's way."""
    devices = playfield.machine.ball_devices
    if name is not None and name not in devices:
        raise ConfigError(
            f"playfields: playfield: default_source_device: no ball device named {name!r}"
        )
    if name is not None:
        return devices[name]
    trough = playfield.machine.trough()
    if not (path := trough.path_to(playfield) if trough is not None else None):
        raise ConfigError(
            "No way to serve a ball to the playfield: give a trough (tags: trough) "
            "eject_targets that lead there, or set playfields: playfield: default_source_device"
        )
    assert not isinstance(path[-2], Playfield)
    return path[-2]
