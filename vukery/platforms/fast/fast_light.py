# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/fast/fast_light.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""A direct light on a fast controller.

Changes from MPF:
- Implements vukery's ``LightPlatformInterface.set_fade`` (times in seconds,
  against ``host.now()``) instead of MPF's task-based ``LightPlatformSoftwareFade``.
  Fades step on the host's clock with ``host.call_later`` every ``fade_interval_ms``
  (from ``lamp_hz`` / ``gi_hz``), so a fade cancels cleanly and runs on any clock.
- Logs through ``vukery.core.log`` and builds its board name from the platform.
"""
from vukery.core.log import get_logger
from vukery.core.util import Util
from vukery.platforms.interfaces import LightPlatformInterface


class SoftwareFade(LightPlatformInterface):

    """A light channel the board can't fade itself: steps sent by the host's clock."""

    def __init__(self, number: str, host, fade_interval_ms: int, fade_key: str) -> None:
        """Initialize software-faded light channel."""
        super().__init__(number)
        self.host = host
        self.fade_interval_ms = fade_interval_ms
        self.fade_key = fade_key
        self._fade = (0.0, 0.0, 0.0, -1.0)

    def set_fade(self, start_brightness, start_time, target_brightness, target_time):
        """Fade to a brightness between ``start_time`` and ``target_time`` (seconds)."""
        self.host.cancel_call(self.fade_key)
        self._fade = (start_brightness, start_time, target_brightness, target_time)
        if target_time < 0 or target_time <= self.host.now():
            self.set_brightness(target_brightness)
            return
        self._step()

    def _step(self):
        """Send the brightness right now, and schedule the next step if still fading."""
        start_brightness, start_time, target_brightness, target_time = self._fade
        now = self.host.now()
        if now >= target_time:
            self.set_brightness(target_brightness)
            return

        ratio = min(1.0, max(0.0, (now - start_time) / (target_time - start_time)))
        brightness = start_brightness + (target_brightness - start_brightness) * ratio
        self.set_brightness(brightness)
        self.host.call_later(self.fade_key, self.fade_interval_ms, self._step)

    def set_brightness(self, brightness: float) -> None:
        """Send one brightness (0.0 to 1.0) to the board."""
        raise NotImplementedError


class FASTMatrixLight(SoftwareFade):

    """A matrix lamp on a FAST controller (``L1:`` on Retro)."""

    def __init__(self, number, platform, fade_interval_ms: int) -> None:
        """Initialize FAST matrix light."""
        super().__init__(str(number), platform.host, fade_interval_ms, f'fast_matrix_fade_{number}')
        self.log = get_logger('fast.lamp')
        self.connection = platform.serial_connections['net']
        self.platform = platform

    def set_brightness(self, brightness: float):
        """Set matrix lamp brightness (``L1:<lamp>,<hex>``)."""
        level = max(0, min(255, int(brightness * 255)))
        self.connection.send_and_forget(f'L1:{self.number},{Util.int_to_hex_string(level)}')

    def get_board_name(self):
        """Return the board of this light."""
        if self.platform.is_retro:
            return f"FAST Retro ({self.platform.machine_type.upper()})"

        coil_index = 0
        number = Util.hex_string_to_int(self.number)
        for board_obj in self.platform.io_boards.values():
            if coil_index <= number < coil_index + board_obj.driver_count:
                return f"FAST Board {str(board_obj.node_id)}"
            coil_index += board_obj.driver_count

        return "FAST Unknown Board"

    def __lt__(self, other):
        """Order lights by string."""
        return self.number < other.number
