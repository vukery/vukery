# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/fast/fast.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""FAST hardware platform: Nano and Neuron controllers, and Retro (System 11, WPC).

Changes from MPF (trimmed to what vukery supports):
- The NET port (Nano, Neuron and Retro ``sys11`` / ``wpc89`` / ``wpc95`` controllers)
  and the Nano's RGB port. EXP (Neuron expansion boards) comes next. Audio, DMD,
  segment displays, servos, steppers and shakers are gone.
- Matrix lamps (``subtype: matrix``, ``L1:`` on Retro) and GI strings
  (``subtype: gi``, ``GI:`` on Retro) alongside LEDs.
- For System 11's A/C relay, use vukery's ``system11:`` section (``system11.py``
  overlay), not MPF's inheritance of ``System11OverlayPlatform`` by FAST.
- Built from a ``PlatformHost`` and a typed ``FastConfig`` instead of MPF's
  ``machine``. Lifecycle is explicit methods the host calls (``initialize``,
  ``soft_reset``, ``start``, ``stop``) instead of init-phase events.
- ``platform_settings`` for switches and coils get their FAST defaults here
  (MPF did that in its config validator).
- Port auto-detection (``port: auto``) finds the NET and RGB ports by USB ID
  and an ``ID:`` handshake before connecting.
"""

import asyncio
from dataclasses import replace

from vukery.core.errors import ConfigError, HardwareError
from vukery.core.log import Logs
from vukery.core.util import Util
from vukery.platforms.fast import fast_defines
from vukery.platforms.fast.communicators.net_nano import FastNetNanoCommunicator
from vukery.platforms.fast.communicators.net_neuron import FastNetNeuronCommunicator
from vukery.platforms.fast.communicators.net_retro import FastNetRetroCommunicator
from vukery.platforms.fast.communicators.rgb import FastRgbCommunicator
from vukery.platforms.fast.config import FastConfig
from vukery.platforms.fast.fast_driver import FASTDriver
from vukery.platforms.fast.fast_gi import FASTGIString
from vukery.platforms.fast.fast_io_board import FastIoBoard
from vukery.platforms.fast.fast_led import FASTRGBLED, FASTLEDChannel
from vukery.platforms.fast.fast_light import FASTMatrixLight
from vukery.platforms.fast.fast_port_detector import FastPortDetector
from vukery.platforms.fast.fast_switch import FASTSwitch
from vukery.platforms.interfaces import (
    DriverConfig,
    DriverSettings,
    PlatformHost,
    SwitchConfig,
    SwitchSettings,
)

SWITCH_PLATFORM_SETTINGS = {'debounce_open': None, 'debounce_close': None}
COIL_PLATFORM_SETTINGS = {'recycle_ms': None, 'pwm2_ms': None}


class _Connecting(Logs):

    """The FAST controller's ports and boards: connecting, starting and stopping them."""

    features = {'tickless': True, 'max_pulse': 25500}

    def __init__(self, host: PlatformHost, config: FastConfig):
        """Initialize FAST hardware platform."""
        self.host, self.config = host, config
        self.configure_logging("fast", config.debug)

        if config.net is None:
            raise ConfigError("fast: needs a net: section")
        self.machine_type = config.net.controller

        self.serial_connections, self.fast_rgb_leds = dict(), dict()
        self.exp_boards_by_name = dict()  # filled in by the EXP port (stage 3)
        # new_switch_data: used to signal when we have updated switch data
        self.hw_switch_data, self.new_switch_data = {i: 0 for i in range(112)}, asyncio.Event()
        self.io_boards, self.io_boards_by_name = dict(), dict()  # FastIoBoards, by node_id and by name
        self.switches_initialized, self.drivers_initialized = False, False

    @property
    def is_retro(self) -> bool:
        """Whether this controller is a FAST Retro (``sys11``, ``wpc89`` or ``wpc95``)."""
        return self.machine_type in ('sys11', 'wpc89', 'wpc95')

    def get_info_string(self):
        """Dump info strings about boards."""
        info_string = ""

        for port in sorted(self.serial_connections.keys()):
            info_string += f"{port.upper()}: {self.serial_connections[port].remote_model} " + \
                f"v{self.serial_connections[port].remote_firmware}\n"

        info_string += "\nI/O Boards:\n"
        for board in self.io_boards.values():
            info_string += board.get_description_string() + "\n"
        return info_string

    async def initialize(self):
        """Connect to every configured port and run each board's startup handshake."""
        await self._connect_to_hardware()

    async def soft_reset(self):
        """Soft reset the FAST controller.

        Used to reset / sync / verify all hardware configurations. This command does not perform a
        hard reset of the boards, rather it queries the boards for their current configuration and
        reapplies (with warnings) any configs that are out of sync.
        """
        self.debug_log("Soft resetting FAST platform.")
        for comm in self.serial_connections.values():
            await comm.soft_reset()

    def start(self):
        """Start the watchdog and periodic tasks. Called once switches and drivers are configured."""
        for comm in self.serial_connections.values():
            comm.start_watchdog()
            comm.start_tasks()

    def stop(self):
        """Stop the platform: expire the watchdog (coils off) and close the ports."""
        for conn in self.serial_connections.values():
            conn.stopping()
            conn.cancel_tasks()

        for connection in self.serial_connections.values():
            connection.stop()

        self.serial_connections = dict()

    def __repr__(self):
        """Return str representation."""
        return '[FAST Platform Interface]'

    def register_io_board(self, board: FastIoBoard):
        """Register a FAST I/O Board."""
        if board.node_id in self.io_boards:
            raise HardwareError("Duplicate node_id")
        self.io_boards[board.node_id] = board
        self.io_boards_by_name[board.name] = board

    async def _connect_to_hardware(self):
        await self._resolve_auto_ports()
        await self._connect('net', self._net_communicator())
        if self.config.rgb:
            await self._connect('rgb', FastRgbCommunicator(platform=self, processor='rgb', config=self.config.rgb))

    def _net_communicator(self):
        net = self.config.net
        if self.is_retro:
            return FastNetRetroCommunicator(platform=self, processor='net', config=net)
        if net.controller == 'neuron':
            return FastNetNeuronCommunicator(platform=self, processor='net', config=net)
        return FastNetNanoCommunicator(platform=self, processor='net', config=net)

    async def _connect(self, name, communicator):
        await communicator.connect()
        self.serial_connections[name] = communicator  # registered before init, so stop() closes it on failure
        await communicator.init()

    async def _resolve_auto_ports(self):
        """Replace ``port: auto`` with the detected port for each connection that uses it."""
        connections = {name: section for name, section in (('net', self.config.net), ('rgb', self.config.rgb))
                       if section is not None}
        auto = [name for name, section in connections.items() if 'auto' in section.port]
        if not auto:
            return

        found = await self._detect(connections, auto)
        missing = [name for name in auto if name not in found]
        if missing:
            raise HardwareError(f"Couldn't find the FAST {', '.join(m.upper() for m in missing)} port(s). "
                                "Is the controller connected and powered? You can also set the port in "
                                "the fast: section of your config.")

        self.config = replace(self.config, **{
            name: replace(connections[name], port=[found[name]]) for name in auto})

    async def _detect(self, connections, auto):
        """The ports of the connections that are ``auto``: {name: port}."""
        hardcoded = [port for section in connections.values() for port in section.port if port != 'auto']
        bauds = {name: connections[name].baud for name in auto}
        return await FastPortDetector(self, auto, hardcoded, bauds).detect_ports()

    async def get_hw_switch_states(self, query_hw=False):
        """Return a dict of hw switch states.

        If query_hw is True, will re-query the hardware for the current switch states. Otherwise it will just return
        the last cached value.
        """
        # If the switches have not been initialized then their states are garbage, so don't bother
        if self.switches_initialized and query_hw:
            self.new_switch_data.clear()
            await self.serial_connections['net'].update_switches_from_hardware()
            await self.new_switch_data.wait()  # Wait here until we have updated switch data

        return self.hw_switch_data


class _Numbering(_Connecting):

    """Switches and drivers, by the numbers a config gives them."""

    def _board(self, name, missing):
        try:
            return self.io_boards_by_name[name]
        except KeyError:
            raise ConfigError(missing)

    def _require_net(self, what):
        if not self.serial_connections.get('net'):
            raise HardwareError(f'A request was made to configure a FAST {what}, but no connection to a NET '
                                'processor is available')

    def _parse_driver_number(self, number):
        try:
            board_str, driver_str = number.split("-")
        except ValueError:  # If there's no dash, assume it's a driver number
            return int(number, 16)

        board = self._board(board_str, f"I/O Board {board_str} does not exist for driver {number}")
        return self._driver_index(board, int(driver_str))

    def _driver_index(self, board, driver):
        if board.driver_count <= driver:
            raise ConfigError(f"I/O Board {board} only has drivers 0-{board.driver_count - 1}. "
                              f"Driver value {driver} is not valid.")

        index = board.start_driver + driver
        if index + 1 > self.serial_connections['net'].MAX_DRIVERS:
            raise ConfigError(
                f"I/O Board {board} driver {driver} is out of range. This would be driver {index + 1} "
                f"but this platform supports a max of {self.serial_connections['net'].MAX_DRIVERS} drivers.")
        return index

    def configure_driver(self, config: DriverConfig, number: str, platform_settings: dict | None = None) -> FASTDriver:
        """Configure a driver."""
        self._require_net('driver')
        if not number:
            raise ConfigError("Driver needs a number")

        index = self._driver_index_for(number)
        driver = self.serial_connections['net'].drivers[index]  # contains all drivers on the board
        driver.set_initial_config(config, {**COIL_PLATFORM_SETTINGS, **(platform_settings or {})})
        return driver

    def _driver_index_for(self, number):
        """A driver's 0-based index: Retro's driver map on Retro, FAST numbering otherwise."""
        if self.is_retro:
            try:
                return int(fast_defines.RETRO_DRIVER_MAP[str(number).upper()], 16)
            except KeyError:
                raise ConfigError(f"Could not find Retro driver {number}") from None
        return self._parse_driver_number(str(number))

    def _parse_switch_number(self, number):
        try:
            board_str, switch_str = number.split("-")
        except ValueError as e:
            return self._plain_switch_number(number, e)

        board = self._board(board_str, f"Board {board_str} does not exist for switch {number}")
        switch = int(switch_str)
        if board.switch_count <= switch:
            raise ConfigError(f"Board {board} only has switches 0-{board.switch_count - 1}. "
                              f"Switch value {switch} is not valid.")

        return Util.int_to_hex_string(board.start_switch + switch)

    def _plain_switch_number(self, number, error):
        """A switch numbered across every board, as hex: one of the switches found."""
        total_switches = sum(board_obj.switch_count for board_obj in self.io_boards.values())
        index = Util.int_to_hex_string(number)
        if int(index, 16) >= total_switches:
            raise ConfigError(f"Switch {int(index, 16)} does not exist. Only "
                              f"{total_switches} switches found. Switch number: {number}") from error
        return index

    def configure_switch(self, number: str, config: SwitchConfig, platform_settings: dict | None = None) -> FASTSwitch:
        """Configure the switch object for a FAST Pinball controller."""
        if not number:
            raise ConfigError("Switch needs a number")
        self._require_net('switch')

        number = self._switch_number_for(number, config)

        switch = self.serial_connections['net'].switches[int(number, 16)]
        switch.set_initial_config(config, {**SWITCH_PLATFORM_SETTINGS, **(platform_settings or {})})
        return switch

    def _switch_number_for(self, number, config):
        """A switch's hex number: Retro's switch map on Retro, FAST numbering otherwise."""
        if self.is_retro:
            try:
                return fast_defines.RETRO_SWITCH_MAP[str(number).upper()]
            except KeyError:
                raise ConfigError(f"Could not find switch {number}") from None
        try:
            return self._parse_switch_number(str(number))
        except ValueError:
            raise ConfigError(f"Could not parse switch number {config.name}/{number}. Seems "
                              "to be not a valid switch number for the FAST platform.") from None


class _Lights(_Numbering):

    """Matrix lamps, GI strings and RGB LEDs on a FAST controller."""

    def configure_light(self, number, subtype=None, config=None, platform_settings=None):
        """Configure a light channel: LED (``97-0``), matrix lamp (``matrix``) or GI (``gi``)."""
        del config, platform_settings
        match subtype:
            case "gi":
                return self._configure_gi(number)
            case "matrix":
                return self._configure_matrix_light(number)
            case None | "led":
                return self._configure_led(number)
            case _:
                raise ConfigError(
                    f"FAST: light subtype {subtype!r} isn't supported (led, matrix or gi)"
                )

    def _configure_gi(self, number) -> FASTGIString:
        """One GI string on the NET port (``number`` is its hex address, e.g. ``00``)."""
        self._require_net('GI string')
        fade_ms = int(1 / self.config.net.gi_hz * 1000)
        return FASTGIString(number, self, fade_ms)

    def _configure_matrix_light(self, number) -> FASTMatrixLight:
        """One matrix lamp on the NET port (``number`` is its hex address, e.g. ``23``)."""
        self._require_net('matrix light')
        fade_ms = int(1 / self.config.net.lamp_hz * 1000)
        return FASTMatrixLight(number, self, fade_ms)

    def _configure_led(self, number) -> FASTLEDChannel:
        """One channel of an LED (``number`` like ``"97-0"``: LED 0x97, channel 0)."""
        parts, channel = number.lower().rsplit('-', 1)
        parts = parts.split('-')
        if parts[0] in self.exp_boards_by_name or int(parts[0]) > 255:
            raise ConfigError(
                f"FAST: LED {number} is on an expansion board, which isn't supported yet"
            )

        return self._led_channel(self._led_number(parts), channel)

    def _led_number(self, parts):
        try:
            return self.port_idx_to_hex(parts[0], parts[1], 64)
        except IndexError:
            return f'{int(parts[0]):02X}'

    def _led_channel(self, number, channel):
        if number not in self.fast_rgb_leds:
            self.fast_rgb_leds[number] = FASTRGBLED(number, self)
        fast_led_channel = FASTLEDChannel(self.fast_rgb_leds[number], channel)
        self.fast_rgb_leds[number].add_channel(int(channel), fast_led_channel)
        return fast_led_channel

    def port_idx_to_hex(self, port, device_num, devices_per_port, name=None):
        """Converts port number and LED index into the proper FAST hex number.

        port: the LED port number printed on the board. First port is 1. No zeros.
        device_num: LED position in the chain, First LED is 1. No zeros.
        devices_per_port: number of LEDs per port. Typically 32.
        name: used for config error logging

        Returns: FAST hex string for the LED
        """
        port, device_num = int(port), int(device_num)

        if device_num < 1:
            raise ConfigError(f"Device number {device_num} is not valid for device {name}. "
                              "The first device in the chain should be 1, not 0")

        if port < 1:
            raise ConfigError(f"Port {port} is not valid for device {device_num}")

        if device_num > devices_per_port:
            raise ConfigError(f"Device number {device_num} exceeds the number of devices per port "
                              f"({devices_per_port}) for LED {name}")

        port_offset = (port - 1) * devices_per_port
        return f'{(port_offset + device_num - 1):02X}'

    def parse_light_number_to_channels(self, number: str, subtype: str | None = None):
        """Turn a light ``number:`` into its channel numbers: 3 for an LED, 1 for matrix or GI.

        number: 15 --> Nano LED 15; 3-24 --> Nano LED port 3, LED 24 (both 1-based)
        matrix: L54 on Retro (or a lamp number); gi: G01 on Retro (or a string number)
        """
        match subtype:
            case "gi":
                return self._mapped_channel(number, fast_defines.RETRO_GI_MAP, "GI")
            case "matrix":
                return self._mapped_channel(number, fast_defines.RETRO_LIGHT_MAP, "light")
            case None | "led":
                return self._led_channels_for(number)
            case _:
                raise ConfigError(
                    f"FAST: light subtype {subtype!r} isn't supported (led, matrix or gi)"
                )

    def _led_channels_for(self, number) -> list[dict[str, str]]:
        """The three channel numbers of an RGB LED from its config ``number:``."""
        if '-' in str(number):
            parts = str(number).lower().split("-")
            index = int(self.port_idx_to_hex(parts[0], parts[1], 64), 16)
        else:
            index = int(number)
        return [{"number": f"{index}-{i}"} for i in range(3)]

    def _mapped_channel(self, number, table, what) -> list[dict[str, str]]:
        """One lamp or GI hex address as a channel list (Retro map, or hex number itself)."""
        if not self.is_retro:
            return [{"number": Util.int_to_hex_string(number)}]
        try:
            return [{"number": table[str(number).upper()]}]
        except KeyError:
            raise ConfigError(f"Could not find {what} {number}") from None


class FastHardwarePlatform(_Lights):

    """Platform class for the FAST Pinball hardware."""

    def set_pulse_on_hit_rule(self, enable_switch: SwitchSettings, coil: DriverSettings):
        """Set pulse on hit rule on driver.

        Pulses a driver when a switch is hit. When the switch is released the pulse continues. Typically used for
        autofire coils such as pop bumpers.

        FAST Driver Mode 10 or 70, depending on settings
        """
        coil.hw_driver.set_hardware_rule(None, enable_switch, coil)

    def set_delayed_pulse_on_hit_rule(self, enable_switch: SwitchSettings, coil: DriverSettings, delay_ms: int):
        """Pulse a driver when a switch is hit, after a delay. Typically used for kickbacks.

        FAST Driver Mode 30
        """
        coil.hw_driver.set_hardware_rule('30', enable_switch, coil, delay_ms=delay_ms)

    def set_pulse_on_hit_and_release_rule(self, enable_switch, coil):
        """Pulse on hit, cancel on release. The main coil of a dual-wound flipper without EOS.

        FAST Driver Mode 18 (with pwm2_power = 00)
        """
        coil.hold_settings = None
        coil.hw_driver.set_hardware_rule('18', enable_switch, coil)

    def set_pulse_on_hit_and_enable_and_release_rule(self, enable_switch: SwitchSettings, coil: DriverSettings):
        """Pulse on hit, then hold, until release. Single-wound flippers.

        FAST Driver Mode 18 (with pwm2_power != 00)
        """
        coil.hw_driver.set_hardware_rule('18', enable_switch, coil)

    def set_pulse_on_hit_and_release_and_disable_rule(self, enable_switch: SwitchSettings,
                                                      eos_switch: SwitchSettings, coil: DriverSettings,
                                                      repulse_settings=None):
        """Pulse on hit; stop on release or when EOS goes active. The main coil of a dual-wound flipper with EOS.

        FAST Driver Mode 75
        """
        del repulse_settings  # TODO do we want to implement software repulse?
        off_switch = eos_switch.hw_switch.hw_number
        coil.hw_driver.set_hardware_rule('75', enable_switch, coil, off_switch=off_switch)

    def set_pulse_on_hit_and_enable_and_release_and_disable_rule(self, enable_switch: SwitchSettings,
                                                                 eos_switch: SwitchSettings, coil: DriverSettings,
                                                                 repulse_settings=None):
        """Pulse on hit then hold; release disables; EOS switches to hold. Single-wound flippers with EOS.

        FAST Driver Mode 20
        """
        coil.hw_driver.set_hardware_rule('20', enable_switch, coil, eos_switch=eos_switch,
                                         repulse_settings=repulse_settings)

    def clear_hw_rule(self, switch, coil):
        """Clear a hardware rule."""
        self.debug_log("Clearing HW Rule for switch: %s, coils: %s",
                       switch.hw_switch.number, coil.hw_driver.number)

        # TODO: check that the rule is switch + coil and not another switch + this coil

        driver = coil.hw_driver

        driver.clear_autofire()
