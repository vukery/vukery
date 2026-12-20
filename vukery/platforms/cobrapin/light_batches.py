# Copied from the Mission Pinball Framework (MPF) 0.57.6:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/core/platform_batch_light_system.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""Sends light changes in batches: channels next to each other, fading for about as long, go in one
message.

Changes from MPF:
- A regular update instead of tasks and events, and only for CobraPin boards.
- The boards don't confirm anything, so what they were told is said again regularly (``repeat``): a
  light whose message got lost would keep its old color until it changed.
"""

from itertools import pairwise

from vukery.platforms.cobrapin import protocol
from vukery.platforms.cobrapin.leds import FadingChannel

UPDATE_HZ = 50
SAME_FADE_MS = 1000 // UPDATE_HZ      # fades closer than this are sent as one
MAX_BATCH = 128


class LightBatches:
    def __init__(self) -> None:
        self._changed: set[FadingChannel] = set()
        # what each channel was last told: its brightness, and when it gets there
        self._sent: dict[FadingChannel, tuple[float, float]] = {}

    def changed(self, channel: FadingChannel) -> None:
        self._changed.add(channel)

    def update(self, now: float) -> None:
        """Send everything that changed since the last one."""
        channels = sorted(self._changed)
        self._changed.clear()

        for batch in _batches(channels, now):
            if any(self._is_news(channel, now) for channel in batch):
                self._send(batch, now, repeated=False)

    def repeat(self, now: float) -> None:
        """Say every color again, except the ones on their way: that would restart their fades."""
        settled = sorted(
            channel
            for channel, (_, arrived) in self._sent.items()
            if arrived <= now and channel not in self._changed
        )
        for batch in _batches(settled, now):
            self._send(batch, now, repeated=True)

    def _is_news(self, channel: FadingChannel, now: float) -> bool:
        told = self._sent.get(channel)
        if told is None or channel.fade_ms(now) > 0:
            return True
        brightness, arrived = told
        return brightness != channel.brightness or arrived > now

    def _send(self, batch: list[FadingChannel], now: float, repeated: bool) -> None:
        first = batch[0]
        fade_ms = first.fade_ms(now)
        for channel in batch:
            self._sent[channel] = (channel.brightness, now + fade_ms / 1000)

        first.board.chain.send(
            protocol.message(
                first.board.address,
                protocol.FADE_LIGHTS,
                *protocol.two_bytes(first.pixel),
                *protocol.two_bytes(len(batch)),
                *protocol.two_bytes(fade_ms),
                *(int(channel.brightness * 255) for channel in batch),
            ),
            quiet=repeated,
            lights=not repeated,
        )


def _batches(channels: list[FadingChannel], now: float) -> list[list[FadingChannel]]:
    if not channels:
        return []
    batches = [[channels[0]]]
    for before, channel in pairwise(channels):
        batch = batches[-1]
        same_fade = abs(channel.fade_ms(now) - batch[0].fade_ms(now)) < SAME_FADE_MS
        if channel.is_next_after(before) and same_fade and len(batch) < MAX_BATCH:
            batch.append(channel)
        else:
            batches.append([channel])
    return batches
