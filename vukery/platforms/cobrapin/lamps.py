# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/opp/opp_incand.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""Lamps on legacy boards (``is_opp: true``, firmware before 2.1.0.0): on or off.

Changes from MPF:
- The lamp follows its fade from the platform's regular update, instead of a task for each lamp.
- What a board was told is said again regularly (``repeat``), in case it got lost.
"""

from vukery.platforms.cobrapin import protocol
from vukery.platforms.cobrapin.chain import Board
from vukery.platforms.interfaces import LightPlatformInterface

ALWAYS = -1.0                 # a fade's target time, when there's no fade


class LegacyLamp(LightPlatformInterface):
    """One lamp. The board can't dim it, so it's on at any brightness above 0."""

    def __init__(self, board: Board, index: int):
        super().__init__(board.label(index))
        self.board = board
        self.index = index
        self._from = 0.0
        self._to = 0.0
        self._until = ALWAYS

    def set_fade(
        self,
        start_brightness: float,
        start_time: float,
        target_brightness: float,
        target_time: float,
    ) -> None:
        self._from, self._to, self._until = start_brightness, target_brightness, target_time

    def is_on(self, now: float) -> bool:
        fading = now < self._until
        return self._to > 0 or (fading and self._from > 0)

    def get_successor_number(self) -> str:
        return self.board.label(self.index + 1)

    def __lt__(self, other: LegacyLamp) -> bool:
        return (self.board.address, self.index) < (other.board.address, other.index)


class LegacyLamps:
    """A legacy board's lamps, sent together when one changes."""

    def __init__(self, board: Board):
        self.board = board
        self.lamps: dict[int, LegacyLamp] = {}
        self._sent: int | None = None

    def lamp(self, index: int) -> LegacyLamp:
        return self.lamps.setdefault(index, LegacyLamp(self.board, index))

    def update(self, now: float) -> None:
        lit = sum(1 << index for index, lamp in self.lamps.items() if lamp.is_on(now))
        if lit == self._sent:
            return
        self._sent = lit
        self.board.chain.send(all_lamps(self.board, lit), lights=True)

    def repeat(self) -> None:
        """Say it again, in case the board didn't get it."""
        if self._sent is not None:
            self.board.chain.send(all_lamps(self.board, self._sent), quiet=True)


def all_lamps(board: Board, lit: int) -> bytes:
    return protocol.message(
        board.address,
        protocol.SET_LAMPS,
        protocol.LAMPS_ON_OFF,
        *lit.to_bytes(4),
    )
