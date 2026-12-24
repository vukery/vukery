# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/fast/communicators/net_neuron.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""FAST Neuron Serial Communicator.

Changes from MPF:
- Typed config (``config.io_loop`` holds ``IoBoardConfig`` objects).
- Switch changes go to ``host.switch_changed`` / ``host.sync_switch_states``
  instead of MPF's switch controller.
- I/O boards are always queried (MPF skipped it when no switches or coils
  were configured).
- Config and firmware errors raise vukery errors instead of ``AssertionError``.
"""

from typing import NamedTuple

from packaging import version

from vukery.core.errors import ConfigError, HardwareError
from vukery.core.util import Util
from vukery.platforms.fast.communicators.base import FastSerialCommunicator
from vukery.platforms.fast.fast_io_board import FastIoBoard
from vukery.platforms.fast.fast_driver import FastDriverConfig
from vukery.platforms.fast.fast_switch import FASTSwitch
from vukery.platforms.fast.fast_driver import FASTDriver
from vukery.platforms.fast import fast_defines


class _Node(NamedTuple):
    """An I/O board, as an NN: message says it is."""

    node_id: int
    model: str
    fw: str
    dr: int
    sw: int


def _node(msg):
    node_id, model, fw, dr, sw, _, _, _, _, _, _ = msg.split(',')
    model = model.strip('\x00').strip()

    # Remove the revision dash if it's there
    model = ('-').join(model.split('-')[:3])
    return _Node(Util.hex_string_to_int(node_id), model, fw, Util.hex_string_to_int(dr),
                 Util.hex_string_to_int(sw))


def _tracked(devices, number):
    """The switch or driver with this (hex) number, or None if there's none."""
    try:
        return devices[int(number, 16)]
    except IndexError:
        return None


def _switch_states(raw_switch_data):
    """Each switch's state, by number, from a hex dump of them, 8 a byte."""
    return {
        (offset * 8) + i: 1 if byte & (2**i) else 0
        for offset, byte in enumerate(bytearray.fromhex(raw_switch_data))
        for i in range(8)
    }


class _Starting(FastSerialCommunicator):

    """The Neuron's switches and drivers, and the messages that set it up and check its loop."""

    MIN_FW = version.parse('2.06')

    IO_MIN_FW = version.parse('1.09')

    MAX_IO_BOARDS = 9

    MAX_SWITCHES = 104

    MAX_DRIVERS = 48

    IGNORED_MESSAGES = ['WD:P', 'TL:P']

    TRIGGER_CMD = 'TL'

    DRIVER_CMD = 'DL'

    SWITCH_CMD = 'SL'

    async def init(self):
        """Initialize the hardware switches and drivers."""
        self.create_switches()
        self.create_drivers()

        # Loop here until we get a response
        await self.send_and_wait_for_response_processed('ID:', 'ID:', max_retries=-1)
        await self.configure_hardware()

        # Force expire the watchdog since who knows what state the board is in?
        self.send_and_forget('WD:1')
        await self.query_io_boards()

    async def configure_hardware(self):
        """Send the hardware configuration command."""
        await self.send_and_wait_for_response_processed(
            f'CH:{fast_defines.HARDWARE_KEY[self.platform.machine_type]},FF', 'CH:')

    def create_switches(self):
        """Track switches for the FAST loop.

        Neuron tracks all switches regardless of how many are connected.
        """
        for i in range(self.MAX_SWITCHES):
            self.switches.append(FASTSwitch(self, i))

    def create_drivers(self):
        """Track drivers for the FAST loop.

        Neuron tracks all drivers regardless of how many are connected.
        """
        for i in range(self.MAX_DRIVERS):
            self.drivers.append(FASTDriver(self, i))

    async def clear_board_serial_buffer(self):
        """Clear out the serial buffer."""

    def _process_boot_message(self, msg):
        """Reset the NET CPU."""
        del msg
        self.log.info("Resetting NET Processor...")

    def _process_reboot_done(self, msg):
        del msg
        self.log.info("Processor reset complete.")

    def _process_ch(self, msg):
        if msg == 'F':
            raise HardwareError("Could not configure hardware. Check your FAST config.")

        self.done_processing_msg_response()

    async def query_io_boards(self):
        """Walk through the I/O boards in the config to verify the physical boards match the config."""
        current_node = 0
        while current_node < len(self.config.io_loop):
            await self.send_and_wait_for_response_processed('NN:{:02X}'.format(current_node), 'NN:')
            # Only move on once this node registered (a failed response is retried)
            if current_node + 1 >= len(self.platform.io_boards):
                current_node += 1

    def _process_nn(self, msg):
        if msg == 'F':  # NN:F
            return  # TODO now what?

        node = _node(msg)
        name = self.io_loop[node.node_id]

        # vukery: it stops here, saying which: its switches and coils have nowhere to go
        if not node.model or node.model == '!Node Not Found!':
            raise HardwareError(f"No I/O board found at position {node.node_id} of the loop, where {name} "
                                "should be. Check its cable connections and power")

        if node.node_id not in self.platform.io_boards:
            self._register_io_board(node, name)
        self.done_processing_msg_response()

    def _register_io_board(self, node, name):
        """A board in the loop, if it's the model the config says, after the boards before it."""
        model_string_from_config = ('-').join(self.config.io_loop[name].model.split('-')[:3]).upper()
        if node.model != model_string_from_config:
            raise ConfigError(f"I/O board config error. Board {node.node_id} is reporting as model {node.model}, "
                              f"but the config file says it's model {model_string_from_config}")

        before = [self.platform.io_boards[i] for i in range(node.node_id)]
        self.platform.register_io_board(FastIoBoard(
            communicator=self, name=name, node_id=node.node_id, model=node.model, firmware_version=node.fw,
            switch_count=node.sw, driver_count=node.dr,
            start_switch=sum(board.switch_count for board in before),
            start_driver=sum(board.driver_count for board in before),
        ))
        self.log.info('Registered I/O Board %s: Model: %s, Firmware: %s, Switches: %s, Drivers: %s',
                      node.node_id, node.model, node.fw, node.sw, node.dr)
        self._check_io_firmware(node)

    def _check_io_firmware(self, node):
        min_fw = self.IO_MIN_FW  # TODO move to IO board class
        if min_fw > version.parse(node.fw):
            self.log.critical("Firmware version mismatch. vukery requires the I/O boards "
                              "to be firmware %s, but your Board %s (%s) is firmware %s",
                              min_fw, node.node_id, node.model, node.fw)
            raise HardwareError("Exiting due to I/O board firmware mismatch")


class FastNetNeuronCommunicator(_Starting):

    """Serial communicator for the Neuron board."""

    def __init__(self, platform, processor, config):
        """Initialize the Neuron controller."""
        super().__init__(platform, processor, config)

        self.io_loop = config.board_names_in_order()  # names, by position in the loop
        if len(self.io_loop) > self.MAX_IO_BOARDS:
            raise ConfigError(f"The {type(self).__name__} supports {self.MAX_IO_BOARDS} I/O boards, "
                              f"but {len(self.io_loop)} are configured.")
        self.switches, self.drivers = list(), list()

        self.message_processors |= {
            'SA:': self._process_sa,
            'CH:': self._process_ch,
            '!B:': self._process_boot_message,
            '\x11\x11!': self._process_reboot_done,
            'NN:': self._process_nn,
            f'{self.DRIVER_CMD}:': self.process_driver_config_msg,
            f'{self.SWITCH_CMD}:': self.process_switch_config_msg,
            f'/{self.SWITCH_CMD[-1]}:': self._process_switch_open,
            f'-{self.SWITCH_CMD[-1]}:': self._process_switch_closed,
        }

    async def soft_reset(self, **kwargs):
        """Reset the NET processor."""
        del kwargs
        await self.reset_switches()
        await self.reset_drivers()
        await self.platform.get_hw_switch_states(query_hw=True)

    async def reset_switches(self):
        """Query the NET processor to get a list of switches and their configurations.

        Compare that to how they should be configured, and send new configuration
        commands for any that are different.
        """
        for switch in self.switches:
            await self.send_and_wait_for_response_processed(
                f'{self.SWITCH_CMD}:{switch.hw_number}', f'{self.SWITCH_CMD}:{switch.hw_number}')

        self.platform.switches_initialized = True

    async def reset_drivers(self):
        """Query the NET processor to get a list of drivers and their configurations.

        Compare that to how they should be configured, and send new configuration
        commands for any that are different.
        """
        for driver in self.drivers:
            await self.send_and_wait_for_response_processed(
                f'{self.DRIVER_CMD}:{Util.int_to_hex_string(driver.number)}', f"{self.DRIVER_CMD}:")

        self.platform.drivers_initialized = True

    def process_driver_config_msg(self, msg):
        """Handle an incoming DL/DN: message."""
        if msg == 'P':
            self.done_processing_msg_response()
            return

        # From here we know it's a config response
        current_hw_driver_config = FastDriverConfig(*msg.split(','))
        driver_obj = _tracked(self.drivers, current_hw_driver_config.number)
        if driver_obj is None:
            return  # we might get a config for a driver that doesn't exist, no worries

        if driver_obj.current_driver_config != current_hw_driver_config:
            driver_obj.send_config_to_driver()
        else:
            self.done_processing_msg_response()

    def process_switch_config_msg(self, msg):
        """Incoming SL:<switch_id>,<mode>,<debounce_close>,<debounce_open> message."""
        if msg == 'P':  # SL:P
            self.done_processing_msg_response()
            return

        switch, mode, debounce_close, debounce_open = msg.split(',')
        switch_obj = _tracked(self.switches, switch)
        if switch_obj is None:  # Neuron tracks 104 switches regardless of how many are connected
            return

        if (switch_obj.current_hw_config.mode != mode or
                switch_obj.current_hw_config.debounce_close != debounce_close or
                switch_obj.current_hw_config.debounce_open != debounce_open):
            switch_obj.send_config_to_switch()
        else:
            self.done_processing_msg_response()

    async def update_switches_from_hardware(self):
        """Process an SA: message and update switch states."""
        await self.send_and_wait_for_response_processed('SA:', 'SA:')

    def _process_sa(self, msg):
        if not self.platform.switches_initialized:
            return

        _, raw_switch_data = msg.split(',')
        self.platform.hw_switch_data = _switch_states(raw_switch_data)
        self.update_switches_from_hw_data()
        self.done_processing_msg_response()

    def update_switches_from_hw_data(self):
        """Send the latest full switch dump (raw states) to the host."""
        self.host.sync_switch_states(self.platform, self.platform.hw_switch_data)
        self.platform.new_switch_data.set()  # Signal that we have new switch data

    def _process_switch_open(self, msg):
        """Process local switch open (logical state)."""
        self.host.switch_changed(self.platform, int(msg, 16), 0)

    def _process_switch_closed(self, msg):
        """Process local switch closed (logical state)."""
        self.host.switch_changed(self.platform, int(msg, 16), 1)

    def stopping(self):
        """Stop the Neuron processor and disable the watchdog."""
        self.send_and_forget('WD:1')
