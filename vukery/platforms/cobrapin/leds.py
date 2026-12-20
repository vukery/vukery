# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/opp/opp_modern_lights.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""LED channels, and lamps on boards that can dim them (firmware 2.1.0.0 and later).

Changes from MPF: one class for both, which keeps its fade; ``light_batches`` sends it.
"""

from collections.abc import Callable

from vukery.platforms.cobrapin import protocol
from vukery.platforms.cobrapin.chain import Board
from vukery.platforms.interfaces import LightPlatformInterface

MAX_FADE_MS = 0xFFFF          # a longer fade gets there in this long


class FadingChannel(LightPlatformInterface):
    """One channel of an LED, or a lamp: the board fades it by itself."""

    def __init__(self, board: Board, pixel: int, changed: Callable[[FadingChannel], None]):
        super().__init__(board.label(pixel))
        self.board = board
        self.pixel = pixel            # its place in FADE_LIGHTS: LEDs from 0, lamps from 0x1000
        self._changed = changed
        self.brightness = 0.0
        self.until = 0.0

    def set_fade(
        self,
        start_brightness: float,
        start_time: float,
        target_brightness: float,
        target_time: float,
    ) -> None:
        self.brightness, self.until = target_brightness, target_time
        self._changed(self)

    def fade_ms(self, now: float) -> int:
        return min(max(round((self.until - now) * 1000), 0), MAX_FADE_MS)

    def get_successor_number(self) -> str:
        return self.board.label(self.pixel % protocol.LAMP_OFFSET + 1)

    @property
    def place(self) -> tuple[int, int, int]:
        return self.board.chain.index, self.board.address, self.pixel

    def is_next_after(self, other: FadingChannel) -> bool:
        """Whether it's right after ``other`` on the same board."""
        return self.board is other.board and self.pixel == other.pixel + 1

    def __lt__(self, other: FadingChannel) -> bool:
        return self.place < other.place
