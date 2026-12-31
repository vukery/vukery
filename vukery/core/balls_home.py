"""Where the machine's balls are: the troughs filled (simulated), ball search, and every ball
home before a game, at power-on and after a game (MPF's ball controller)."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from vukery.core.log import Logs
from vukery.devices.ball_device import BallDevice
from vukery.devices.ball_search import BallSearch
from vukery.devices.playfield import Playfield
from vukery.devices.rules import AutofireCoil

if TYPE_CHECKING:
    from vukery.core.clock import Clock
    from vukery.core.config import GameConfig
    from vukery.core.events import EventManager
    from vukery.core.switches import SwitchController

BALLS_SETTLE_SECONDS = 0.5   # past the slowest count, before the balls left in holes are sent home
POWERED_ON_SECONDS = 60.0   # simulated balls filled at start count as having been there this long


class _Searching(Logs):
    """Ball search: what takes part, what counts as a ball moving, and looking for balls."""

    config: GameConfig
    events: EventManager
    ball_devices: dict[str, BallDevice]
    autofire_coils: dict[str, AutofireCoil]
    ball_search: BallSearch
    playfield: Playfield

    @property
    def balls_installed(self) -> int:
        raise NotImplementedError     # Balls'

    def _search(self) -> None:
        self.ball_search.enable()
        self.ball_search.start()

    def _set_up_ball_search(self) -> None:
        """The devices that take part, and what counts as the ball moving (the playfield counts
        the balls)."""
        search = self.ball_search
        for device in self.ball_devices.values():
            if device.coil is not None and device.config.ball_search_order:
                search.register(device.config.ball_search_order, device.ball_search, device.name)
        for autofire in self.autofire_coils.values():
            if autofire.ball_search_order:
                search.register(autofire.ball_search_order, autofire.ball_search, autofire.name)
                self.events.add_handler(
                    f"{autofire.switch.name}_active",
                    self._autofire_hit(autofire),
                )
        self.events.add_handler("sw_playfield_active", self._playfield_active)

    def _autofire_hit(self, autofire: AutofireCoil) -> Callable[..., None]:
        """An autofire coil's switch is playfield activity, unless ball search just pulsed the
        coil (MPF)."""

        def hit(**_: Any) -> None:
            if autofire.is_hit_by_ball():
                self.playfield.switch_hit()

        return hit

    def _playfield_active(self, **_: Any) -> None:
        self.playfield.switch_hit()

    def _search_for_missing_balls(self, **_: Any) -> None:
        """Attract: with ``machine: balls_installed``, look for balls the devices don't account
        for (MPF's)."""
        if "balls_installed" not in self.config.section("machine"):
            return
        found = sum(d.balls for d in self.ball_devices.values())
        if 0 < found < self.balls_installed - self.ball_search.lost_balls:
            self.info_log(
                "%s of %s balls found: searching for the rest",
                found,
                self.balls_installed,
            )
            self._search()


class _Collecting(_Searching):
    """Balls left away from home (a hole, a plunger lane with a coil), sent home."""

    clock: Clock

    def trough(self) -> BallDevice | None:
        for device in self.ball_devices.values():
            if "trough" in device.config.tags:
                return device
        return None

    def _home(self) -> list[BallDevice]:
        return [
            d
            for d in self.ball_devices.values()
            if "home" in d.config.tags or "trough" in d.config.tags
        ]

    def collect_balls(self) -> None:
        """As at power-on: once the switches have been still long enough to count, a ball left in
        a hole or a plunger lane goes home, and with ``machine: balls_installed``, a ball no device
        holds is searched for. The machine does it as it starts (after an update, say), and as a
        mode gives back the switches it took (``Mode.take_switches``)."""
        configs = [device.config for device in self.ball_devices.values()]
        slowest = max(
            (max(c.entrance_count_delay, c.exit_count_delay) for c in configs),
            default=0.0,
        )

        self.clock.call_later(slowest + BALLS_SETTLE_SECONDS, self._clear_the_field)

    def _collect_balls_at_start(self, **_: Any) -> None:
        self.collect_balls()

    def _clear_the_field(self) -> None:
        self._search_for_missing_balls()
        self._collect_balls(self._home())

    def _collect_balls(self, home: list[BallDevice]) -> None:
        """MPF's collect_balls: devices holding balls away from home send them on (a drain to the
        trough). A plunger lane launches its ball if it has a coil; without one, it waits for a
        player to shoot it."""
        trough = self.trough()
        for device in self.ball_devices.values():
            waits_for_player = device.config.is_mechanical_eject and device.coil is None
            if device in home or device.available <= 0 or waits_for_player:
                continue
            self.info_log("Collecting %s ball(s) from %s", device.available, device.name)
            device.eject_all(trough if "drain" in device.config.tags else None)


class Balls(_Collecting):
    """The machine's part that keeps its balls home."""

    config: GameConfig
    clock: Clock
    events: EventManager
    switches: SwitchController
    ball_devices: dict[str, BallDevice]
    autofire_coils: dict[str, AutofireCoil]
    ball_search: BallSearch
    playfield: Playfield

    def set_switch(self, name: str, state: int) -> None:
        raise NotImplementedError     # the machine's

    def fill_troughs(self) -> None:
        """Simulated: every ball starts in the trough, like MPF's smart_virtual platform. The
        devices count them as where the machine started, not as balls that just drained."""
        for device in self.ball_devices.values():
            if "trough" not in device.config.tags:
                continue
            for name in device.config.ball_switches:
                if not self.switches[name].state:
                    self.set_switch(name, 1)
        # as they've been since power-on: counts are steady
        for switch in self.switches.switches.values():
            switch.last_change = self.clock.now() - POWERED_ON_SECONDS
        for device in self.ball_devices.values():
            device.baseline()

    def ball_drained(self, unclaimed_balls: int = 0, device: str = "", **_: Any) -> None:
        """A ball nobody claimed came into the trough or a drain: MPF's ``ball_drain`` relay."""
        if unclaimed_balls > 0:
            self.events.post_relay("ball_drain", balls=unclaimed_balls, device=device)

    @property
    def balls_installed(self) -> int:
        """How many balls the machine has: ``machine: balls_installed``, or as many as its home
        devices hold."""
        installed = self.config.section("machine").get("balls_installed")
        if installed is not None:
            return int(installed)
        return sum(d.capacity for d in self._home())

    def _balls_home_check(self, **_: Any) -> bool:
        """Before a game: every ball home (but for any ball search gave up on), or they're
        collected first and the game waits."""
        if self._too_few_to_play():
            return False
        home = self._home()
        at_home = sum(d.balls for d in home)
        # less any ball search gave up on
        if at_home >= self.balls_installed - self.ball_search.lost_balls:
            if at_home >= self.balls_installed:
                self._all_balls_home()
            return True
        return self._not_home(home)

    def _too_few_to_play(self) -> bool:
        """MPF: too many balls missing to play, so they're looked for. Home or not: a held ball
        can be collected."""
        found = sum(d.balls for d in self.ball_devices.values())
        least = int(self.config.section("machine").get("min_balls", 1))
        if found >= least:
            return False
        self.warning_log(
            "Not starting a game: %s ball(s) found, and machine: min_balls is %s",
            found,
            least,
        )
        self._search()
        return True

    def _not_home(self, home: list[BallDevice]) -> bool:
        self.warning_log(
            "Not starting a game: not every ball is home (%s)",
            ", ".join(f"{d.name} {d.balls}/{d.capacity}" for d in home),
        )
        self._collect_balls(home)
        return False

    def _all_balls_home(self) -> None:
        """Every ball is home, so none is on the playfield or lost, whatever the counts say: a
        ball moved without an eject (a coil fired by hand, say) can leave one there that isn't.
        Ball search, if it's looking for it, stops; and a drain in the game isn't mistaken for a
        lost ball turning up."""
        if self.playfield.balls or self.ball_search.lost_balls:
            self.info_log(
                "Every ball is home: %s on the playfield and %s lost were miscounted",
                self.playfield.balls,
                self.ball_search.lost_balls,
            )
        self.ball_search.lost_balls = 0
        self.playfield.available = 0
        self.playfield.uncounted = 0
        self.playfield.balls = 0

    def _balls_home_after_game(self, **_: Any) -> None:
        """A game's over: with every ball home, none is out, whatever the counts say, so ball
        search doesn't go on looking into attract and the next game."""
        at_home = sum(d.balls for d in self._home())
        if at_home >= self.balls_installed:
            self._all_balls_home()

    def set_up_balls(self) -> None:
        """Ball search, and keeping the balls home: before a game, at power-on, in attract and
        after a game."""
        self._set_up_ball_search()
        self.events.add_handler("request_to_start_game", self._balls_home_check, priority=100)
        self.events.add_handler("reset_complete", self._collect_balls_at_start)
        self.events.add_handler("mode_attract_started", self._search_for_missing_balls)
        self.events.add_handler("game_ended", self._balls_home_after_game)

