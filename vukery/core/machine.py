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
from pathlib import Path
from typing import Any, Self, cast

from vukery.core.auditor import Auditor
from vukery.core.balls_home import Balls
from vukery.core.chance import MachineRandom
from vukery.core.clock import Clock, RealClock
from vukery.core.config import GameConfig, load_game_config
from vukery.core.devices import create_devices
from vukery.core.errors import ConfigError
from vukery.core.events import EventManager
from vukery.core.hosting import (
    Hosting,
    create_platform,
    create_system11,
    start_platform,
    stop_platform,
)
from vukery.core.mode_loading import load_modes
from vukery.core.modes import Mode, ModeController
from vukery.core.recording import Recorder
from vukery.core.serial_ports import serial_ports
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
from vukery.platforms.simulated import SimulatedPlatform
from vukery.prompt import PromptServer


class _Made(Hosting, Balls):
    """A machine's parts, made from its config: nothing runs yet."""

    def __init__(
        self,
        config: GameConfig,
        clock: Clock | None = None,
        hardware: bool = False,
        dashboard: bool = False,
    ):
        self.config = config
        self._state(hardware)
        self._core(clock)
        try:
            self._parts(dashboard)
        except BaseException:
            if clock is None:  # the loop is ours: don't leave it (and its sockets) open
                self.loop.close()
            raise

    @classmethod
    def from_folder(cls, game_dir: Path, env: str | None = None, **options: Any) -> Self:
        """The machine in ``game_dir``, its config for ``env``; ``options`` are the
        constructor's (clock, hardware, dashboard)."""
        return cls(load_game_config(game_dir, env), **options)

    @property
    def _machine(self) -> Machine:
        """Itself, as the machine its parts are made for: a ``_Made`` is only ever one."""
        return cast("Machine", self)

    def _state(self, hardware: bool) -> None:
        self.environment = self.config.environment
        self.production = self.environment == "production"
        self.hardware = hardware
        self.is_shutting_down = False
        self.stopped = asyncio.Event()         # set by stop(), whoever calls it: vuk ends with it
        # a service runs it (vuk up's, vukery-os's), and starts it again
        self.is_service = False
        self.stopped_reason: str | None = None
        self.configure_logging("machine")

    def _core(self, clock: Clock | None) -> None:
        loop = clock.loop if clock else asyncio.new_event_loop()
        self.clock: Clock = clock or RealClock(loop)
        self.loop = self.clock.loop
        self.events = EventManager(self.loop)
        self.switches = SwitchController(self.events, self.clock)
        self.modes = ModeController(self._machine)
        self.shows = Shows(self._machine)
        self.game: Game | None = None
        self._devices()
        self._kept()

    def _devices(self) -> None:
        """Empty until the machine starts: ``create_devices`` fills them."""
        self.coils: dict[str, Coil] = {}
        self.lights: dict[str, Light] = {}
        self.light_groups: dict[str, LightGroup] = {}
        self.segment_displays: dict[str, SegmentDisplay] = {}
        self.switch_groups: dict[str, SwitchGroup] = {}
        self.ball_devices: dict[str, BallDevice] = {}
        self.flippers: dict[str, Flipper] = {}
        self.autofire_coils: dict[str, AutofireCoil] = {}
        self._ball_handling()

    def _ball_handling(self) -> None:
        self.ball_saves: dict[str, BallSave] = {}
        self.ball_holds: dict[str, BallHold] = {}
        self.multiballs: dict[str, Multiball] = {}
        self.drop_targets: dict[str, DropTarget] = {}
        self.drop_target_banks: dict[str, DropTargetBank] = {}
        playfield_config = PlayfieldConfig.from_yaml(self.config.section("playfields"))
        self.ball_search = BallSearch(playfield_config, self._machine)
        self.playfield = Playfield(self._machine, playfield_config.default_source_device)
        self.keyboard: dict[str, keyboard.Key] = {}

    def _kept(self) -> None:
        """What the machine keeps, and where."""
        # what the machine keeps (high scores…); specs use a temp folder
        self.data_dir = self.config.game_dir / "data"
        self._calls: dict[str, Any] = {}
        # the one source of chance for game code (specs fix it: game.random)
        self.random = MachineRandom()
        self.random.home = self.config.game_dir.resolve()
        # each game's inputs, for vuk over (vuk sets it under its own log folder)
        self.recordings_dir = self.config.game_dir / "log" / "recordings"
        self.recorder: Recorder | None = None

    def _parts(self, dashboard: bool) -> None:
        config = self.config
        self.variables = MachineVariables(
            self.events,
            self.clock,
            config.section("machine_vars"),
            lambda: self.data_dir,
        )
        self.settings = Settings(self.variables, config.section("settings"))
        # an operator's, starting from the game's
        self.settings.add(balls_per_game(int(config.section("game").get("balls_per_game", 3))))
        self.auditor = Auditor(self._machine, config.section("auditor"))
        self._platforms()
        self.sounds, self.media = _media(self._machine, dashboard)
        # what vuk with connects to (not in test: specs run the game themselves)
        self.prompt = PromptServer(self._machine)

    def _platforms(self) -> None:
        self.platform = create_platform(self._machine, self.hardware)
        self.unwired = (
            self.platform
            if isinstance(self.platform, SimulatedPlatform)
            else SimulatedPlatform(self._machine, simulate_balls=False)
        )
        self.system11 = create_system11(self._machine, self.platform)
        # the game's own boards (serial_ports:), opened as the machine starts, or not
        self.serial_ports = serial_ports(self.config.section("serial_ports"))

class Machine(_Made):
    """A pinball machine, real or simulated."""

    def not_wired(self) -> list[str]:
        """The switches, coils and lights the config says aren't wired yet."""
        devices = (*self.switches.switches.values(), *self.coils.values(), *self.lights.values())
        return [device.name for device in devices if not device.config.is_wired]

    def media_controllers(self) -> list[str]:
        """The displays that need a media controller: one per display in ``displays:``, or none.

        The config alone decides; there's no command-line switch.
        """
        return list(self.media.displays) if self.media is not None else []

    def will_play_sound(self) -> bool:
        """Whether there's anything to play: a file in assets/sounds/, or a sounds: entry."""
        return bool(self.sounds.sounds)

    # --- startup and shutdown

    async def start(self, wait_for_media: bool = False) -> None:
        """Get everything ready, then ``begin``. ``wait_for_media``: not until the media controllers
        have loaded the machine's sounds and pictures (whoever calls this starts them), so the
        music and the displays start together."""
        self.variables.load()   # data_dir is set by now (specs give a temporary one)
        await self._start_hardware()
        self._start_modes()
        await self._serve()
        self.events.post("init_done")
        self.events.post("machine_reset_phase_3")   # MPF's: devices reset (drop targets go up)
        if wait_for_media and self.media is not None and self.media.wait_until_loaded(self.begin):
            return
        self.begin()

    async def _start_hardware(self) -> None:
        """The boards, the game's own serial ports, and the devices as the boards found them."""
        await self.platform.initialize()
        await self._open_serial_ports()
        create_devices(self)
        self.auditor.start()
        dashboard.config(self)  # checks dashboard: playfield: names, whether or not vuk me runs
        await self.platform.soft_reset()
        start_platform(self)
        self.baseline_devices()
        for device in self.ball_devices.values():
            device.start()

    async def _open_serial_ports(self) -> None:
        if self.will_open_serial_ports():
            for port in self.serial_ports.values():
                await port.open(self)

    def _start_modes(self) -> None:
        """Its modes, their shows, and their scenes on the displays."""
        if self.config.platform == "development":
            self.fill_troughs()
        load_modes(self)
        self.shows.load(self.config.game_dir, list(self.modes.modes))
        for mode in self.modes.modes.values():
            self.shows.check_functions(sys.modules[type(mode).__module__])
            _media_of(self, mode)

    async def _serve(self) -> None:
        """The media server, vuk with's, and the recording vuk over plays: none in test."""
        if self.environment == "test":
            return
        if self.media is not None:
            await self.media.serve()
        await self.prompt.serve()
        self.recorder = Recorder(self, self.recordings_dir)
        self.recorder.start()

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
        self._let_go()
        self.events.stop()
        self.stopped.set()

    def _let_go(self) -> None:
        """The servers, the recording, the boards and the game's own serial ports."""
        if self.media is not None:
            self.media.stop()
        self.prompt.stop()
        if self.recorder is not None:
            self.recorder.stop()
        stop_platform(self)
        for port in self.serial_ports.values():
            port.close()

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


def _media_of(machine: Machine, mode: Mode) -> None:
    """A mode's scenes, on the displays, and vukery's own sounds its parts play."""
    machine.sounds.use_own(*mode.sounds_of_parts())
    if machine.media is not None:
        for function in mode.scenes_to_define():
            machine.media.define(scene_name(function), build(function), mode.name, mode.font)


def _media(machine: Machine, dashboard: bool) -> tuple[Sounds, MediaServer | None]:
    """The machine's sounds, and its media server: one runs when there's something to show or
    play (displays, sounds), or vuk me."""
    config = machine.config
    displays = {
        name: DisplayConfig.from_yaml(name, entry or {})
        for name, entry in config.section("displays").items()
    }
    port = int(config.section("media").get("port", protocol.DEFAULT_PORT))
    sounds = Sounds.load(
        config.game_dir,
        config.section("sound_system"),
        config.section("sounds"),
        config.section("sound_pools"),
    )
    font = config.section("media").get("font")
    if not (displays or dashboard or sounds.sounds):
        return sounds, None
    return sounds, MediaServer(machine, displays, port, None if font is None else str(font))
