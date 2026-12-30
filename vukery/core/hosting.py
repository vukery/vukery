"""The machine's side of its platforms: which one runs it, where an unwired part is, the
game's own serial ports, and the services a platform asks for (``PlatformHost``)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from vukery.core.errors import ConfigError
from vukery.core.serial_ports import GameSerialPort
from vukery.platforms.interfaces import SerialPortInfo
from vukery.platforms.simulated import SimulatedPlatform

if TYPE_CHECKING:
    from vukery.core.clock import Clock
    from vukery.core.machine import Machine
    from vukery.core.switches import SwitchController


def create_platform(machine: Machine, hardware: bool) -> Any:
    """The platform ``hardware: platform:`` names, if this environment may use it."""
    name = machine.config.platform
    match name:
        case "development" | "test":
            return SimulatedPlatform(machine, simulate_balls=name == "development")
        case "fast" | "cobrapin":
            _check_hardware(name, machine.environment, hardware)
            return _hardware(machine, name)
        case _:
            raise ConfigError(
                f"hardware: platform: {name!r} isn't supported "
                "(development, test, fast or cobrapin)"
            )


def _check_hardware(name: str, environment: str, hardware: bool) -> None:
    """Real hardware: never in test, and in development only with --hardware."""
    if environment == "test":
        raise ConfigError(
            f"The test environment never uses real hardware (hardware: platform: {name})"
        )
    if environment == "development" and not hardware:
        raise ConfigError("Real hardware in development needs --hardware")


def _hardware(machine: Machine, name: str) -> Any:
    """FAST's or the CobraPin's platform, imported only when a machine has one."""
    section = machine.config.section(name)
    if name == "fast":
        from vukery.platforms.fast.config import FastConfig
        from vukery.platforms.fast.fast import FastHardwarePlatform

        return FastHardwarePlatform(machine, FastConfig.from_yaml(section))
    from vukery.platforms.cobrapin.cobrapin import CobraPinPlatform
    from vukery.platforms.cobrapin.config import CobraPinConfig

    return CobraPinPlatform(machine, CobraPinConfig.from_yaml(section))


def create_system11(machine: Machine, platform: Any) -> Any:
    """The System 11 A/C relay overlay when ``system11:`` is set on FAST, else ``None``.

    Simulated platforms (development and test) ignore ``system11:`` as they do ``fast:``.
    """
    section = machine.config.section("system11")
    if not section or isinstance(platform, SimulatedPlatform):
        return None

    from vukery.platforms.fast.fast import FastHardwarePlatform
    from vukery.platforms.system11 import System11Config, System11OverlayPlatform

    if not isinstance(platform, FastHardwarePlatform):
        raise ConfigError(
            "system11: needs hardware: platform: fast (the A/C relay overlay runs on FAST)"
        )
    return System11OverlayPlatform(machine, System11Config.from_yaml(section), platform)


def start_platform(machine: Machine) -> None:
    """Start the platform's watchdogs and tasks, then the System 11 overlay if there is one."""
    machine.platform.start()
    if machine.system11 is not None:
        machine.system11.start(machine.events, machine.coils, machine.switches)


def stop_platform(machine: Machine) -> None:
    """Stop the System 11 overlay first (so it stops switching the relay), then the platform."""
    if machine.system11 is not None:
        machine.system11.stop()
    machine.platform.stop()


class Hosting:
    """What a platform asks the machine for, and what the machine asks of its platform."""

    environment: str
    hardware: bool
    clock: Clock
    loop: asyncio.AbstractEventLoop
    switches: SwitchController
    platform: Any
    system11: Any
    unwired: Any
    serial_ports: dict[str, GameSerialPort]
    _calls: dict[str, Any]

    def platform_for(self, *devices: Any) -> Any:
        """Where a device's hardware rules run: the System 11 overlay if there is one, else the
        platform, or the stand-in for what isn't wired yet (``is_wired: false``), which keeps its
        state and reaches no hardware. A rule that needs one unwired part is the stand-in's too:
        half a flipper on the boards is worse than none."""
        wired = all(device is None or device.config.is_wired for device in devices)
        if not wired:
            return self.unwired
        return self.system11 or self.platform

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

    def is_platform_simulated(self) -> bool:
        """The development or test platform: switches can be set from code and from vuk me."""
        return isinstance(self.platform, SimulatedPlatform)

    def will_platform_simulate_balls(self) -> bool:
        return isinstance(self.platform, SimulatedPlatform) and self.platform.simulate_balls

    def set_switch(self, name: str, state: int) -> None:
        """Change a switch as the hardware would. Only on the simulated platforms."""
        if not isinstance(self.platform, SimulatedPlatform):
            raise ConfigError(
                "Switches can only be set by code on the development and test platforms"
            )
        self.platform.set_switch(self.switches[name].config.number, state)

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
