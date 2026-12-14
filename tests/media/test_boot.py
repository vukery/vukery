"""The machine starting: "brace for vukery…" until its sounds and pictures are loaded."""

import asyncio
import threading
from types import SimpleNamespace

import pytest

from tests.helpers import basic_machine
from vukery.core.clock import VirtualClock
from vukery.core.machine import Machine
from vukery.mc.app import WAITING_AT_LEAST, WAITING_AT_MOST, Boot, ImageBook
from vukery.mc.state import MediaState
from vukery.mc.video import VideoBook
from vukery.media.server import LOADED_WITHIN
from vukery.testing import expect


class Clock:
    time = 0.0

    def __call__(self):
        return self.time


def _boot(pictures=2, loading=False):
    clock = Clock()
    state = MediaState(now=clock)
    state.connected = state.started = True
    state.images = {f"picture{n}": {"file": f"{n}.png"} for n in range(pictures)}
    images = ImageBook(load=lambda _file: SimpleNamespace(width=2, height=2))
    audio = SimpleNamespace(loading=loading)
    return Boot(state, images, audio), state, clock, audio


def _engine(state, **options):
    """An engine that starts the machine as soon as it hears everything's loaded."""
    state.started = False
    heard = []

    def tell(message):
        heard.append(message)
        if options.get("answers", True):
            state.apply({"type": "started"})

    return tell, heard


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

    def it_waits_for_the_videos():
        boot, state, clock, _ = _boot(pictures=0)
        opened = []

        def play(*_settings):
            opened.append(SimpleNamespace(begun=threading.Event(), close=lambda: None))
            return opened[-1]

        boot.images.videos = VideoBook(play)
        state.videos = {"intro": {"file": "intro.mp4", "width": 4, "height": 3}}
        clock.time = WAITING_AT_LEAST
        expect(boot.waiting()).to_be_true()
        opened[0].begun.set()
        expect(boot.waiting()).to_be_false()

    def it_carries_on_if_they_take_too_long():
        boot, _, clock, _ = _boot(pictures=0, loading=True)
        clock.time = WAITING_AT_MOST
        expect(boot.waiting()).to_be_false()

    def it_tells_the_engine_once_everythings_loaded():
        boot, state, clock, audio = _boot(pictures=0, loading=True)
        boot.tell, heard = _engine(state)
        clock.time = WAITING_AT_LEAST
        expect(boot.waiting()).to_be_true()
        expect(heard).to_equal([])

        audio.loading = False
        expect(boot.waiting()).to_be_false()
        boot.waiting()
        expect(heard).to_equal([{"type": "loaded"}])          # once

    def it_waits_for_the_other_displays():
        boot, state, clock, _ = _boot(pictures=0)
        boot.tell, _ = _engine(state, answers=False)
        clock.time = WAITING_AT_LEAST
        expect([boot.waiting() for _ in range(3)]).to_equal([True, True, True])
        state.apply({"type": "started"})
        expect(boot.waiting()).to_be_false()

    def it_tells_an_engine_that_restarted():
        boot, state, clock, _ = _boot(pictures=0)
        boot.tell, heard = _engine(state)
        clock.time = WAITING_AT_LEAST
        boot.waiting()
        state.connected = False
        boot.waiting()
        state.connected, state.started = True, False
        boot.waiting()
        expect(len(heard)).to_equal(2)

    def it_waits_for_the_engine_again_if_it_goes_away():
        boot, state, clock, _ = _boot(pictures=0)
        clock.time = WAITING_AT_LEAST
        boot.waiting()
        state.connected = False
        expect(boot.waiting()).to_be_true()
        state.connected = True
        expect(boot.waiting()).to_be_false()


def describe_the_machine():
    """Nothing starts until the displays have loaded: the music and the picture start together."""

    @pytest.fixture
    def start(tmp_path):
        clock = VirtualClock(asyncio.new_event_loop())
        machines = []

        def start(**options):
            machines.append(_start(tmp_path, clock, **options))
            return machines[-1], clock

        yield start
        for machine in machines:
            machine.stop("done")
        for task in (tasks := asyncio.all_tasks(clock.loop)):
            task.cancel()
        clock.loop.run_until_complete(asyncio.gather(*tasks, return_exceptions=True))
        clock.loop.close()

    def _start(tmp_path, clock, displays=("main",), sounds=False):
        def edit(config):
            config["displays"] = {name: {"width": 800, "height": 480} for name in displays}

        folder = basic_machine(tmp_path, edit=edit)
        (folder / "config" / "dashboard.yaml").unlink()     # its panes are for no displays
        if sounds:
            (folder / "assets" / "sounds").mkdir(parents=True)
            (folder / "assets" / "sounds" / "boom.wav").write_bytes(b"x")
        machine = Machine.from_folder(folder, env="test", clock=clock, dashboard=not displays)
        machine.data_dir = tmp_path / "data"
        clock.loop.run_until_complete(machine.start(wait_for_media=True))
        clock.advance(1)
        return machine

    def _loaded(machine, clock, *displays):
        machine.media.handle({"type": "loaded"}, from_dashboard=False, displays=list(displays))
        clock.advance(0)

    def _attract(machine):
        return machine.modes["attract"].active

    def it_starts_attract_once_its_display_has_loaded(start):
        machine, clock = start()
        expect(_attract(machine)).to_be_false()
        expect(machine.media.welcome()["started"]).to_be_false()

        heard = []
        machine.media.attach(heard.append)
        _loaded(machine, clock, "main")
        expect(_attract(machine)).to_be_true()
        expect([message["type"] for message in heard[:2]]).to_equal(["welcome", "started"])
        expect(machine.media.welcome()["started"]).to_be_true()

    def it_waits_for_every_display(start):
        machine, clock = start(displays=("main", "apron"))
        _loaded(machine, clock, "apron")
        expect(_attract(machine)).to_be_false()
        _loaded(machine, clock, "main")
        expect(_attract(machine)).to_be_true()

    def it_waits_for_the_sound_of_a_machine_without_displays(start):
        machine, clock = start(displays=(), sounds=True)
        expect(_attract(machine)).to_be_false()
        _loaded(machine, clock)
        expect(_attract(machine)).to_be_true()

    def it_has_nothing_to_wait_for_without_either(start):
        machine, _ = start(displays=())
        expect(_attract(machine)).to_be_true()

    def it_starts_anyway_if_a_display_never_comes_up(start):
        machine, clock = start()
        clock.advance(LOADED_WITHIN)
        expect(_attract(machine)).to_be_true()
        _loaded(machine, clock, "main")              # late: it doesn't start twice
        expect(_attract(machine)).to_be_true()
