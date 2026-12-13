# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/opp/opp_switch.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""A board's inputs.

Changes from MPF: one class; a board (``chain.Board``) knows which inputs it has. No switch matrix.
"""

from dataclasses import dataclass

from vukery.platforms.cobrapin.chain import Board


@dataclass(frozen=True)
class CobraPinSwitch:
    """One input. ``number`` is unique across the machine; ``label`` is the config's number."""

    board: Board
    index: int
    invert: bool

    @property
    def number(self) -> int:
        return self.board.switch_number(self.index)

    @property
    def label(self) -> str:
        return self.board.label(self.index)
