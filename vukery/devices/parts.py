"""Multiballs, ball saves and ball holds that belong to a mode, declared on it like its scoring::

    from vukery import BallHold, BallSave, Mode, Multiball

    class Grooveline(Mode):
        start_on = "grooveline_lit"
        stop_on = "multiball_grooveline_ended"

        multiball = Multiball(balls=2, shoot_again=10)

Each runs with its mode: the multiball starts as the mode does, and stops giving balls back when
it stops; a ball save is on while it runs; a ball hold keeps balls while it runs, then lets them go.
With ``will_start_with_mode=False`` the mode says when instead::

    def pot_hole_lit(self):
        self.lock.enable()

On the mode, each is its device (``self.multiball.stop()``, ``self.lock.balls_held``). It's named
after the mode, so its events are too (``multiball_grooveline_ended``). A mode with two of a kind
gives each a ``name``.

Times are in seconds. The devices themselves are MPF's: see ``multiball``, ``ball_save`` and
``ball_hold`` in this package.
"""

import functools
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from vukery.core.errors import ConfigError
from vukery.core.groups import Part
from vukery.core.shows import OFF, Step
from vukery.devices.ball_hold import BallHold as BallHoldDevice
from vukery.devices.ball_hold import BallHoldConfig
from vukery.devices.ball_save import BallSave as BallSaveDevice
from vukery.devices.ball_save import BallSaveConfig
from vukery.devices.multiball import Multiball as MultiballDevice
from vukery.devices.multiball import MultiballConfig
from vukery.devices.multiball_lock import MultiballLock as MultiballLockDevice
from vukery.devices.multiball_lock import SharedLock
from vukery.shows import show, step

if TYPE_CHECKING:
    from vukery.core.modes import Mode


def _add[D](devices: dict[str, D], name: str, device: D, kind: str) -> D:
    if name in devices:
        raise ConfigError(f"There are two {kind}s named {name!r}: give one a name=")
    devices[name] = device
    return device


def _flashing(lights: tuple[str, ...], color: str, every: float) -> Any:
    """0.3.1's ``light``, ``light_color`` and ``light_flash``: the show they come to."""
    if every <= 0:
        raise ConfigError(f"BallSave: light_flash must be more than 0 seconds, not {every}")
    return lights_flashing(lights, color, every)


@show
def lights_flashing(lights: tuple[str, ...], color: str, every: float) -> Iterable[Step]:
    """Each light on for ``every`` seconds, then off for as long."""
    yield step(every, lights=dict.fromkeys(lights, color))
    yield step(every, lights=dict.fromkeys(lights, OFF))


def _names(names: str | tuple[str, ...]) -> tuple[str, ...]:
    return (names,) if isinstance(names, str) else tuple(names)


@dataclass(frozen=True)
class AddABall:
    """How a mode's multiball takes more balls (MPF's add-a-ball): ``balls`` more on each of the
    events ``on`` (or ``self.multiball.add_a_ball()``), while it's running. If its shoot again is
    over, drained balls come back again for ``shoot_again`` seconds."""

    on: str | tuple[str, ...] = ()
    balls: int = 1
    shoot_again: float = 5.0
    hurry_up_time: float = 0.0
    grace_period: float = 0.0

    def settings(self) -> dict[str, Any]:
        return {
            "add_a_ball_events": list(_names(self.on)),
            "balls_added": self.balls,
            "add_a_ball_shoot_again": f"{self.shoot_again}s",
            "add_a_ball_hurry_up_time": f"{self.hurry_up_time}s",
            "add_a_ball_grace_period": f"{self.grace_period}s",
        }


class Multiball(Part[MultiballDevice]):
    """``balls`` in play (or that many more, with ``will_add=True``). A drained one comes
    back for ``shoot_again`` seconds, and it ends with one ball left: so does its mode, unless
    ``will_stop_mode=False``. ``add_a_ball``: an :class:`AddABall`, for more while it runs."""

    def __init__(  # smells fine: a game's words for a multiball, each by name
        self,
        balls: int,
        shoot_again: float = 10.0,
        hurry_up_time: float = 0.0,
        grace_period: float = 0.0,
        will_add: bool = False,
        ball_locks: str | tuple[str, ...] = (),
        will_start_with_mode: bool = True,
        will_stop_mode: bool = True,
        add_a_ball: AddABall = AddABall(),
        name: str = "",
    ) -> None:
        self.settings = {
            "balls": balls,
            "will_add": will_add,
            "shoot_again": f"{shoot_again}s",
            "hurry_up_time": f"{hurry_up_time}s",
            "grace_period": f"{grace_period}s",
            "ball_locks": list(_names(ball_locks)),
            "enable_events": [],
            "disable_events": [],
            **add_a_ball.settings(),
        }
        self.will_start_with_mode = will_start_with_mode
        self.will_stop_mode = will_stop_mode
        self.device_name = name

    def bind(self, mode: Mode) -> MultiballDevice:
        machine = mode.machine
        name = self.device_name or mode.name
        config = MultiballConfig.from_yaml(name, self.settings, machine.ball_devices)
        if self.will_stop_mode:

            def ended(**_: Any) -> None:
                if mode.is_running():
                    mode.stop()

            machine.events.add_handler(f"multiball_{name}_ended", ended)
        return _add(machine.multiballs, name, MultiballDevice(config, machine), "multiball")

    def mode_started(self, mode: Mode) -> None:
        device = self.__get__(mode, type(mode))
        device.enable()
        if self.will_start_with_mode:
            device.start()

    def mode_stopped(self, mode: Mode) -> None:
        device = self.__get__(mode, type(mode))
        device.disable()
        if device.is_shooting_again:
            device.stop()


class BallSave(Part[BallSaveDevice]):
    """A drained ball comes back for ``active_time`` seconds, counted from when the save comes on,
    or from a ``timer_start_events`` event. ``balls=-1`` is any number of balls. ``active_time``
    can be a function of the mode, worked out as the clock starts: ``lambda mode: 20 *
    mode.player.protection``.

    ``early_save_events``: an event (an outlane) that serves the new ball at once, while the
    ball's still on its way down (MPF's ``early_ball_save_events``).

    ``delayed_eject_events``: a saved ball waits in the trough for one of these (the callout that
    goes with it ending), or for the mode to stop.

    ``show`` plays while its clock runs (``flash("l_shoot_again")``, say), twice as fast for the
    hurry-up, and stops for the grace period. It plays a step over the mode's own lights: a shoot
    again light the mode keeps on for an extra ball comes back once the save is over."""

    def __init__(  # smells fine: a game's words for a ball save, each by name
        self,
        active_time: float | Callable[[Mode], float] = 0.0,
        hurry_up_time: float = 0.0,
        grace_period: float = 0.0,
        balls: int = 1,
        is_last_ball_only: bool = False,
        is_auto_launch: bool = True,
        eject_delay: float = 0.0,
        timer_start_events: str | tuple[str, ...] = (),
        early_save_events: str | tuple[str, ...] = (),
        delayed_eject_events: str | tuple[str, ...] = (),
        show: Any = None,
        will_start_with_mode: bool = True,
        name: str = "",
        # 0.3.1's names for its show, which 0.4 drops: show=flash(...)
        light: str | tuple[str, ...] = (),
        light_color: str = "on",
        light_flash: float = 0.25,
    ) -> None:
        self.show = _flashing(_names(light), light_color, light_flash) if light else show
        self.active_time = active_time
        self.settings = {
            "active_time": 0.0 if callable(active_time) else active_time,
            "hurry_up_time": f"{hurry_up_time}s",
            "grace_period": f"{grace_period}s",
            "balls": balls,
            "is_last_ball_only": is_last_ball_only,
            "is_auto_launch": is_auto_launch,
            "eject_delay": f"{eject_delay}s",
            "timer_start_events": list(_names(timer_start_events)),
            "early_save_events": list(_names(early_save_events)),
            "delayed_eject_events": list(_names(delayed_eject_events)),
        }
        self.will_start_with_mode = will_start_with_mode
        self.device_name = name

    def bind(self, mode: Mode) -> BallSaveDevice:
        machine = mode.machine
        name = self.device_name or mode.name
        device = BallSaveDevice(BallSaveConfig.from_yaml(name, self.settings), machine)
        if callable(timing := self.active_time):
            device.timing = functools.partial(timing, mode)
        if self.show is not None:
            self._show_while_saving(mode, name)
        return _add(machine.ball_saves, name, device, "ball save")

    def _show_while_saving(self, mode: Mode, name: str) -> None:
        """Its show while the clock runs, twice as fast for the hurry-up, and none after."""
        key = f"ball_save_{name}"

        def play(speed: float, **_: Any) -> None:
            mode.play_show(self.show, priority=1, key=key, speed=speed)

        def stop(**_: Any) -> None:
            mode.stop_show(key)

        for event, handler in (
            ("timer_start", functools.partial(play, 1)),
            ("hurry_up", functools.partial(play, 2)),
            ("grace_period", stop),
            ("disabled", stop),
        ):
            mode.machine.events.add_handler(f"{key}_{event}", handler)

    def mode_started(self, mode: Mode) -> None:
        if self.will_start_with_mode:
            self.__get__(mode, type(mode)).enable()

    def mode_stopped(self, mode: Mode) -> None:
        device = self.__get__(mode, type(mode))
        device.disable()
        device.delayed_eject()      # a ball it saved isn't kept from the game (MPF's)


class BallHold(Part[BallHoldDevice]):
    """Keeps the balls that land in ``hold_devices``, up to ``balls`` (as many as fit, by
    default), until they're released. ``release_after``: let each go again this many seconds
    after it was held (a saucer that keeps the ball for a moment), as MPF's
    ``release_one_events: ball_hold_<name>_held_ball: 1s``."""

    def __init__(  # smells fine: a game's words for a ball hold, each by name
        self,
        hold_devices: str | tuple[str, ...],
        balls: int | None = None,
        priority: int = 0,
        will_start_with_mode: bool = True,
        name: str = "",
        release_after: float | None = None,
    ) -> None:
        if release_after is not None and release_after <= 0:
            raise ValueError(f"BallHold: release_after is seconds above 0, not {release_after}")

        self.settings = {
            "hold_devices": list(_names(hold_devices)),
            "balls": balls,
            "priority": priority,
            "enable_events": [],
        }
        self.will_start_with_mode = will_start_with_mode
        self.device_name = name
        self.release_after = release_after

    def bind(self, mode: Mode) -> BallHoldDevice:
        machine = mode.machine
        name = self.device_name or mode.name
        settings: dict[str, Any] = dict(self.settings)
        if self.release_after is not None:
            settings["release_one_events"] = {
                f"ball_hold_{name}_held_ball": f"{self.release_after}s",
            }
        config = BallHoldConfig.from_yaml(name, settings, machine.ball_devices)
        return _add(machine.ball_holds, name, BallHoldDevice(config, machine), "ball hold")

    def mode_started(self, mode: Mode) -> None:
        if self.will_start_with_mode:
            self.__get__(mode, type(mode)).enable()

    def mode_stopped(self, mode: Mode) -> None:
        device = self.__get__(mode, type(mode))
        device.disable()
        if device.balls_held:
            device.release_all()


def _lock_kind(strategy: str) -> type[MultiballLockDevice]:
    """MPF's counting strategies vukery has: each player's count, or what the lock holds."""
    match strategy:
        case "virtual_only":
            return MultiballLockDevice
        case "physical_only":
            return SharedLock
        case _:
            raise ValueError(
                "MultiballLock: locked_ball_counting_strategy is virtual_only or physical_only, "
                f"not {strategy!r}"
            )


class MultiballLock(BallHold):
    """A ball hold that counts the player's balls locked, up to ``balls``, replacing each with
    another to play on (``vukery.devices.multiball_lock``). ``reset_on``: events that start the
    player's count over (its multiball's start). ``will_keep_balls``: in a one-player game, the
    balls stay locked from ball to ball (with more players, they're let go as each ball ends).
    ``locked_ball_counting_strategy`` (MPF's): ``"virtual_only"``, each player's count, or
    ``"physical_only"``, what it holds, every player's, kept until the game ends."""

    def __init__(  # smells fine: a game's words for a lock, each by name
        self,
        lock_devices: str | tuple[str, ...],
        balls: int = 1,
        reset_on: str | tuple[str, ...] = (),
        will_start_with_mode: bool = True,
        name: str = "",
        will_keep_balls: bool = True,
        locked_ball_counting_strategy: str = "virtual_only",
    ) -> None:
        super().__init__(lock_devices, balls, will_start_with_mode=will_start_with_mode, name=name)
        self.reset_on = _names(reset_on)
        self.will_keep_balls = will_keep_balls
        self.device = _lock_kind(locked_ball_counting_strategy)

    def bind(self, mode: Mode) -> MultiballLockDevice:
        machine = mode.machine
        name = self.device_name or mode.name
        config = BallHoldConfig.from_yaml(name, dict(self.settings), machine.ball_devices)
        lock = self.device(config, machine, self.reset_on, self.will_keep_balls)
        _add(machine.ball_holds, name, lock, "ball hold")
        return lock

    def mode_started(self, mode: Mode) -> None:
        cast(MultiballLockDevice, self.__get__(mode, type(mode))).count_from_none()
        super().mode_started(mode)

    def mode_stopped(self, mode: Mode) -> None:
        lock = cast(MultiballLockDevice, self.__get__(mode, type(mode)))
        if lock.is_keeping():
            lock.disable()
        else:
            super().mode_stopped(mode)
