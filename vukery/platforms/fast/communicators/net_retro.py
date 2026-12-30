# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/fast/communicators/net_retro.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""Retro Platform Serial Communicator.

Changes from MPF: the fake I/O board goes into vukery's typed ``config.io_loop``
as an ``IoBoardConfig``, and ``io_loop`` holds board names as on the Neuron
communicator.
"""
from vukery.platforms.fast.communicators.net_neuron import FastNetNeuronCommunicator
from vukery.platforms.fast.config import IoBoardConfig


class FastNetRetroCommunicator(FastNetNeuronCommunicator):

    """Serial communicator class for FAST Retro platform."""

    MAX_SWITCHES = 96  # prev version was 128
    MAX_DRIVERS = 48   # prev version was 64
    IGNORED_MESSAGES = ['WD:P', 'TL:P', 'L1:P', 'GI:P']

    async def query_io_boards(self):
        """Query the board for switches and drivers.

        There are no external I/O boards on a Retro Controller, so
        instead we create one to represent the onboard switches & drivers.
        """
        self.io_loop = ['retro']  # Manually create the internal I/O board since it's not in the config
        self.config.io_loop['retro'] = IoBoardConfig(name='retro', model='FP-RETRO-I/O', order=0)

        # Simplest way is just to fake a response to the NN: query
        # NN:<NODE_ID>,<NODE_NAME>,<NODE_FIRMWARE>,<DRIVER_COUNT>,<SWITCH_COUNT>,<EXTRADATA_IN>,<EXTRADATA_OUT>
        self._process_nn(
            f'00,FP-RETRO-I/O,{self.remote_firmware},{self.MAX_DRIVERS:02X},{self.MAX_SWITCHES:02X},0,0,0,0,0,0'
        )
