# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/fast/fast_io_board.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""FAST I/O Board.

Changes from MPF: a dataclass.
"""

from dataclasses import dataclass
from typing import Any

from vukery.core.errors import HardwareError
from vukery.platforms.fast.fast_defines import VALID_IO_BOARDS


@dataclass(eq=False)
class FastIoBoard:

    """A FAST I/O board on the NET processor."""

    communicator: Any
    name: str
    node_id: int            # position in the I/O loop, 0-indexed
    model: str
    firmware_version: str
    switch_count: int
    driver_count: int
    start_switch: int       # the switches and drivers on the boards before it
    start_driver: int

    def __post_init__(self):
        """Check the model."""
        self.name = str(self.name)
        if self.model not in VALID_IO_BOARDS:
            raise HardwareError(f"Invalid I/O board model: {self.model}")

    def __repr__(self):
        """Return representation of this I/O board."""
        return f'{self.model} "{self.name}"'

    def get_description_string(self) -> str:
        """Return description string."""
        return f"Board {self.node_id} - Model: {self.model}, Firmware: {self.firmware_version}, " + \
            f"Switches: {self.switch_count}, Drivers: {self.driver_count}"
