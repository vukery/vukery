# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/fast/fast_driver.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""A driver/coil in the FAST platform."""
from vukery.core.log import get_logger
from copy import copy
from dataclasses import dataclass

from vukery.core.errors import ConfigError, HardwareError
from vukery.core.util import Util
from vukery.platforms.fast.communicators.base import FastSerialCommunicator
from vukery.platforms.interfaces import DriverConfig, HoldSettings, PulseSettings



@dataclass
class FastDriverConfig:

    """Class for FAST hardware driver configuration."""

    number: str
    trigger: str
    switch_id: str
    mode: str
    param1: str
    param2: str
    param3: str
    param4: str
    param5: str


class _Configuring:

    """A driver connected to a FAST Controller, and its configuration from MPF's."""

    __slots__ = ["log", "communicator", "number", "hw_number", "autofire_config", "baseline_driver_config",
                 "config", "current_driver_config", "mode_param_mapping", "platform_settings"]

    def __init__(self, communicator: FastSerialCommunicator, hw_number: int) -> None:
        """Initialize the driver object.

        This is called once for each physical driver on the connected hardware,
        regardless of whether it's configured in MPF.
        """
        self.log = get_logger('fast.driver')
        self.communicator = communicator
        self.number = hw_number  # must be int to work with the rest of MPF
        self.hw_number = Util.int_to_hex_string(hw_number)  # hex version the FAST hw actually uses
        self.config = None
        self.autofire_config = None
        self.platform_settings = dict()

        self.baseline_driver_config = FastDriverConfig(number=self.hw_number, trigger='00',
                                                       switch_id='00', mode='00',
                                                       param1='00', param2='00', param3='00',
                                                       param4='00', param5='00')
        self.current_driver_config = self.baseline_driver_config

        self.mode_param_mapping = {
            '10': ['pwm1_ms', 'pwm1_power', 'pwm2_ms', 'pwm2_power', 'recycle_ms'],
            '12': ['pwm1_ms', 'pwm1_power', 'pwm2_ms', 'pwm2_power', 'kick_ms'],
            '18': ['pwm1_ms', 'pwm1_power', 'pwm2_power', 'recycle_ms', None],
            '20': ['off_switch', 'pwm1_ms', 'pwm1_power', 'pwm2_power', 'rest_ms'],
            '25': ['relay_on_report_ms', 'relay_off_report_ms'],
            '30': ['delay_ms_x10', 'pwm1_ms', 'pwm2_ms', 'pwm2_power', 'recycle_ms'],
            '70': ['pwm1_ms', 'pwm1_power', 'pwm2_ms_x100', 'pwm2_power', 'recycle_ms'],
            '75': ['off_switch', 'pwm1_ms', 'pwm2_ms_x100', 'pwm2_power', 'recycle_ms'],
        }

    def set_initial_config(self, mpf_config: DriverConfig, platform_settings):
        """Sets the initial config for this driver based on the MPF config.

        Parameters
        ----------
            mpf_config: DriverConfig instance which holds the MPF DriverConfig settings
                for this driver from the config file. This already incorporates
                any machine-wide defaults, etc. so it's ready to go.
            platform_settings: FastDriverConfig instance which holds any platform_settings:
                entries for this driver from the config file.

        This method does not actually write the config to the driver. Is just figures out
            what the FastDriverConfig should be.

        This will not be called for drivers that are not in the MPF config.
        """
        self.config = mpf_config
        self.platform_settings = platform_settings
        self.current_driver_config = self.convert_mpf_config_to_fast(mpf_config, platform_settings)
        self.baseline_driver_config = copy(self.current_driver_config)

    def convert_mpf_config_to_fast(self, mpf_config: DriverConfig, platform_settings) -> FastDriverConfig:
        """Convert a DriverConfig (used throughout MPF) to FastDriverConfig (FAST specific version).

        This is only used for the initial configuration of drivers. Autofire rules update these.
        """
        if mpf_config.default_recycle:
            raise ConfigError("FAST platform does not support default_recycle for coils. "
                                  f"Use platform_settings:recycle_ms instead. Coil '{mpf_config.name}'.")

        if mpf_config.default_pulse_ms > 255:
            raise ConfigError("FAST platform does not support default_pulse_ms > 255. Use "
                                  f"platform_settings:pwm2_ms which goes up to 25,500ms. Coil '{mpf_config.name}'.")

        pwm2_ms, pwm2_power, recycle_ms = self._get_platform_settings(mpf_config, platform_settings)

        if platform_settings['pwm2_ms'] and platform_settings['pwm2_ms'] > 255:
            mode = '70'
            pwm2_ms = platform_settings['pwm2_ms'] // 100
        else:
            mode = '10'

        return FastDriverConfig(number=self.hw_number,
                                trigger='81',
                                switch_id='00',
                                mode=mode,
                                param1=Util.int_to_hex_string(mpf_config.default_pulse_ms),
                                param2=Util.float_to_pwm8_hex_string(mpf_config.default_pulse_power),
                                param3=Util.int_to_hex_string(pwm2_ms),
                                param4=Util.float_to_pwm8_hex_string(pwm2_power),
                                param5=Util.int_to_hex_string(recycle_ms))

    def _get_platform_settings(self, mpf_config: DriverConfig, platform_settings):
        if platform_settings['pwm2_ms'] is not None:
            pwm2_ms = platform_settings['pwm2_ms']
        else:
            pwm2_ms = 0

        if mpf_config.default_hold_power is not None:
            pwm2_power = mpf_config.default_hold_power
        else:
            pwm2_power = 0

        if platform_settings['recycle_ms'] is not None:
            recycle_ms = platform_settings['recycle_ms']
        else:
            # mpf_config.default_recycle is a bool and not well defined, so we ignore it
            # in the FAST platform
            recycle_ms = 0

        return pwm2_ms, pwm2_power, recycle_ms


class _Sending(_Configuring):

    """Its configuration, changed and sent."""

    __slots__ = ()

    def set_bit(self, hex_string, bit):
        """Sets a bit in a hex string.

        Parameters
        ----------
            hex_string (_type_): Hex string, e.g. '81'
            bit (_type_): Bit to set, e.g. 3

        Returns
        -------
            _type_: Returns the hex string with the bit set, e.g. '89'
        """
        num = int(hex_string, 16)
        num |= 1 << bit
        return Util.int_to_hex_string(num)

    def clear_bit(self, hex_string, bit):
        """Remove a given bit from a hex string."""
        num = int(hex_string, 16)
        num &= ~(1 << bit)
        return Util.int_to_hex_string(num)

    def send_config_to_driver(self, one_shot: bool = False, wait_to_confirm: bool = False):
        """Send a driver configuration to the platform."""
        self.log.debug("Sending config to driver %s (0x%s). one_shot: %s. wait_to_confirm: %s",
                       self.number, self.hw_number, one_shot, wait_to_confirm)

        if one_shot:
            trigger = self.set_bit(self.current_driver_config.trigger, 3)
        else:
            trigger = self.current_driver_config.trigger

        msg = (f'{self.communicator.DRIVER_CMD}:{self.hw_number},{trigger},'
               f'{self.current_driver_config.switch_id},'
               f'{self.current_driver_config.mode},'
               f'{self.current_driver_config.param1},'
               f'{self.current_driver_config.param2},'
               f'{self.current_driver_config.param3},'
               f'{self.current_driver_config.param4},'
               f'{self.current_driver_config.param5}')
        if wait_to_confirm:
            self.communicator.send_with_confirmation(msg, f'{self.communicator.DRIVER_CMD}:')
        else:
            self.communicator.send_and_forget(msg)

    def get_board_name(self):
        """Return the board of this driver."""
        coil_index = 0
        for board_obj in self.communicator.platform.io_boards.values():
            if coil_index <= self.number < coil_index + board_obj.driver_count:
                return f"FAST Board {str(board_obj.node_id)}"
            coil_index += board_obj.driver_count

        # fall back if not found
        return "FAST Unknown Board"

    def _changed(self, param, value):
        """Set one of the current config's settings: whether that changed it."""
        if getattr(self.current_driver_config, param) == value:
            return False
        setattr(self.current_driver_config, param, value)
        return True

    def _changes(self, settings):
        """Set several (every one, in order): whether any changed."""
        changed = [self._changed(param, value) for param, value in settings.items()]
        return any(changed)

    def is_new_config_needed(self, current, new):
        """Determines if bits other than 6 and 7 changed.

        If so, it means we need a full new DL command not just TL update.
        """
        current_num = int(current, 16)
        new_num = int(new, 16)
        bitmask = 0x3F  # 0011 1111 in binary

        # Use bitwise AND to mask out bits 6 and 7
        current_num &= bitmask
        new_num &= bitmask

        return current_num != new_num

    def _check_and_clear_delay(self):
        """Check if we have a delay and clear it."""
        self.communicator.host.cancel_call(f'fast_driver_{self.number}_delay')

    def set_relay(self, relay_switch, debounce_closed_ms, debounce_open_ms):
        """Set an AC Relay rule with virtual switch (driver mode 25)."""
        self.log.debug("Setting A/C Relay for driver %s (0x%s) and switch %s (0x%s)",
                       self.number, self.hw_number, relay_switch.number, relay_switch.hw_number)
        self.current_driver_config = FastDriverConfig(
            number=self.hw_number, trigger='81',
            switch_id=relay_switch.hw_number,
            mode='25',
            param1=Util.int_to_hex_string(debounce_closed_ms),
            param2=Util.int_to_hex_string(debounce_open_ms),
            param3='00',
            param4='00',
            param5='00'
        )
        self.send_config_to_driver(wait_to_confirm=True)


class _Firing(_Sending):

    """Firing it from the game."""

    __slots__ = ()

    def disable(self):
        """Disable (turn off) this driver."""
        if not self._reenable_autofire_if_configured():
            self.log.debug("Disabling driver %s", self.number)
            self.communicator.send_and_forget(f'{self.communicator.TRIGGER_CMD}:{self.hw_number},02')
        else:
            self.log.debug("Received disable command for driver %s but reenabled autofire instead", self.number)

    def enable(self, pulse_settings: PulseSettings, hold_settings: HoldSettings):
        """Enable (turn on) this driver."""
        self.log.debug("Enabling (turning on) driver %s (0x%s) mode %s with pulse_settings: %s and hold_settings: %s.",
                       self.number, self.hw_number, self.current_driver_config.mode, pulse_settings, hold_settings)

        self._check_and_clear_delay()

        # AC Relays have special behavior
        if self.current_driver_config.mode == '25':
            self.log.debug(" - A/C Relay activating!")
            self.communicator.send_and_forget(f'{self.communicator.TRIGGER_CMD}:{self.hw_number},03')
            return

        self._enable_hold(pulse_settings, hold_settings)

    def _enable_hold(self, pulse_settings: PulseSettings, hold_settings: HoldSettings):
        """Configure mode 18 (pulse, then hold) if it changed, and switch the driver on."""
        reconfigured = self._changes({
            'param1': Util.int_to_hex_string(pulse_settings.duration),
            'param2': Util.float_to_pwm8_hex_string(pulse_settings.power),
            'param3': Util.float_to_pwm8_hex_string(hold_settings.power),
            'param4': '00',
            'mode': '18',
        })
        if not reconfigured:
            # Trigger the driver directly using the existing configuration
            self.communicator.send_and_forget(f'{self.communicator.TRIGGER_CMD}:{self.hw_number},03')
            return
        # Send a new driver config and also trigger it now
        self.current_driver_config.trigger = 'C1'
        self.send_config_to_driver(one_shot=False)

    def timed_enable(self, pulse_settings: PulseSettings, hold_settings: HoldSettings):
        """Pulse and hold this driver for a specified duration."""
        self.log.debug("Timed enabling (pulsing and holding) driver %s with pulse_settings: %s and hold_settings: %s.",
                       self.number, pulse_settings, hold_settings)

        if not hold_settings.duration and self.current_driver_config.mode == '70':
            # If we are in mode 70, timed enable defaults are already set
            hold_settings = None

        self._pulse(pulse_settings, hold_settings)

    def pulse(self, pulse_settings: PulseSettings):
        """Pulse this driver."""
        self.log.debug("Pulsing driver %s with pulse_settings: %s.",
                       self.number, pulse_settings)
        self._pulse(pulse_settings)

    def _pulse(self, pulse_settings: PulseSettings, hold_settings: HoldSettings = None):
        """Pulse this driver, with an optional hold setting.

        The FAST platform supports pulse and hold configuration in the same command, so
        this method can be used for both pulse() and timed_enable() behavior.
        """
        # This method current hardcodes the params but some modes use different orders
        # The workaround for now is to just set the mode to 10 (so it's reconfigured).
        # No real downside, it will just send a full DL command instead of a TL
        # TODO elegant future implementation would be to use the mode_param_mapping to use the current configured mode
        mode = self.current_driver_config.mode
        mode = mode if mode in ['10', '12', '18', '70'] else '10'
        reconfigured = self._changes({
            'param1': Util.int_to_hex_string(pulse_settings.duration),
            'param2': Util.float_to_pwm8_hex_string(pulse_settings.power),
        })
        hold_ms, hold_power, mode = self._hold_params(hold_settings, mode)
        reconfigured = self._changes({'mode': mode, 'param3': hold_ms, 'param4': hold_power}) or reconfigured

        if not reconfigured:
            # Trigger the driver directly using the existing configuration
            self.communicator.send_and_forget(f'{self.communicator.TRIGGER_CMD}:{self.hw_number},01')
        else:  # Send a new driver config and also trigger it now
            self.send_config_to_driver(one_shot=True)

        # reset not add so we keep on kicking this delay down the road if we keep getting pulses
        self.communicator.host.call_later(f'fast_driver_{self.number}_delay', pulse_settings.duration + 1,
                                          self._reenable_autofire_if_configured)

    def _hold_params(self, hold_settings, mode):
        """The hold's ms and power, and the mode for them: the current ones, without a hold."""
        if hold_settings is None:
            return self.current_driver_config.param3, self.current_driver_config.param4, mode
        hold_power = Util.float_to_pwm8_hex_string(hold_settings.power)
        if hold_settings.duration > 25500:
            raise HardwareError("FAST platform does not support hold durations > 25500ms")
        if 25500 >= hold_settings.duration > 255:
            return Util.int_to_hex_string(hold_settings.duration // 100), hold_power, '70'
        if 255 >= hold_settings.duration >= 0:
            return Util.int_to_hex_string(hold_settings.duration), hold_power, '10'
        return "00", hold_power, mode

    def _reenable_autofire_if_configured(self):
        """Reenable autofire if configured.

        Returns True if autofire was reenabled, False otherwise.
        """
        self._check_and_clear_delay()
        if self.autofire_config and self.autofire_config != self.current_driver_config:
            self.log.debug("Re-enabling autofire mode")
            self.current_driver_config = copy(self.autofire_config)
            self.send_config_to_driver()
            return True
        return False

    def clear_autofire(self):
        """Clear autofire."""
        self.log.debug("Clearing autofire mode for driver %s", self.number)
        self._check_and_clear_delay()
        if not self.autofire_config:
            return

        # TL control code 2 sets bit 7 and clears 6
        self.current_driver_config.trigger = self.clear_bit(self.current_driver_config.trigger, 6)
        self.current_driver_config.trigger = self.set_bit(self.current_driver_config.trigger, 7)

        self.autofire_config = None
        self.communicator.send_and_forget(f'{self.communicator.TRIGGER_CMD}:{self.hw_number},02')


class FASTDriver(_Firing):

    """Base class for drivers connected to a FAST Controller."""

    __slots__ = ()

    def set_hardware_rule(self, mode, switch, coil_settings, **kwargs):
        """Write a hardware rule to the FAST controller for this driver."""
        self.log.debug("Setting hardware rule for driver %s. Mode: %s. Switch: %s. coil_settings: %s. kwargs: %s.",
                       self.number, mode, switch.hw_switch.hw_number, coil_settings, kwargs)

        self._check_switch_coil_combination(switch, coil_settings.hw_driver)
        mode = mode or self.current_driver_config.mode
        new_settings = self._rule_settings(coil_settings, kwargs)
        reconfigured = self._apply_params(mode, new_settings)
        switch_needed = self._changed('switch_id', switch.hw_switch.hw_number)
        reconfigured = self._changed('mode', mode) or reconfigured
        self._set_trigger(switch, new_settings, reconfigured, switch_needed)

    def _rule_settings(self, coil_settings, new_settings):
        """The rule's settings, as hex strings, over the ones it was given."""
        new_settings['pwm1_ms'] = Util.int_to_hex_string(coil_settings.pulse_settings.duration)
        new_settings['pwm1_power'] = Util.float_to_pwm8_hex_string(coil_settings.pulse_settings.power)
        new_settings |= self._hold_rule(coil_settings.hold_settings)
        new_settings['recycle_ms'] = self._recycle_ms(coil_settings.recycle)
        return new_settings

    @staticmethod
    def _hold_rule(hold_settings):
        if not hold_settings:
            # If there are no new hold settings, we want to use the existing ones since they could have been
            # configured via other commands which support more settings than these rules
            return {'pwm2_power': None, 'pwm2_ms': None}
        settings = {'pwm2_power': Util.float_to_pwm8_hex_string(hold_settings.power)}
        if hold_settings.duration and hold_settings.duration <= 255:
            settings['pwm2_ms'] = Util.int_to_hex_string(hold_settings.duration, allow_overflow=True)
        return settings

    def _recycle_ms(self, recycle):
        if recycle is True:
            # MPF autofire rules will use True, so pull it from the config if specified.
            recycle_ms = self.platform_settings['recycle_ms']
            return Util.int_to_hex_string(recycle_ms) if recycle_ms else '00'
        if not recycle:  # False or None
            return '00'
        return Util.int_to_hex_string(recycle)

    def _apply_params(self, mode, new_settings):
        """Update the current_driver_config with any new settings: whether that changed it."""
        reconfigured = False
        for idx, param in enumerate(self.mode_param_mapping[mode]):
            if param is None or new_settings.get(param, None) is None:
                continue
            if param == 'delay_ms_x10':
                new_settings['delay_ms'] = Util.int_to_hex_string(int(new_settings[param], 16) // 10)
            elif param == 'pwm2_ms_x100':
                new_settings['pwm2_ms'] = Util.int_to_hex_string(int(new_settings[param], 16) // 100)
            reconfigured = self._changed(f'param{idx + 1}', new_settings[param]) or reconfigured
        return reconfigured

    def _set_trigger(self, switch, new_settings, reconfigured, switch_needed):
        """Set the rule's trigger, and send what changed: a new config, or only the trigger."""
        trigger = self._trigger(switch, new_settings)
        current = self.current_driver_config
        reconfigured = self.is_new_config_needed(current.trigger, trigger) or reconfigured
        trigger_needed = switch_needed or trigger != current.trigger
        current.trigger = trigger
        self.autofire_config = copy(current)

        if reconfigured:  # Send a new driver config
            self.send_config_to_driver(one_shot=False)
        elif trigger_needed:  # We only need to update the triggers
            self._send_trigger(switch, switch_needed)

    def _send_trigger(self, switch, switch_needed):
        """Set the driver to automatic using the existing configuration (and the rule's switch)."""
        switch_id = f',{switch.hw_switch.hw_number}' if switch_needed else ''
        self.communicator.send_and_forget(f'{self.communicator.TRIGGER_CMD}:{self.hw_number},00{switch_id}')

    def _trigger(self, switch, new_settings):
        trigger = '01'
        if switch.invert:
            trigger = self.set_bit(trigger, 4)

        # If this driver mode has an off switch, we need to check to see if it's inverted
        # and then update the trigger to act on inverted too. Since the off switch object
        # does not exist here, we need to go find it.
        if new_settings.get('off_switch', None):
            off_switch = self.communicator.switches[int(new_settings['off_switch'], 16)]
            if off_switch.baseline_switch_config.mode == '02':  # inverted
                trigger = self.set_bit(trigger, 5)
        return trigger

    def _check_switch_coil_combination(self, switch, coil):
        # TODO move this to the communicator or something? Since it's only Nano?

        # V2 hardware can write rules across node boards
        if self.communicator.config.controller != 'nano':
            return

        # first 8 switches always work
        if 0 <= switch.hw_switch.number <= 7:
            return

        if self.get_board_name() != switch.hw_switch.get_board_name():
            raise ConfigError(f"Driver {coil.number} and switch {switch.hw_switch.number} "
                              "are on different boards. Cannot apply rule!")
