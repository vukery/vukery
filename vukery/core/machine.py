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
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from vukery.core.auditor import Auditor
from vukery.core.balls_home import Balls
from vukery.core.chance import MachineRandom
from vukery.core.clock import Clock, RealClock
from vukery.core.config import GameConfig, load_game_config
from vukery.core.devices import create_devices
from vukery.core.errors import ConfigError
from vukery.core.events import EventManager
from vukery.core.mode_loading import load_modes
from vukery.core.modes import Mode, ModeController
from vukery.core.recording import Recorder
from vukery.core.serial_ports import GameSerialPort, serial_ports
from vukery.core.shows import Shows
from vukery.core.switches import SwitchController
from vukery.core.variables import MachineVariables, Settings, balls_per_game
from vukery.devices.ball_device import BallDevice
from vukery.devices.ball_hold import BallHold
from vukery.devices.ball_save import BallSave
from vukery.devices.ball_search import BallSearch, PlayfieldConfig
from vukery.devices.coil import STRENGTHS, Coil
from vukery.devices.drop_target import (
    DropTarget,
    DropTargetBank,
)
from vukery.devices.light import Light
from vukery.devices.light_group import LightGroup
from vukery.devices.multiball import Multiball
from vukery.devices.playfield import Playfield
from vukery.devices.rules import AutofireCoil, Flipper
from vukery.devices.segment_display import SegmentDisplay
from vukery.devices.switch_group import SwitchGroup
from vukery.media import dashboard, keyboard, protocol
from vukery.media.scenes import build, scene_name
from vukery.media.server import DisplayConfig, MediaServer
from vukery.media.sounds import Sounds
from vukery.modes.game import Game
from vukery.platforms.interfaces import SerialPortInfo
from vukery.platforms.simulated import SimulatedPlatform
from vukery.prompt import PromptServer


class Machine(Balls):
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
        create_devices(self)
        self.auditor.start()
        dashboard.config(self)  # checks dashboard: playfield: names, whether or not vuk me runs
        await self.platform.soft_reset()
        self.platform.start()
        self.baseline_devices()
        for device in self.ball_devices.values():
            device.start()
        if self.config.platform == "development":
            self.fill_troughs()
        load_modes(self)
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

    @property
    def is_maintenance_enabled(self) -> bool:
        """``maintenance: enabled``: by default on in production and test, off in development."""
        return bool(
            self.config.section("maintenance").get("is_enabled", self.environment != "development")
        )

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


