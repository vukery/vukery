# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/fast/fast_gi.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""GI on fast.

Changes from MPF: ``SoftwareFade`` on the host's clock instead of MPF's
``LightPlatformSoftwareFade`` (see ``fast_light.py``), and a dotted logger.
"""
from vukery.core.util import Util
from vukery.platforms.fast.fast_light import SoftwareFade


class FASTGIString(SoftwareFade):

    """A FAST GI string (``GI:`` on a Retro controller)."""

    def __init__(self, number, platform, software_fade_ms: int) -> None:
        """Initialize FAST GI string."""
        super().__init__(str(number), platform.host, software_fade_ms, f'fast_gi_fade_{number}')
        self.connection = platform.serial_connections['net']

    def set_brightness(self, brightness: float):
        """Set GI string to a brightness (``GI:<string>,<hex>``)."""
        level = max(0, min(255, int(brightness * 255)))
        self.connection.send_and_forget(f'GI:{self.number},{Util.int_to_hex_string(level)}')

    def get_board_name(self):
        """Return the board of this light."""
        return "FAST Retro"

    def __lt__(self, other):
        """Order lights by string."""
        return self.number < other.number
