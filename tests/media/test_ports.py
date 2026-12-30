"""The media port, when something else holds it: one line saying what, and how to go on."""

import asyncio
import os
import shutil
import socket
import subprocess
from pathlib import Path

import pytest

from vukery.core.clock import RealClock
from vukery.core.errors import VukeryError
from vukery.core.machine import Machine
from vukery.media import ports
from vukery.testing import expect

EXAMPLE = Path(__file__).parents[2] / "examples" / "display"


@pytest.fixture
def held():
    """A port this process listens on, as another vuk me would."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    yield listener.getsockname()[1]
    listener.close()


def _start_on(port):
    loop = asyncio.new_event_loop()
    machine = Machine.from_folder(EXAMPLE, env="development", clock=RealClock(loop))
    machine.media.port = port
    try:
        loop.run_until_complete(machine.start())
    finally:
        machine.stop("test")
        pending = [t for t in asyncio.all_tasks(loop) if not t.done()]
        for task in pending:
            task.cancel()
        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        loop.close()


def describe_a_media_port_in_use():
    def it_ends_the_run_with_one_line_saying_how_to_go_on(held):
        with pytest.raises(VukeryError, match=f"the media port, {held}, is in use") as raised:
            _start_on(held)

        expect(str(raised.value)).to_contain("media: port: in config/media.yaml")

    @pytest.mark.skipif(shutil.which("lsof") is None, reason="lsof isn't on this computer")
    def it_names_the_process_holding_it_and_its_folder(held):
        expect(ports._holder(held)).to_equal(f"process {os.getpid()} in {Path.cwd()}")

    def it_says_less_when_it_cant_tell_what_holds_it(monkeypatch):
        def no_lsof(*_, **__):
            raise OSError("no lsof")

        monkeypatch.setattr(subprocess, "run", no_lsof)

        expect(str(ports.taken(5051))).to_contain("the media port, 5051, is in use. Another")

    def it_names_the_process_without_a_folder_when_lsof_gives_none(monkeypatch):
        answers = iter(["40544\n", ""])

        def lsof(*_, **__):
            return subprocess.CompletedProcess([], 0, stdout=next(answers))

        monkeypatch.setattr(subprocess, "run", lsof)

        expect(ports._holder(5051)).to_equal("process 40544")
