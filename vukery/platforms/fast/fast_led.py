# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/fast/fast_led.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""WS2812 LED on the FAST controller.

Changes from MPF: the clock comes from the vukery host (``host.now()``).
"""
from vukery.core.log import get_logger

from typing import Optional
from typing import List

from vukery.platforms.interfaces import LightPlatformInterface


class FASTRGBLED:

    """FAST RGB LED."""


    def __init__(self, number: str, platform) -> None:
        """Initialize FAST LED on RGB processor."""
        self.number = number  # 5 char hex string, board address, breakout
        self.number_int = int(number, 16)  # Need this for doing math on the number
        self.dirty = True
        self.host = platform.host
        self.platform = platform
        self.hardware_fade_ms = 0
        self.log = get_logger('fast.led')
        self.channels = [None, None, None]      # type: List[Optional[FASTLEDChannel]]
        # All FAST LEDs are 3 element RGB and are set using hex strings
        self.log.debug("Creating FAST RGB LED at hardware address: %s", self.number)

    def add_channel(self, channel_num: int, channel_obj: "FASTLEDChannel"):
        """Add channel to LED."""
        self.channels[channel_num] = channel_obj

    @property
    def current_color(self):
        """Return current color."""
        self.dirty = False
        current_time = self.host.now()
        return "".join(self._channel_color(channel, current_time) for channel in self.channels)

    def _channel_color(self, channel, current_time):
        """One channel's two hex digits. It stays dirty while one is fading."""
        if not channel:
            return "00"
        brightness, _, done = channel.get_fade_and_brightness(current_time)
        if not done:
            self.dirty = True
        return f'{int(brightness * 255):02X}'


class FASTLEDChannel(LightPlatformInterface):

    """Represents a single RGB LED channel connected to the FAST hardware platform."""


    def __repr__(self):
        """Return representation of this LED."""
        return f'<FASTLEDChannel: {self.led.number}-{self.channel}>'

    def __init__(self, led: FASTRGBLED, channel) -> None:
        """Initialize LED."""
        super().__init__("{}-{}".format(led.number, channel))
        self.led = led
        self.channel = int(channel)
        self._current_fade = (0, -1, 0, -1)
        self._last_brightness = None

    def set_fade(self, start_brightness, start_time, target_brightness, target_time):
        """Set brightness via callback."""
        self.led.dirty = True
        self._current_fade = (start_brightness, start_time, target_brightness, target_time)
        self._last_brightness = None

    def get_fade_and_brightness(self, current_time):
        """Return fade + brightness and mark as clean if this is it."""
        if self._last_brightness:
            return self._last_brightness, 0, True
        max_fade_ms = self.led.hardware_fade_ms
        target_time = self._current_fade[3]
        fade_ms = int((target_time - current_time) * 1000.0)
        if fade_ms > max_fade_ms >= 0:
            brightness = self._partway(current_time, max_fade_ms)
            return self._not_negative(brightness, current_time), max_fade_ms, False
        self._last_brightness = self._current_fade[2]
        return self._not_negative(self._last_brightness, current_time), max(fade_ms, 0), True

    def _partway(self, current_time, fade_ms):
        """The brightness ``fade_ms`` from now, on the way to the target."""
        start_brightness, start_time, target_brightness, target_time = self._current_fade
        ratio = ((current_time + (fade_ms / 1000.0) - start_time) /
                 (target_time - start_time))
        return start_brightness + (target_brightness - start_brightness) * ratio

    def _not_negative(self, brightness, current_time):
        """There is a bug that can sometimes cause the start_time to be ahead of the current_time,
        resulting in a negative brightness value. This may be a floating-point rounding error,
        or maybe something else. I can't figure it out, so just floor the value to be
        non-negative."""
        if brightness >= 0:
            return brightness
        start_brightness, start_time, target_brightness, target_time = self._current_fade
        brightness = 0
        self.led.log.warning("Calculated a negative brightness (%s) for led %s channel %s. current_time: %s "
                             "start_brightness: %s, start_time: %s, target_brightness: %s, target_time: %s",
                             brightness, self.led, self.channel, current_time, start_brightness, start_time,
                             target_brightness, target_time)
        return brightness


    def get_successor_number(self):
        """Return next number. We want this in the config format."""
        # if self.channel == 2:
        #     hex_int = int(self.number, 16) + 1  # number is hex string so we need to launder it through an int
        #     return f"{hex_int:X}-0"

        # return f"{self.led.number}-{self.channel + 1}"

        if self.channel == 2:
            return f"{self.led.number_int + 1}-0"

        return f"{self.led.number_int}-{self.channel + 1}"

    def __lt__(self, other):
        """Order lights by their order on the hardware."""
        return (self.led.number_int, self.channel) < (other.led.number_int, other.channel)
