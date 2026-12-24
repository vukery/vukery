"""The vuk me window drawing what the engine says: its panes, the list, the placed switches and
lights, segment displays and the scenes. On a hidden window: on Linux without a screen, pyglet
draws headless (PYGLET_HEADLESS, with EGL)."""

import asyncio
import threading
from pathlib import Path

import pytest

from tests.helpers import basic_machine, needs_a_screen
from vukery.media import protocol
from vukery.testing import GameRig, expect

EXAMPLES = Path(__file__).parents[2] / "examples"


@pytest.fixture
def window():
    import pyglet

    needs_a_screen()
    window = pyglet.window.Window(1200, 800, visible=False)
    yield window
    window.close()


def _drawn(window, example, **options):
    from vukery.dashboard.app import DashboardView

    rig = GameRig(EXAMPLES / example, has_dashboard=True, **options)
    sent = []
    view = DashboardView(window, rig.dashboard, sent.append, now=rig.clock.now)
    view.draw()
    return rig, view, sent


@pytest.fixture
def reference(window):
    rig, view, sent = _drawn(window, "reference")
    yield rig, view, sent
    rig.stop()


@pytest.fixture
def display(window):
    rig, view, sent = _drawn(window, "display")
    yield rig, view, sent
    rig.stop()


def _marks(view, kind):
    return {name: shape for name, mark_kind, shape in view.marks if mark_kind == kind}


def describe_drawing_the_dashboard():
    def it_builds_a_pane_for_each_part(reference):
        _, view, _ = reference
        expect(sorted(view.panes)).to_contain("list")
        expect(view.built_for).to_equal(view._key())

    def it_lists_every_switch_light_and_mode(reference):
        rig, view, _ = reference
        names = {name for _, name, _ in view.list_hits}
        expect(names).to_contain(rig.machine.switches.switches["s_start"].name)
        expect(len(_marks(view, "mode"))).to_be_greater_than(0)

    def it_colors_a_switch_as_its_pressed(reference):
        rig, view, _ = reference
        before = _marks(view, "switch")["s_start"].color

        rig.machine.set_switch("s_start", 1)
        rig.advance(0.1)
        view.draw()

        expect(_marks(view, "switch")["s_start"].color).not_to_equal(before)

    def it_colors_a_light_as_its_lit(reference):
        rig, view, _ = reference
        light = next(iter(_marks(view, "light")))

        rig.machine.lights[light].color("ff0000")
        rig.advance(0.1)
        view.draw()

        expect(tuple(_marks(view, "light")[light].color)[:3]).to_equal((255, 0, 0))

    def it_draws_the_segment_displays_digits(reference):
        rig, view, _ = reference
        name = rig.dashboard.layout["segment_displays"][0]["name"]

        rig.machine.segment_displays[name].add_text("8888")
        rig.advance(0.1)
        view.draw()

        expect(view.segments).not_to_equal([])

    def it_builds_again_when_the_window_changes_size(reference, window):
        _, view, _ = reference
        before = view.built_for

        window.set_size(1000, 700)
        view.layout_panes()
        view.draw()

        expect(view.built_for).not_to_equal(before)

    def it_shows_whats_under_the_pointer(reference):
        _, view, _ = reference
        rect, name, _ = view.spot_hits[0]

        view.hover_at(rect.x + rect.w / 2, rect.y + rect.h / 2)
        view.draw()

        expect(view.hover[0]).to_equal(name)

    def it_draws_what_its_carrying(reference):
        _, view, _ = reference
        rect, name, _ = view.spot_hits[0]

        view.press(rect.x + rect.w / 2, rect.y + rect.h / 2)
        view.drag_to(rect.x + 40, rect.y + 40)
        view.draw()

        expect(view.carried.name).to_equal(name)

    def it_scrolls_a_long_list(reference):
        _, view, _ = reference

        view.scroll_by(*view.list_area.at(0.5, 0.5), -50)
        view.draw()

        expect(view.scroll).to_be_greater_than(0)

    def describe_with_a_display():
        def it_draws_the_scene_its_showing(display):
            rig, view, _ = display

            rig.start_game()
            rig.advance(0.5)
            view.draw()

            expect(rig.dashboard.displays).to_contain("main")

        def it_plays_a_game_through(display):
            rig, view, _ = display
            rig.start_game()

            for _ in range(3):
                rig.drain()
                view.draw()

            expect(rig.machine.game).to_equal(None)


def _recorded(example):
    """What a machine's engine says to a dashboard: its welcome, then a game started."""
    rig = GameRig(EXAMPLES / example)
    said = []
    rig.machine.media.attach(said.append, dashboard=True)

    rig.start_game()
    rig.advance(1)
    rig.machine.set_switch("s_target", 1)
    rig.advance(0.2)

    rig.stop()
    return said


class _Engine(threading.Thread):
    """A machine's engine on a port: it says what it's given, waits a moment, says bye."""

    def __init__(self, said, seconds=0.5):
        super().__init__(daemon=True)
        self.said = said
        self.seconds = seconds
        self.heard = []
        self.ready = threading.Event()

    def run(self):
        asyncio.run(self._serve())

    async def _serve(self):
        done = asyncio.Event()

        async def talk(reader, writer):
            self.heard.append(protocol.decode(await reader.readline()))
            for message in self.said:
                writer.write(protocol.encode(message))
            await writer.drain()
            await asyncio.sleep(self.seconds)
            while not reader.at_eof() and len(reader._buffer):  # what the window sent meanwhile
                self.heard.append(protocol.decode(await reader.readline()))
            writer.write(protocol.encode({"type": "bye"}))
            await writer.drain()
            writer.close()
            done.set()

        server = await asyncio.start_server(talk, "127.0.0.1", 0)
        self.port = server.sockets[0].getsockname()[1]
        self.ready.set()
        async with server:
            await done.wait()


def _engine(said):
    engine = _Engine(said)
    engine.start()
    engine.ready.wait(5)
    return engine


@pytest.fixture
def hidden(monkeypatch):
    """pyglet's windows, opened hidden, and fed some input on their first frame."""
    needs_a_screen()           # before pyglet.window: on macOS, importing it needs a screen

    import pyglet
    from pyglet.window import key, mouse

    opened = []

    class Hidden(pyglet.window.Window):
        def __init__(self, *args, **options):
            options.pop("fullscreen", None)
            options.pop("screen", None)
            super().__init__(*args, **{**options, "visible": False})
            self.fed = False
            opened.append(self)

        def dispatch_events(self):
            super().dispatch_events()
            if self.fed:
                return

            self.fed = True
            self._allow_dispatch_event = True           # now, as pyglet does: not queued
            x, y = self.width // 2, self.height // 2
            self.dispatch_event("on_mouse_motion", x, y, 0, 0)
            self.dispatch_event("on_mouse_press", x, y, mouse.LEFT, 0)
            self.dispatch_event("on_mouse_drag", x + 5, y, 5, 0, mouse.LEFT, 0)
            self.dispatch_event("on_mouse_release", x + 5, y, mouse.LEFT, 0)
            self.dispatch_event("on_mouse_scroll", 10, 10, 0, -1)
            self.dispatch_event("on_key_press", key.A, 0)
            self.dispatch_event("on_key_release", key.A, 0)
            self._allow_dispatch_event = False

    monkeypatch.setattr(pyglet.window, "Window", Hidden)
    return opened


def describe_running_the_windows():
    def it_runs_vuk_me_until_the_engine_says_bye(hidden):
        from vukery.dashboard.app import main

        engine = _engine(_recorded("reference"))

        done = main([str(engine.port), "900x700"])

        expect(done).to_equal(0)
        expect(engine.heard[0]["dashboard"]).to_equal(True)
        expect([window.has_exit for window in hidden]).to_equal([False])

    def it_runs_a_media_controller_until_the_engine_says_bye(hidden):
        from vukery.mc.app import Opening, run

        engine = _engine(_recorded("display"))

        done = run(engine.port, {"main": {"width": 800, "height": 480}}, Opening(is_windowed=True))

        expect(done).to_equal(0)
        expect(engine.heard[0]["displays"]).to_equal(["main"])

    def it_runs_one_full_screen(hidden):
        from vukery.mc.app import Opening, run

        engine = _engine(_recorded("display"))

        run(engine.port, {"main": {"width": 800, "height": 480, "screen": 0}}, Opening(only="main"))

        expect(len(hidden)).to_equal(1)

    def it_runs_from_the_command_line(hidden, tmp_path):
        from vukery.mc.__main__ import main

        engine = _engine(_recorded("display"))
        folder = basic_machine(
            tmp_path,
            example="display",
            edit=lambda config: config.setdefault("media", {}).update({"port": engine.port}),
        )

        expect(main([str(folder), "--windowed", "--display", "main"])).to_equal(0)

    def it_explains_a_machine_it_cant_load(capsys, tmp_path):
        from vukery.mc.__main__ import main

        expect(main([str(tmp_path)])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("vukery.mc:")

    def it_explains_pyglet_is_missing(monkeypatch, capsys):
        import sys

        from vukery.mc.__main__ import main

        monkeypatch.setitem(sys.modules, "vukery.mc.app", None)

        expect(main([str(EXAMPLES / "display")])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("pyglet is missing")
