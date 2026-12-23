"""The machine: config, hardware platform, devices and modes, wired together.

It's also the ``PlatformHost`` that hardware platforms talk to.

Startup, in order:

1. load the config (shared files, then the environment's);
2. create the platform for ``hardware: platform:`` (``development`` and
   ``test`` by default; ``fast`` and ``cobrapin`` need ``--hardware`` outside production);
3. connect to the hardware, then create switches, coils, lights, ball
   devices, flippers and autofire coils;
4. load the built-in modes (attract, game, and the optional ones listed in ``modes:``) and
   the game's own, every folder in ``modes/``;
5. post ``init_done``, and once the displays have loaded the machine's sounds and pictures,
   ``reset_complete``. Attract starts on the second.
"""

import asyncio
import hashlib
import importlib
import os
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

from vukery.core.auditor import Auditor
from vukery.core.chance import MachineRandom
from vukery.core.clock import Clock, RealClock
from vukery.core.config import GameConfig, load_game_config
from vukery.core.errors import ConfigError
from vukery.core.events import EventManager
from vukery.core.log import Logs
from vukery.core.modes import Mode, ModeController
from vukery.core.recording import Recorder
from vukery.core.serial_ports import GameSerialPort, serial_ports
from vukery.core.shows import Shows, seconds
from vukery.core.switches import SwitchConfig, SwitchController
from vukery.core.variables import MachineVariables, Settings, balls_per_game
from vukery.devices.ball_device import BallDevice, BallDeviceConfig
from vukery.devices.ball_hold import BallHold, BallHoldConfig
from vukery.devices.ball_save import BallSave, BallSaveConfig
from vukery.devices.ball_search import BallSearch, PlayfieldConfig
from vukery.devices.coil import NORMAL, STRENGTHS, Coil, CoilConfig
from vukery.devices.drop_target import (
    DropTarget,
    DropTargetBank,
    DropTargetBankConfig,
    DropTargetConfig,
)
from vukery.devices.light import Light, LightConfig
from vukery.devices.light_group import LightGroup
from vukery.devices.multiball import Multiball, MultiballConfig
from vukery.devices.playfield import Playfield
from vukery.devices.rules import AutofireCoil, Flipper
from vukery.devices.segment_display import SegmentDisplay, segment_displays
from vukery.devices.switch_group import SwitchGroup
from vukery.media import dashboard, keyboard, protocol
from vukery.media.scenes import build, scene_name
from vukery.media.server import DisplayConfig, MediaServer
from vukery.media.sounds import Sounds
from vukery.modes.attract import Attract
from vukery.modes.bonus import Bonus
from vukery.modes.built_in import BuiltInMode, resolve
from vukery.modes.credits import Credits
from vukery.modes.final_scores import FinalScores
from vukery.modes.game import Game
from vukery.modes.high_score import HighScore
from vukery.modes.maintenance import Maintenance, MaintenanceDoor
from vukery.modes.match import Match
from vukery.modes.replay import Replay
from vukery.modes.tilt import Tilt
from vukery.platforms.interfaces import SerialPortInfo
from vukery.platforms.simulated import SimulatedPlatform
from vukery.prompt import PromptServer

BUILT_IN_MODES: tuple[type[BuiltInMode], ...] = (Attract, FinalScores, Game)   # always loaded
# when listed in modes:
OPTIONAL_MODES: dict[str, type[BuiltInMode]] = {
    mode.name: mode for mode in (Bonus, Credits, HighScore, Match, Replay, Tilt)
}


class Machine(Logs):
    """A pinball machine, real or simulated."""

    def __init__(
        self,
        config: GameConfig,
        clock: Clock | None = None,
        hardware: bool = False,
        dashboard: bool = False,
    ):
        self.config = config
        self.environment = config.environment
        self.production = config.environment == "production"
        self.hardware = hardware
        self.is_shutting_down = False
        self.stopped = asyncio.Event()         # set by stop(), whoever calls it: vuk ends with it
        self.is_service = False                # vuk on's service runs it, and starts it again
        self.stopped_reason: str | None = None
        self.configure_logging("machine")

        loop = clock.loop if clock else asyncio.new_event_loop()
        self.clock: Clock = clock or RealClock(loop)
        self.loop = self.clock.loop
        self.events = EventManager(self.loop)
        self.switches = SwitchController(self.events, self.clock)
        self.modes = ModeController(self)
        self.shows = Shows(self)
        self.game: Game | None = None
        self.coils: dict[str, Coil] = {}
        self.lights: dict[str, Light] = {}
        self.light_groups: dict[str, LightGroup] = {}
        self.segment_displays: dict[str, SegmentDisplay] = {}
        self.switch_groups: dict[str, SwitchGroup] = {}
        self.ball_devices: dict[str, BallDevice] = {}
        self.flippers: dict[str, Flipper] = {}
        self.autofire_coils: dict[str, AutofireCoil] = {}
        self.ball_saves: dict[str, BallSave] = {}
        self.ball_holds: dict[str, BallHold] = {}
        self.multiballs: dict[str, Multiball] = {}
        self.drop_targets: dict[str, DropTarget] = {}
        self.drop_target_banks: dict[str, DropTargetBank] = {}
        playfield_config = PlayfieldConfig.from_yaml(config.section("playfields"))
        self.ball_search = BallSearch(playfield_config, self)
        self.playfield = Playfield(self, playfield_config.default_source_device)
        self.keyboard: dict[str, keyboard.Key] = {}
        # what the machine keeps (high scores…); specs use a temp folder
        self.data_dir = config.game_dir / "data"
        self._calls: dict[str, Any] = {}
        # the one source of chance for game code (specs fix it: game.random)
        self.random = MachineRandom()
        self.random.home = config.game_dir.resolve()
        # each game's inputs, for vuk over (vuk sets it under its own log folder)
        self.recordings_dir = config.game_dir / "log" / "recordings"
        self.recorder: Recorder | None = None
        try:
            self.variables = MachineVariables(
                self.events,
                self.clock,
                config.section("machine_vars"),
                lambda: self.data_dir,
            )
            self.settings = Settings(self.variables, config.section("settings"))
            # an operator's, starting from the game's
            game_balls = int(config.section("game").get("balls_per_game", 3))
            self.settings.add(balls_per_game(game_balls))
            self.auditor = Auditor(self, config.section("auditor"))
            self.platform = self._create_platform(hardware)
            self.unwired = (
                self.platform
                if isinstance(self.platform, SimulatedPlatform)
                else SimulatedPlatform(self, simulate_balls=False)
            )
            # the game's own boards (serial_ports:), opened as the machine starts, or not
            self.serial_ports = serial_ports(config.section("serial_ports"))
            displays = {
                name: DisplayConfig.from_yaml(name, entry or {})
                for name, entry in config.section("displays").items()
            }
            port = int(config.section("media").get("port", protocol.DEFAULT_PORT))
            self.sounds = Sounds.load(
                config.game_dir,
                config.section("sound_system"),
                config.section("sounds"),
                config.section("sound_pools"),
            )
            # A media server runs when there's something to show or play: displays, sounds, or vuk
            # me.
            font = config.section("media").get("font")
            self.media: MediaServer | None = (
                MediaServer(self, displays, port, None if font is None else str(font))
                if displays or dashboard or self.sounds.sounds
                else None
            )
            # what vuk with connects to (not in test: specs run the game themselves)
            self.prompt = PromptServer(self)
        except BaseException:
            if clock is None:  # the loop is ours: don't leave it (and its sockets) open
                self.loop.close()
            raise

    @classmethod
    def from_folder(
        cls,
        game_dir: Path,
        env: str | None = None,
        clock: Clock | None = None,
        hardware: bool = False,
        dashboard: bool = False,
    ) -> Machine:
        return cls(
            load_game_config(game_dir, env),
            clock=clock,
            hardware=hardware,
            dashboard=dashboard,
        )

    # --- platform

    def _create_platform(self, hardware: bool) -> Any:
        name = self.config.platform
        match name, self.environment:
            case "development" | "test", _:
                return SimulatedPlatform(self, simulate_balls=name == "development")
            case "fast" | "cobrapin", "test":
                raise ConfigError(
                    f"The test environment never uses real hardware (hardware: platform: {name})"
                )
            case "fast" | "cobrapin", "development" if not hardware:
                raise ConfigError("Real hardware in development needs --hardware")
            case "fast", _:
                from vukery.platforms.fast.config import FastConfig
                from vukery.platforms.fast.fast import FastHardwarePlatform

                return FastHardwarePlatform(self, FastConfig.from_yaml(self.config.section("fast")))
            case "cobrapin", _:
                from vukery.platforms.cobrapin.cobrapin import CobraPinPlatform
                from vukery.platforms.cobrapin.config import CobraPinConfig

                return CobraPinPlatform(
                    self,
                    CobraPinConfig.from_yaml(self.config.section("cobrapin")),
                )
            case other, _:
                raise ConfigError(
                    f"hardware: platform: {other!r} isn't supported "
                    "(development, test, fast or cobrapin)"
                )

    def platform_for(self, *devices: Any) -> Any:
        """Where a device is: the platform, or the stand-in for what isn't wired yet (``is_wired:
        false``), which keeps its state and reaches no hardware. A rule that needs one unwired part
        is the stand-in's too: half a flipper on the boards is worse than none."""
        wired = all(device is None or device.config.is_wired for device in devices)
        return self.platform if wired else self.unwired

    def not_wired(self) -> list[str]:
        """The switches, coils and lights the config says aren't wired yet."""
        devices = (*self.switches.switches.values(), *self.coils.values(), *self.lights.values())
        return [device.name for device in devices if not device.config.is_wired]

    def will_open_serial_ports(self) -> bool:
        """Whether the game's own serial ports really open: never in test, and in development
        only with --hardware."""
        match self.environment:
            case "production":
                return True
            case "development":
                return self.hardware
            case _:
                return False

    def serial_port(self, name: str) -> GameSerialPort:
        """A port from ``serial_ports:``, by name."""
        try:
            return self.serial_ports[name]
        except KeyError:
            known = ", ".join(self.serial_ports) or "none"
            message = f"No serial port {name!r} in serial_ports: (it has: {known})"
            raise ConfigError(message) from None

    def media_controllers(self) -> list[str]:
        """The displays that need a media controller: one per display in ``displays:``, or none.

        The config alone decides; there's no command-line switch.
        """
        return list(self.media.displays) if self.media is not None else []

    def will_play_sound(self) -> bool:
        """Whether there's anything to play: a file in assets/sounds/, or a sounds: entry."""
        return bool(self.sounds.sounds)

    def is_platform_simulated(self) -> bool:
        """The development or test platform: switches can be set from code and from vuk me."""
        return isinstance(self.platform, SimulatedPlatform)

    def will_platform_simulate_balls(self) -> bool:
        return isinstance(self.platform, SimulatedPlatform) and self.platform.simulate_balls

    # --- startup and shutdown

    async def start(self, wait_for_media: bool = False) -> None:
        """Get everything ready, then ``begin``. ``wait_for_media``: not until the media controllers
        have loaded the machine's sounds and pictures (whoever calls this starts them), so the
        music and the displays start together."""
        self.variables.load()   # data_dir is set by now (specs give a temporary one)
        await self.platform.initialize()
        if self.will_open_serial_ports():
            for port in self.serial_ports.values():
                await port.open(self)
        self._create_devices()
        self.auditor.start()
        dashboard.config(self)  # checks dashboard: playfield: names, whether or not vuk me runs
        await self.platform.soft_reset()
        self.platform.start()
        self.baseline_devices()
        for device in self.ball_devices.values():
            device.start()
        if self.config.platform == "development":
            self.fill_troughs()
        self._load_modes()
        self.shows.load(self.config.game_dir, list(self.modes.modes))
        for mode in self.modes.modes.values():
            self.shows.check_functions(sys.modules[type(mode).__module__])
        if self.media is not None:
            for mode in self.modes.modes.values():
                for function in mode.scene_functions():
                    self.media.define(scene_name(function), build(function), mode.name, mode.font)
            if self.environment != "test":
                await self.media.serve()
        if self.environment != "test":
            await self.prompt.serve()
            self.recorder = Recorder(self, self.recordings_dir)
            self.recorder.start()
        self.events.post("init_done")
        self.events.post("machine_reset_phase_3")   # MPF's: devices reset (drop targets go up)
        if wait_for_media and self.media is not None and self.media.wait_until_loaded(self.begin):
            return
        self.begin()

    def baseline_devices(self) -> None:
        """The devices read their switches as the boards found them (``soft_reset`` reads them,
        after the devices are made): a drop target that's down at power-on is down, not the up
        of a switch not read yet. No events: it's where the machine started."""
        for device in self.ball_devices.values():
            device.baseline()
        for target in self.drop_targets.values():
            target.baseline()
        for bank in self.drop_target_banks.values():
            bank.baseline()

    def begin(self) -> None:
        """Everything's loaded: attract, and whatever else runs between games, starts. On a
        machine, only once what's been written is on the disk (an update, the kept sounds): attract
        says it can be switched off at the wall."""
        if self.production:
            os.sync()
        self.events.post("reset_complete")

    def set_coil_strength(self, name: str, strength: str) -> None:
        """Make a coil softer or stronger, from now on: it's kept across restarts."""
        if strength not in STRENGTHS:
            choices = ", ".join(STRENGTHS)
            raise ConfigError(f"Coil {name}: no strength {strength!r} (there are: {choices})")
        coil = self.coils[name]
        coil.strength = strength
        saved = {"strength": strength, **coil.configured_pulse()}
        self.variables.set(f"coil_strength_{name}", saved, is_persistent=True)

    def _restore_strength(self, coil: Coil) -> None:
        """The strength an operator chose, unless the config's pulse has changed since: whoever
        changed it tuned the coil again, so the choice is dropped for good."""
        match self.variables.get(f"coil_strength_{coil.name}"):
            case {"strength": str() as strength, **pulse} if strength in STRENGTHS:
                pass
            case _:
                return
        if strength == NORMAL:
            return

        if pulse == coil.configured_pulse():
            coil.strength = strength
            return
        self.info_log("Coil %s: its pulse changed in the config, so it's not %s any more",
                      coil.name, strength)
        self.set_coil_strength(coil.name, NORMAL)

    def _platform_of(self, config: SwitchConfig | CoilConfig | LightConfig) -> Any:
        return self.platform if config.is_wired else self.unwired

    def _create_devices(self) -> None:
        config = self.config
        for name, entry in config.section("switches").items():
            switch = SwitchConfig.from_yaml(name, entry or {})
            self.switches.add(switch, self._platform_of(switch))
        for name, entry in config.section("coils").items():
            coil = CoilConfig.from_yaml(name, entry or {})
            platform = self._platform_of(coil)
            self.coils[name] = Coil(coil, platform, self.platform.features["max_pulse"])
            self._restore_strength(self.coils[name])
        if changed := [c for c in self.coils.values() if c.strength != NORMAL]:
            listed = ", ".join(f"{c.name} {c.strength} ({c.pulse_ms()} ms)" for c in changed)
            self.info_log("Coil strengths set in maintenance: %s", listed)
        for name, entry in config.section("lights").items():
            light = LightConfig.from_yaml(name, entry or {})
            self.lights[name] = Light(
                light,
                self._platform_of(light),
                self.lights,
                self.now,
                in_game=lambda: self.game is not None,
            )
        if not self.is_platform_simulated() and (names := self.not_wired()):
            self.warning_log("Not wired yet, so left out: %s", ", ".join(names))
        for name, members in config.section("light_groups").items():
            self.light_groups[name] = LightGroup.from_yaml(name, members, self.lights)
        self.segment_displays = segment_displays(
            config.section("segment_displays"),
            self.events.post,
        )
        for name, members in config.section("switch_groups").items():
            self.switch_groups[name] = SwitchGroup.from_yaml(name, members, self.switches.switches)
        for name, entry in config.section("ball_devices").items():
            self.ball_devices[name] = BallDevice(
                BallDeviceConfig.from_yaml(name, entry or {}),
                self,
            )
        for device in self.ball_devices.values():
            for target in device.config.eject_targets:
                if target != "playfield" and target not in self.ball_devices:
                    raise ConfigError(
                        f"ball_devices: {device.name}: eject_targets: no ball device named "
                        f"{target!r} (or use playfield)"
                    )
                if target in self.ball_devices:
                    self.ball_devices[target].sources.append(device)
            if any(tag in device.config.tags for tag in ("trough", "drain")):
                self.events.add_handler(
                    f"balldevice_{device.name}_ball_enter",
                    self._ball_drained,
                    priority=20,
                )
        for name, entry in config.section("flippers").items():
            self.flippers[name] = Flipper.from_yaml(name, entry or {}, self)
        for name, entry in config.section("autofire_coils").items():
            self.autofire_coils[name] = AutofireCoil.from_yaml(name, entry or {}, self)
        # vuk me's keys
        self.keyboard = keyboard.load(config.section("keyboard"), set(self.switches.switches))
        for name, entry in config.section("ball_saves").items():
            self.ball_saves[name] = BallSave(BallSaveConfig.from_yaml(name, entry or {}), self)
        for name, entry in config.section("ball_holds").items():
            self.ball_holds[name] = BallHold(
                BallHoldConfig.from_yaml(name, entry or {}, self.ball_devices),
                self,
            )
        for name, entry in config.section("multiballs").items():
            self.multiballs[name] = Multiball(
                MultiballConfig.from_yaml(name, entry or {}, self.ball_devices),
                self,
            )
        for name, entry in config.section("drop_targets").items():
            self.drop_targets[name] = DropTarget(
                DropTargetConfig.from_yaml(name, entry or {}),
                self,
            )
        for name, entry in config.section("drop_target_banks").items():
            self.drop_target_banks[name] = DropTargetBank(
                DropTargetBankConfig.from_yaml(name, entry or {}),
                self,
            )
        self._set_up_ball_search()
        self.events.add_handler("request_to_start_game", self._balls_home_check, priority=100)
        self.events.add_handler("reset_complete", self._collect_balls_soon)
        self.events.add_handler("mode_attract_started", self._search_for_missing_balls)
        self.events.add_handler("game_ended", self._balls_home_after_game)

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

    def _ball_drained(self, unclaimed_balls: int = 0, device: str = "", **_: Any) -> None:
        """A ball nobody claimed came into the trough or a drain: MPF's ``ball_drain`` relay."""
        if unclaimed_balls > 0:
            self.events.post_relay("ball_drain", balls=unclaimed_balls, device=device)

    def _load_modes(self) -> None:
        """vukery's core modes, the optional built-in ones listed in ``modes:``, and every mode
        in the game's ``modes/`` folder. A folder named for a built-in mode customizes it (or, if
        optional, replaces it)."""
        game_dir = self.config.game_dir
        folders = game_modes(game_dir)
        listed = self.config.modes
        check_listed_modes(listed, folders)
        package = modes_package(game_dir)
        mine = {name: load_mode(game_dir, name, package) for name in folders}
        # modes/maintenance/ customizes it, when it's on
        maintenance = mine.pop(Maintenance.name, None)
        for built_in in BUILT_IN_MODES:
            mode_class = (
                resolve(built_in, mine.pop(built_in.name)) if built_in.name in mine else built_in
            )
            self.modes.add(mode_class(self))
        for name in listed:
            self.modes.add(
                resolve(OPTIONAL_MODES[name], mine.pop(name, OPTIONAL_MODES[name]))(self)
            )
        for mode_class in mine.values():
            self.modes.add(mode_class(self))
        self.modes.check_tags()
        if self.is_maintenance_enabled:
            mode = (resolve(Maintenance, maintenance) if maintenance is not None else Maintenance)(
                self
            )
            assert isinstance(mode, Maintenance)
            self.modes.add(mode)
            MaintenanceDoor(
                self,
                mode,
                seconds(self.config.section("maintenance").get("hold", 2), "maintenance: hold"),
            )

    def stop(self, reason: str = "") -> None:
        if self.is_shutting_down:
            return
        self.is_shutting_down = True
        self.stopped_reason = reason
        self.warning_log("Stopping: %s", reason or "requested")
        self.variables.save()
        self.auditor.save()
        if self.media is not None:
            self.media.stop()
        self.prompt.stop()
        if self.recorder is not None:
            self.recorder.stop()
        self.platform.stop()
        for port in self.serial_ports.values():
            port.close()
        self.events.stop()
        self.stopped.set()

    def adjust_score(self, points: float, source: str | None) -> int:
        """Pass points through every running mode's ``adjust_score``, highest priority first."""
        for mode in self.modes.running():
            if type(mode).adjust_score is not Mode.adjust_score:
                points = mode.adjust_score(points, source)
        return round(points)

    def trough(self) -> BallDevice | None:
        for device in self.ball_devices.values():
            if "trough" in device.config.tags:
                return device
        return None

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

    @property
    def is_maintenance_enabled(self) -> bool:
        """``maintenance: enabled``: by default on in production and test, off in development."""
        return bool(
            self.config.section("maintenance").get("is_enabled", self.environment != "development")
        )

    @property
    def balls_installed(self) -> int:
        """How many balls the machine has: ``machine: balls_installed``, or as many as its home
        devices hold."""
        installed = self.config.section("machine").get("balls_installed")
        if installed is not None:
            return int(installed)
        return sum(d.capacity for d in self._home())

    def _home(self) -> list[BallDevice]:
        return [
            d
            for d in self.ball_devices.values()
            if "home" in d.config.tags or "trough" in d.config.tags
        ]

    def _balls_home_check(self, **_: Any) -> bool:
        home = self._home()
        at_home = sum(d.balls for d in home)
        # home or not: a held ball can be collected
        found = sum(d.balls for d in self.ball_devices.values())
        least = int(self.config.section("machine").get("min_balls", 1))
        if found < least:   # MPF: too many balls missing to play; look for them
            self.warning_log(
                "Not starting a game: %s ball(s) found, and machine: min_balls is %s",
                found,
                least,
            )
            self.ball_search.enable()
            self.ball_search.start()
            return False
        if at_home >= self.balls_installed:
            self._all_balls_home()
            return True
        # less any ball search gave up on
        known = self.balls_installed - self.ball_search.lost_balls
        if at_home >= known:
            return True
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
            self.ball_search.enable()
            self.ball_search.start()

    def _collect_balls_soon(self, **_: Any) -> None:
        """The machine has started (after an update, say): once the switches have been still long
        enough to count, a ball left in a hole or a plunger lane since last time goes home, and
        with ``machine: balls_installed``, a ball no device holds is searched for."""
        configs = [device.config for device in self.ball_devices.values()]
        slowest = max(
            (max(c.entrance_count_delay, c.exit_count_delay) for c in configs),
            default=0.0,
        )

        self.clock.call_later(slowest + BALLS_SETTLE_SECONDS, self._clear_the_field)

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

    # --- switches from code (simulation, tests, vuk me)

    def set_switch(self, name: str, state: int) -> None:
        """Change a switch as the hardware would. Only on the simulated platforms."""
        if not isinstance(self.platform, SimulatedPlatform):
            raise ConfigError(
                "Switches can only be set by code on the development and test platforms"
            )
        self.platform.set_switch(self.switches[name].config.number, state)

    # --- PlatformHost

    def now(self) -> float:
        return self.clock.now()

    def create_task(self, coro: Any) -> asyncio.Task[Any]:
        return self.loop.create_task(coro)

    def switch_changed(self, platform: object, number: int, state: int) -> None:
        self.switches.hw_changed(platform, number, state)

    def sync_switch_states(self, platform: object, hw_states: dict[int, int]) -> None:
        self.switches.hw_sync(platform, hw_states)

    def call_later(self, name: str, ms: int, callback: Callable[[], object]) -> None:
        self.cancel_call(name)
        self._calls[name] = self.clock.call_later(ms / 1000, callback)

    def cancel_call(self, name: str) -> None:
        if timer := self._calls.pop(name, None):
            timer.cancel()

    def schedule_interval(self, callback: Callable[[], None], seconds: float) -> Any:
        async def repeat() -> None:
            while True:
                await self.clock.sleep(seconds)
                callback()

        return self.create_task(repeat())

    async def open_serial(self, port: str, baud: int) -> Any:
        from vukery.platforms.serial_port import open_serial

        return await open_serial(port, baud)

    def list_serial_ports(self) -> list[SerialPortInfo]:
        from vukery.platforms.serial_port import list_serial_ports

        return list_serial_ports()

    def usb_drivers(self, vid: int, pid: int) -> set[str]:
        from vukery.platforms.serial_port import usb_drivers

        return usb_drivers(vid, pid)


BALLS_SETTLE_SECONDS = 0.5   # past the slowest count, before the balls left in holes are sent home
POWERED_ON_SECONDS = 60.0   # simulated balls filled at start count as having been there this long
# modes/vukery/ is for overrides, and modes/shared/ for what several modes use
NOT_MODES = {"vukery", "shared", "__pycache__"}


def check_mode_folders(game_dir: Path) -> None:
    """Every folder in ``modes/`` is a mode, so each needs a ``mode.py``.

    ``modes/vukery/`` (overrides), ``modes/shared/`` (what several modes use: a
    theme, scenes, helpers), hidden and cache folders, and folders with
    nothing but caches in them (left behind by another branch, e.g. MPF's)
    are skipped; folders inside a mode aren't modes.
    """
    modes = game_dir / "modes"
    if not modes.is_dir():
        return
    missing = sorted(
        folder.name
        for folder in modes.iterdir()
        if folder.is_dir()
        and folder.name not in NOT_MODES
        and not folder.name.startswith(".")
        and not (folder / "mode.py").is_file()
        and not _has_only_caches(folder)
    )
    for name in missing:  # named the old way: say exactly what to rename
        if (modes / name / f"{name}.py").is_file():
            raise ConfigError(
                f"modes: {name}: a mode's main file is mode.py: rename "
                f"{modes / name / f'{name}.py'} to {modes / name / 'mode.py'}"
            )
    if missing:
        raise ConfigError(
            "every folder in modes/ is a mode, with its class in mode.py. No mode.py in: "
            + ", ".join(f"modes/{name}/" for name in missing)
            + ". (Code that several modes use goes in modes/shared/.)"
        )


def game_modes(game_dir: Path) -> list[str]:
    """The game's modes: every folder in ``modes/``, by name (see ``check_mode_folders``)."""
    check_mode_folders(game_dir)
    modes = game_dir / "modes"
    if not modes.is_dir():
        return []
    return sorted(
        folder.name
        for folder in modes.iterdir()
        if folder.is_dir()
        and folder.name not in NOT_MODES
        and not folder.name.startswith(".")
        and not _has_only_caches(folder)
    )


def check_listed_modes(listed: list[str], folders: list[str]) -> None:
    """``modes:`` lists vukery's optional built-in modes, the ones that run only when listed. The
    core ones always run, and the game's own are found in ``modes/``."""
    optional = ", ".join(sorted(OPTIONAL_MODES))
    core = {mode.name for mode in BUILT_IN_MODES}
    for name in listed:
        match name:
            case _ if name in OPTIONAL_MODES:
                pass
            case "maintenance":
                raise ConfigError(
                    "modes: maintenance is turned on and off with maintenance: enabled, "
                    "so leave it out of modes:"
                )
            case _ if name in core:
                raise ConfigError(
                    f"modes: {name} always runs, so leave it out of modes: (it lists only the "
                    f"optional built-in modes: {optional})"
                )
            case _ if name in folders:
                raise ConfigError(
                    f"modes: {name} is found in modes/{name}/ on its own, so leave it out of "
                    f"modes: (it lists only the optional built-in modes: {optional})"
                )
            case _:
                raise ConfigError(
                    f"modes: {name} isn't one of vukery's optional built-in modes ({optional}). "
                    "The game's own modes are the folders in modes/, each with a mode.py"
                )
    for name in folders:
        if name in OPTIONAL_MODES and name not in listed:
            raise ConfigError(
                f"modes/{name}/ changes vukery's {name} mode, which runs only when listed: "
                f"add {name} to modes:"
            )


def _has_only_caches(folder: Path) -> bool:
    """Nothing in it but ``__pycache__`` folders (and empty folders)."""
    return all(path.is_dir() or "__pycache__" in path.parts for path in folder.rglob("*"))


def modes_package(game_dir: Path) -> str:
    """Make the machine's ``modes/`` folder a Python package, and return its name.

    That lets a mode split itself into files and import them
    (``from .scoring import SCORING`` in ``modes/base/mode.py``). Splitting is
    optional: a mode can live in one file. Every machine gets its own package
    name, and its modules are loaded fresh each time the machine starts.
    """
    package = "vukery_modes_" + hashlib.sha1(str(game_dir.resolve()).encode()).hexdigest()[:12]
    for loaded in [m for m in sys.modules if m == package or m.startswith(package + ".")]:
        del sys.modules[loaded]
    module = ModuleType(package)
    module.__path__ = [str(game_dir / "modes")]
    module.__package__ = package
    sys.modules[package] = module
    importlib.invalidate_caches()
    return package


def load_mode(game_dir: Path, name: str, package: str | None = None) -> type[Mode]:
    """Find the ``Mode`` subclass for ``name`` in ``modes/<name>/mode.py``."""
    package = package or modes_package(game_dir)
    path = game_dir / "modes" / name / "mode.py"
    if not path.is_file():
        for old in (game_dir / "modes" / name / f"{name}.py", game_dir / "modes" / f"{name}.py"):
            if old.is_file():
                raise ConfigError(
                    f"modes: {name}: a mode's main file is mode.py: rename {old} to {path}"
                )
        raise ConfigError(f"modes: {name}: no {path}")
    module_name = f"{package}.{name}.mode"
    module = importlib.import_module(module_name)
    found = [
        obj
        for obj in vars(module).values()
        if isinstance(obj, type) and issubclass(obj, Mode) and obj.__module__ == module.__name__
    ]
    match [cls for cls in found if cls.name == name], found:
        case [mode_class], _:
            return mode_class
        case [], [mode_class]:
            raise ConfigError(
                f"modes: {name}: {path} defines {mode_class.__name__}, whose mode name is "
                f"{mode_class.name!r}. Rename the class or set name = {name!r}."
            )
        case _:
            raise ConfigError(
                f"modes: {name}: expected one Mode subclass named for the mode in {path}"
            )
