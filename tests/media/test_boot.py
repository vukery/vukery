"""The machine starting: "brace for vukery…" until its sounds and pictures are loaded."""

from types import SimpleNamespace

from vukery.mc.app import WAITING_AT_LEAST, WAITING_AT_MOST, Boot, ImageBook
from vukery.mc.state import MediaState
from vukery.testing import expect


class Clock:
    time = 0.0

    def __call__(self):
        return self.time


def _boot(pictures=2, loading=False):
    clock = Clock()
    state = MediaState(now=clock)
    state.connected = True
    state.images = {f"picture{n}": {"file": f"{n}.png"} for n in range(pictures)}
    images = ImageBook(load=lambda _file: SimpleNamespace(width=2, height=2))
    audio = SimpleNamespace(loading=loading)
    return Boot(state, images, audio), state, clock, audio


def describe_starting():
    def it_waits_long_enough_to_be_read():
        boot, _, clock, _ = _boot(pictures=0)
        expect(boot.waiting()).to_be_true()
        clock.time = WAITING_AT_LEAST
        expect(boot.waiting()).to_be_false()

    def it_loads_a_picture_at_a_time():
        boot, _, clock, _ = _boot(pictures=2)
        clock.time = WAITING_AT_LEAST
        expect([boot.waiting() for _ in range(3)]).to_equal([True, True, False])

    def it_waits_for_the_sounds():
        boot, _, clock, audio = _boot(pictures=0, loading=True)
        clock.time = WAITING_AT_LEAST
        expect(boot.waiting()).to_be_true()
        audio.loading = False
        expect(boot.waiting()).to_be_false()

    def it_carries_on_if_they_take_too_long():
        boot, _, clock, _ = _boot(pictures=0, loading=True)
        clock.time = WAITING_AT_MOST
        expect(boot.waiting()).to_be_false()

    def it_waits_for_the_engine_again_if_it_goes_away():
        boot, state, clock, _ = _boot(pictures=0)
        clock.time = WAITING_AT_LEAST
        boot.waiting()
        state.connected = False
        expect(boot.waiting()).to_be_true()
        state.connected = True
        expect(boot.waiting()).to_be_false()
