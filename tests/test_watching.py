"""vuk me --from: the dashboard, watching a machine that's running."""

import asyncio
import os
from pathlib import Path

from tests.helpers import basic_machine
from vukery import watching
from vukery.core.clock import RealClock
from vukery.core.machine import Machine
from vukery.mc.app import relocated
from vukery.media import protocol
from vukery.testing import expect

HELLO = {"type": "hello", "version": protocol.VERSION, "displays": [], "audio": False}


def _talk(game_dir, hello, then):
    """A dashboard connects with ``hello``, sends ``then``: the welcome, and the machine."""
    loop = asyncio.new_event_loop()
    # development: a dashboard's switch changes count there (vuk me)
    machine = Machine.from_folder(
        game_dir,
        env="development",
        clock=RealClock(loop),
        dashboard=True,
    )

    async def scenario():
        machine.media.port = 0
        await machine.start()
        port = machine.media._server.sockets[0].getsockname()[1]
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(protocol.encode(hello))
        welcome = protocol.decode(await reader.readline())
        writer.write(protocol.encode(then))
        await writer.drain()
        await asyncio.sleep(0.2)
        writer.close()
        return welcome

    try:
        return loop.run_until_complete(scenario()), machine
    finally:
        machine.stop("test")
        pending = [t for t in asyncio.all_tasks(loop) if not t.done()]
        for task in pending:
            task.cancel()
        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        loop.close()


def describe_a_watching_dashboard():
    SWITCH = {"type": "switch", "name": "s_target", "state": 1}

    def it_gets_the_machine_and_where_its_game_is(tmp_path):
        game_dir = basic_machine(tmp_path)

        welcome, _ = _talk(game_dir, {**HELLO, "dashboard": True, "watch": True}, SWITCH)

        expect(welcome["type"]).to_equal("welcome")
        expect(welcome).to_contain("dashboard")              # the layout, and the devices' state
        expect(welcome["game_dir"]).to_equal(str(game_dir.resolve()))

    def it_changes_nothing(tmp_path):
        watching_hello = {**HELLO, "dashboard": True, "watch": True}

        _, machine = _talk(basic_machine(tmp_path), watching_hello, SWITCH)

        expect(machine.switches["s_target"].state).to_equal(0)

    def it_differs_from_vuk_mes_own(tmp_path):
        _, machine = _talk(basic_machine(tmp_path), {**HELLO, "dashboard": True}, SWITCH)

        expect(machine.switches["s_target"].state).to_equal(1)


def describe_finding_the_machines_files_here():
    def it_swaps_the_machines_game_folder_for_this_one():
        message = {
            "type": "welcome",
            "images": {"car": {"file": "/home/vukery/game/assets/images/car.png", "width": 8}},
            "fonts": [{"file": "/usr/share/fonts/dejavu.ttf"}],
        }

        moved = relocated(message, "/home/vukery/game", Path("/Users/me/grand-prix"))

        car = moved["images"]["car"]
        expect(car["file"]).to_equal("/Users/me/grand-prix/assets/images/car.png")
        expect(car["width"]).to_equal(8)
        expect(moved["fonts"][0]["file"]).to_equal("/usr/share/fonts/dejavu.ttf")   # not the game's

    def it_leaves_a_folder_only_starting_the_same_alone():
        moved = relocated("/home/vukery/game2/a.png", "/home/vukery/game", Path("/here"))

        expect(moved).to_equal("/home/vukery/game2/a.png")


def describe_vuk_me_from():
    def it_says_when_the_machine_cant_be_reached(tmp_path, monkeypatch, capsys):
        # an ssh that fails at once, as one that can't connect does
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        (bin_dir / "ssh").write_text("#!/bin/sh\nexit 255\n")
        (bin_dir / "ssh").chmod(0o755)
        monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")

        code = watching.main(basic_machine(tmp_path), "nowhere.local")

        expect(code).to_equal(1)
        expect(capsys.readouterr().err).to_contain("can't reach nowhere.local over ssh")

    def it_finds_the_machines_media_port_in_its_production_config(tmp_path):
        game_dir = basic_machine(
            tmp_path,
            files={"config/environments/production.yaml": "media:\n  port: 5099\n"},
        )

        expect(watching._machine_port(game_dir)).to_equal(5099)
