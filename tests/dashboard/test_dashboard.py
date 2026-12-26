"""The vuk me dashboard: what the engine tells it, what it may send back, and where things go."""

import struct
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.dashboard import layout as lay
from vukery.dashboard.state import DashboardState
from vukery.media.arrangement import Arrangement, write_config
from vukery.media.dashboard import DashboardConfig
from vukery.testing import GameRig, expect

EXAMPLES = Path(__file__).parents[2] / "examples"


@pytest.fixture
def rig():
    game = GameRig(EXAMPLES / "basic", has_dashboard=True)
    yield game
    game.stop()


def _from_dashboard(rig, **message):
    rig.machine.media.handle(message, from_dashboard=True)
    rig.advance(0.1)


def describe_the_engine_side():
    def it_runs_a_media_server_for_a_game_without_displays(rig):
        expect(rig.machine.media is not None).to_equal(True)
        expect(rig.machine.media_controllers()).to_equal([])  # still no display windows

    def it_sends_the_machine_layout(rig):
        layout = rig.dashboard.layout
        expect([s["name"] for s in layout["switches"]][:2]).to_equal(["s_start", "s_trough1"])
        expect([c["name"] for c in layout["coils"]]).to_equal(
            ["c_trough_eject", "c_left_flipper", "c_right_flipper", "c_left_sling", "c_right_sling"]
        )
        expect(layout["positions"]["playfield"]["l_frenzy"]).to_equal([0.5, 0.54])
        expect(layout["positions"]["backbox"]).to_equal({})
        expect([(m["name"], m["priority"]) for m in layout["modes"]]).to_equal(
            [
                ("maintenance", 2000000),
                ("frenzy", 200),
                ("base", 100),
                ("game", 20),
                ("attract", 10),
                ("final_scores", 10),
            ]
        )
        expect(layout["switch_input"]).to_equal(True)

    def it_follows_switches(rig):
        rig.machine.set_switch("s_target", 1)
        rig.advance(0.1)
        expect(rig.dashboard.is_switch_active("s_target")).to_equal(True)

    def it_follows_lights(rig):
        rig.machine.lights["l_frenzy"].color("ff8800")
        rig.advance(0.1)
        expect(rig.dashboard.light("l_frenzy")).to_equal("ff8800")

    def it_has_no_segment_displays_unless_the_game_does(rig):
        expect(rig.dashboard.layout["segment_displays"]).to_equal([])

    def describe_segment_displays():
        @pytest.fixture
        def rig(tmp_path):
            def edit(config):
                config["segment_displays"] = {
                    "display1": {"number": 1, "size": 4, "default_color": "2e8bff"},
                }

            game = GameRig(basic_machine(tmp_path, edit=edit), has_dashboard=True)
            yield game
            game.stop()

        def it_sends_each_ones_size_and_color(rig):
            expect(rig.dashboard.layout["segment_displays"]).to_equal(
                [{"name": "display1", "size": 4, "color": "2e8bff"}],
            )

        def it_follows_what_they_show(rig):
            rig.machine.segment_displays["display1"].add_text("50", is_flashing=True)
            rig.advance(0.1)
            expect(rig.dashboard.segment_display("display1")).to_equal(("  50", True))

        def it_can_place_them(tmp_path):
            def edit(config):
                config["segment_displays"] = {"display1": {}}
                config["dashboard"] = {"backbox": {"display1": [0.5, 0.8]}}

            game = GameRig(basic_machine(tmp_path, edit=edit), has_dashboard=True)
            expect(game.dashboard.layout["positions"]["backbox"]).to_equal(
                {"display1": [0.5, 0.8]},
            )
            game.stop()

    def it_shows_running_modes_highest_priority_first(rig):
        rig.start_game()
        rig.advance(0.1)
        expect(rig.dashboard.devices["modes"]).to_equal([["base", 100], ["game", 20]])

    def it_shows_balls_in_the_trough(rig):
        rig.advance(0.1)  # the next state update
        expect(rig.dashboard.device_lines()[0]).to_equal("bd_trough  3/3 balls")
        rig.start_game()
        rig.advance(0.1)
        expect(rig.dashboard.device_lines()[0]).to_equal("bd_trough  2/3 balls")

    def it_flashes_a_pulsed_coil(rig):
        rig.machine.coils["c_left_sling"].pulse()
        rig.advance(0.1)
        expect(rig.dashboard.is_coil_on("c_left_sling")).to_equal(True)
        rig.advance(1)
        expect(rig.dashboard.is_coil_on("c_left_sling")).to_equal(False)

    def it_shows_a_flipper_coil_on_while_its_button_is_held(rig):
        rig.start_game()
        rig.machine.set_switch("s_left_flipper", 1)
        rig.advance(0.1)
        expect(rig.dashboard.is_coil_on("c_left_flipper")).to_equal(True)
        expect(rig.dashboard.is_coil_on("c_right_flipper")).to_equal(False)


def describe_artwork():  # assets/images/playfield.* and backbox.* in the machine folder
    def it_draws_vukerys_own_without_the_machines(rig):
        artwork = rig.dashboard.layout["artwork"]
        expect(artwork["playfield"]["own"]).to_be_false()
        expect(artwork["playfield"]["file"]).to_contain("vukery/assets/playfield.jpg")
        expect(artwork["backbox"]["own"]).to_be_false()

    def it_draws_the_machines_own_playfield_or_backbox(tmp_path):
        from tests.helpers import basic_machine

        folder = basic_machine(
            tmp_path,
            files={
                "assets/images/playfield.png": "a picture",
                "assets/images/backbox.JPG": "another",
            },
        )
        mine = GameRig(folder, has_dashboard=True)
        try:
            artwork = mine.dashboard.layout["artwork"]
            expect(artwork["playfield"]).to_equal(
                {"file": str(folder / "assets/images/playfield.png"), "own": True}
            )
            # found whatever the case
            expect(artwork["backbox"]["file"].lower()).to_contain("backbox.jpg")
            expect(artwork["backbox"]["own"]).to_be_true()
        finally:
            mine.stop()

    def it_gives_the_full_path_for_a_machine_started_from_its_own_folder(tmp_path, monkeypatch):
        from tests.helpers import basic_machine

        folder = basic_machine(tmp_path, files={"assets/images/playfield.png": "a picture"})
        monkeypatch.chdir(folder)
        # vuk me in the machine folder (the dashboard may run elsewhere)
        mine = GameRig(".", has_dashboard=True)
        try:
            expect(mine.dashboard.layout["artwork"]["playfield"]["file"]).to_equal(
                str(folder.resolve() / "assets/images/playfield.png")
            )
        finally:
            mine.stop()

    def it_finds_assets_by_name_whatever_the_extension(tmp_path):
        from vukery.core.assets import IMAGE_FILES, find

        (tmp_path / "assets" / "images").mkdir(parents=True)
        (tmp_path / "assets" / "images" / "attract.jpeg").write_text("x")
        expect(find(tmp_path, "images", "attract", IMAGE_FILES).name).to_equal("attract.jpeg")
        expect(find(tmp_path, "images", "missing", IMAGE_FILES)).to_be_none()


def describe_what_the_dashboard_can_send():
    def it_presses_switches(rig):
        _from_dashboard(rig, type="switch", name="s_start", state=1)
        _from_dashboard(rig, type="switch", name="s_start", state=0)
        expect(rig.game is not None).to_equal(True)

    def it_ignores_switches_from_a_plain_media_controller(rig):
        rig.machine.media.handle(
            {"type": "switch", "name": "s_target", "state": 1},
            from_dashboard=False,
        )
        rig.advance(0.1)
        expect(rig.switches("s_target")).to_be_inactive()

    def it_ignores_switches_that_dont_exist(rig):
        _from_dashboard(rig, type="switch", name="s_nope", state=1)  # logged, not raised

    def it_cues_a_mode(rig):
        _from_dashboard(rig, type="cue", mode="frenzy")
        rig.advance(2)
        expect(rig.mode("frenzy")).to_be_running()
        expect(rig.dashboard.is_mode_running("frenzy")).to_equal(True)

    def it_says_which_modes_need_a_cue(rig):
        needs = {m["name"] for m in rig.dashboard.layout["modes"] if m["needs_cue"]}
        expect(needs).to_equal(set())         # frenzy has its cue; maintenance opens by itself

    def it_cues_one_mode_at_a_time(rig):
        _from_dashboard(rig, type="cue", mode="frenzy")
        _from_dashboard(rig, type="cue", mode="maintenance")   # logged and left
        rig.advance(2)
        expect(rig.mode("maintenance")).to_be_stopped()

    def it_ignores_a_cue_for_a_mode_that_doesnt_exist(rig):
        _from_dashboard(rig, type="cue", mode="frenz")          # logged, not raised

    def it_ignores_cues_on_real_hardware(rig, monkeypatch):
        monkeypatch.setattr(rig.machine, "is_platform_simulated", lambda: False)
        _from_dashboard(rig, type="cue", mode="frenzy")
        rig.advance(2)
        expect(rig.game).to_be_none()

    def it_ignores_switches_on_real_hardware(rig, monkeypatch):
        monkeypatch.setattr(rig.machine, "is_platform_simulated", lambda: False)
        _from_dashboard(rig, type="switch", name="s_target", state=1)
        expect(rig.switches("s_target")).to_be_inactive()

    def it_can_never_fire_a_coil(rig):
        rig.start_game()
        drivers = {name: list(coil.hw_driver.pulses) for name, coil in rig.machine.coils.items()}
        for message in (
            {"type": "pulse", "coil": "c_left_sling"},
            {"type": "coil", "name": "c_left_sling"},
            {"type": "enable", "name": "c_left_flipper"},
            {"type": "switch", "name": "c_left_sling", "state": 1},
        ):
            _from_dashboard(rig, **message)
        expect({name: list(c.hw_driver.pulses) for name, c in rig.machine.coils.items()}).to_equal(
            drivers
        )
        expect(rig.machine.coils["c_left_flipper"].is_enabled).to_equal(False)


def describe_the_dashboard_config():
    def it_takes_positions_from_zero_to_one():
        config = DashboardConfig.from_yaml(
            {"playfield": {"s_target": [0.5, 1]}, "backbox": {"l_x": [0, 0]}}
        )
        expect(config.positions).to_equal(
            {"backbox": {"l_x": (0.0, 0.0)}, "playfield": {"s_target": (0.5, 1.0)}}
        )

    def it_rejects_positions_off_the_pane():
        with pytest.raises(ConfigError, match="from 0 to 1"):
            DashboardConfig.from_yaml({"playfield": {"s_target": [1.5, 0.5]}})

    def it_rejects_a_switch_in_two_places():
        with pytest.raises(ConfigError, match="not both"):
            DashboardConfig.from_yaml(
                {"playfield": {"s_target": [0.5, 0.5]}, "backbox": {"s_target": [0.5, 0.5]}}
            )

    def it_rejects_names_that_arent_switches_or_lights(tmp_path):
        import shutil

        game = tmp_path / "game"
        shutil.copytree(EXAMPLES / "basic", game, ignore=shutil.ignore_patterns("data"))
        config = game / "config" / "dashboard.yaml"
        config.write_text(
            config.read_text().replace("s_target: [0.5, 0.62]", "s_targte: [0.5, 0.62]")
        )
        with pytest.raises(ConfigError, match="no switch, light or segment display named s_targte"):
            GameRig(game)

    def it_needs_a_true_or_false_full_screen():
        with pytest.raises(ConfigError, match="is_full_screen"):
            DashboardConfig.from_yaml({"is_full_screen": 1})

    def it_says_whether_vuk_me_opens_full_screen():
        expect(DashboardConfig.from_yaml({}).is_full_screen).to_equal(False)
        expect(DashboardConfig.from_yaml({"is_full_screen": True}).is_full_screen).to_equal(True)

    def it_needs_a_true_or_false_lock():
        with pytest.raises(ConfigError, match="is_arrangement_locked"):
            DashboardConfig.from_yaml({"is_arrangement_locked": "yes"})


def describe_the_layout():
    def it_has_a_list_the_backbox_over_the_displays_and_the_playfield():
        panes = lay.panes(1280, 800, Arrangement.default(["main", "apron"]))
        # 40%, less the margins
        expect(round(panes["list"].w)).to_equal(504)
        expect(round(panes["list"].h)).to_equal(792)                          # full height
        expect(panes["main"].x).to_equal(panes["backbox"].x)
        expect(panes["backbox"].y > panes["main"].y > panes["apron"].y).to_equal(True)
        expect(panes["playfield"].x > panes["backbox"].x > panes["list"].x).to_equal(True)

    def it_sizes_the_playfield_for_its_shape_and_gives_the_middle_column_the_rest():
        panes = lay.panes(1280, 800)
        # a 1:2 playfield at full height
        expect(round(lay.playfield_width(1280, 800))).to_equal(393)
        expect(round(panes["backbox"].x + panes["backbox"].w + 8)).to_equal(
            round(panes["playfield"].x)
        )

    def it_keeps_the_playfield_to_a_third_of_the_window():
        expect(lay.playfield_width(1000, 1200)).to_equal(330.0)

    def it_fits_a_display_in_its_pane_keeping_its_shape():
        screen = lay.fit(lay.Rect(0, 0, 400, 400), 1920, 720)
        expect((screen.w, round(screen.h), round(screen.y))).to_equal((400.0, 150, 125))

    def it_lists_segment_displays_after_the_lights_when_there_are_any():
        layout = {"segment_displays": [{"name": "display1", "size": 7}]}
        rows, _ = lay.list_rows(layout)
        expect([r.name for r in rows if r.kind == "title"]).to_equal(
            ["Game", "Modes", "Switches", "Lights", "Segment displays", "Coils", "Devices"]
        )

    def it_lists_every_mode_after_the_game(rig):
        rows, _ = lay.list_rows(rig.dashboard.layout)
        expect([r.name for r in rows if r.kind == "mode"]).to_equal(
            ["maintenance", "frenzy", "base", "game", "attract", "final_scores"]   # highest first
        )

    def describe_a_segment_display():
        def it_is_as_wide_as_its_digits_and_centered_where_its_placed():
            area = lay.Rect(0, 0, 1000, 1000)
            four, seven = (lay.segment_display_rect(area, 0.5, 0.5, n) for n in (4, 7))
            expect(seven.w > four.w).to_equal(True)
            expect((seven.x + seven.w / 2, seven.y + seven.h / 2)).to_equal((500.0, 500.0))

        def it_puts_every_digit_and_segment_inside_its_glass():
            display = lay.segment_display_rect(lay.Rect(0, 0, 1000, 1000), 0.5, 0.5, 7)
            cells = lay.digit_cells(display, 7)
            bars = [bar for cell in cells for bar in lay.segments(cell).values()]
            inside = all(
                display.contains(bar.x, bar.y)
                and display.contains(bar.x + bar.w - 0.01, bar.y + bar.h - 0.01)
                for bar in bars
            )
            expect((len(bars), inside)).to_equal((49, True))
            expect(cells[0].x < cells[1].x).to_equal(True)

    def it_lists_the_game_then_modes_switches_lights_coils_and_devices(rig):
        rows, _ = lay.list_rows(rig.dashboard.layout)
        expect([r.name for r in rows if r.kind == "title"]).to_equal(
            ["Game", "Modes", "Switches", "Lights", "Coils", "Devices"]
        )

    def it_puts_each_section_in_two_columns_the_left_one_first(rig):
        rows, _ = lay.list_rows(rig.dashboard.layout)
        # 9 in examples/basic: 5 on the left, 4 on the right
        switches = [r for r in rows if r.kind == "switch"]
        expect([r.column for r in switches]).to_equal([0, 0, 0, 0, 0, 1, 1, 1, 1])
        expect(switches[5].top).to_equal(switches[0].top)

    def it_gives_every_row_a_fixed_height_so_text_never_shrinks(rig):
        rows, total = lay.list_rows(rig.dashboard.layout)
        expect({r.height for r in rows if r.kind in ("switch", "light", "coil")}).to_equal(
            {lay.ROW}
        )
        expect(total > 0).to_equal(True)

    def describe_the_scrollbar():
        def it_fills_the_track_when_everything_fits():
            track = lay.Rect(0, 0, 10, 300)
            expect(lay.thumb(track, 200, 300, 0)).to_equal(track)

        def it_moves_down_as_the_list_scrolls():
            track = lay.Rect(0, 0, 10, 300)
            top = lay.thumb(track, 900, 300, 0)
            bottom = lay.thumb(track, 900, 300, 600)
            expect((round(top.h), round(top.y), round(bottom.y))).to_equal((100, 200, 0))


def describe_the_game_pane():
    def it_says_when_no_game_is_running():
        state = DashboardState()
        expect(state.game_lines()[0]).to_equal("No game in progress")

    def it_lists_the_players(rig):
        rig.start_game(players=2)
        rig.switch("s_target")
        rig.advance(0.1)
        lines = rig.dashboard.game_lines()
        expect(lines).to_equal(["Player 1 of 2   Ball 1", "> P1  1,000", "  P2  0"])

    def it_knows_which_modes_are_running(rig):
        rig.start_game()
        rig.advance(0.1)
        expect(rig.dashboard.is_mode_running("base")).to_equal(True)
        expect(rig.dashboard.is_mode_running("frenzy")).to_equal(False)


def describe_the_arrangement():
    def it_stores_the_lists_width_and_the_middle_columns_heights():
        panes = Arrangement.default(["dmd"]).to_panes()
        expect(panes).to_equal(
            {"list": {"width": 40.0}, "backbox": {"height": 55.0}, "dmd": {"height": 45.0}}
        )

    def it_reads_back_what_it_writes():
        arrangement = Arrangement(
            x1=35.0,
            stack=(("backbox", 60.0), ("main", 25.0), ("apron", 15.0)),
        )
        expect(Arrangement.from_panes(arrangement.to_panes(), ["main", "apron"])).to_equal(
            arrangement
        )

    def it_ignores_widths_it_works_out_itself():  # files from before the playfield sized itself
        old = {
            "list": {"width": 40.0, "height": 100.0},
            "backbox": {"width": 35.0, "height": 100.0},
            "playfield": {"width": 25.0, "height": 100.0},
        }
        expect(Arrangement.from_panes(old)).to_equal(Arrangement())

    def it_rejects_heights_that_dont_add_up():
        with pytest.raises(ConfigError, match="add up to 120.0"):
            Arrangement.from_panes({"backbox": {"height": 70.0}, "dmd": {"height": 50.0}}, ["dmd"])

    def it_rejects_a_list_wider_than_half_the_window():
        with pytest.raises(ConfigError, match="list: width"):
            Arrangement.from_panes({"list": {"width": 60.0}})

    def it_rejects_unknown_panes():
        with pytest.raises(ConfigError, match="no pane named switches"):
            Arrangement.from_panes({"switches": {"width": 10, "height": 10}})

    def describe_dragging_an_edge():
        def it_rounds_to_a_tenth_of_a_percent():
            expect(Arrangement().drag("x1", 33.3333).x1).to_equal(33.3)

        def it_keeps_the_list_between_five_percent_and_half_the_window():
            expect(Arrangement().drag("x1", 80.0).x1).to_equal(50.0)
            expect(Arrangement().drag("x1", 0.0).x1).to_equal(5.0)

        def it_moves_the_edge_between_the_backbox_and_a_display():
            moved = Arrangement.default(["dmd"]).drag("y1", 70.0)
            expect(moved.stack).to_equal((("backbox", 70.0), ("dmd", 30.0)))


def describe_config_dashboard_yaml():
    def it_saves_every_pane_and_place(tmp_path):
        path = tmp_path / "dashboard.yaml"
        path.write_text("dashboard:\n  is_arrangement_locked: false\n")
        positions = {"backbox": {"l_frenzy": [0.25, 0.5]}, "playfield": {"s_target": [0.5, 0.62]}}
        write_config(path, Arrangement().drag("x1", 33.33), positions)
        config = DashboardConfig.from_yaml(yaml.safe_load(path.read_text())["dashboard"])
        expect(config.arrangement.x1).to_equal(33.3)
        expect(config.positions["backbox"]).to_equal({"l_frenzy": (0.25, 0.5)})
        expect(path.read_text()).to_contain("    list:\n      width: 33.3\n")

    def it_keeps_full_screen_when_it_saves(tmp_path):
        path = tmp_path / "dashboard.yaml"
        path.write_text("dashboard:\n  is_full_screen: true\n")
        write_config(path, Arrangement(), None)
        config = DashboardConfig.from_yaml(yaml.safe_load(path.read_text())["dashboard"])
        expect(config.is_full_screen).to_equal(True)

    def it_is_where_the_examples_keep_their_dashboard(rig):
        expect(
            rig.dashboard.layout["config_file"].endswith("examples/basic/config/dashboard.yaml")
        ).to_equal(True)
        expect(rig.dashboard.layout["panes"]).to_equal(Arrangement().to_panes())
        expect(rig.dashboard.layout["is_arrangement_locked"]).to_equal(False)


class _Window:  # what the view needs from a pyglet window, for specs
    width, height = 1000, 800
    fullscreen = False

    def set_fullscreen(self, is_full):
        self.fullscreen = is_full


def describe_the_dashboard_window():
    def it_has_vukerys_icon(monkeypatch):
        from vukery.dashboard.app import set_icon

        # pyglet's loader needs a display, which CI hasn't: this reads the file it's given
        def load(name, file):
            data = file.read()
            width, height = struct.unpack(">II", data[16:24])     # a PNG's header
            return SimpleNamespace(name=name, width=width, height=height)

        pyglet = types.ModuleType("pyglet")
        pyglet.image = SimpleNamespace(load=load)
        monkeypatch.setitem(sys.modules, "pyglet", pyglet)
        icons = []
        window = _Window()
        window.set_icon = lambda *images: icons.extend(images)
        set_icon(window)

        expect([(icon.name, icon.width, icon.height) for icon in icons]).to_equal(
            [("icon.png", 256, 256)]
        )

    def _view(tmp_path, lock=False, positions=None):
        from vukery.dashboard.app import DashboardView

        clock = {"now": 0.0}
        sent = []
        state = DashboardState()
        state.apply(
            {
                "type": "welcome",
                "displays": {},
                "slides": {},
                "showing": {},
                "players": {},
                "state": {},
                "dashboard": {
                    "panes": Arrangement().to_panes(),
                    "is_arrangement_locked": lock,
                    "config_file": str(tmp_path / "dashboard.yaml"),
                    "switch_input": True,
                    "modes": [
                        {"name": "frenzy", "priority": 200},
                        {"name": "base", "priority": 100},
                        {"name": "hurry", "priority": 100, "needs_cue": True},
                    ],
                    "switches": [{"name": "s_target", "tags": []}],
                    "lights": [{"name": "l_frenzy"}],
                    "positions": positions or {"backbox": {}, "playfield": {}},
                },
            }
        )
        view = DashboardView(_Window(), state, sent.append, now=lambda: clock["now"])
        return view, sent, clock

    def _row(view, name):
        rect = next(r for r, n, _ in view.list_hits if n == name)
        return rect.x + 40, rect.y + rect.h / 2

    def _saved(tmp_path):
        return yaml.safe_load((tmp_path / "dashboard.yaml").read_text())["dashboard"]

    def it_drags_an_edge_and_saves_on_release(tmp_path):
        view, _, _ = _view(tmp_path)
        view.press(400, 400)  # the list's edge (40% of 1000)
        view.drag_to(300, 400)
        view.release(300, 400)
        expect(_saved(tmp_path)["panes"]["list"]).to_equal({"width": 30.0})

    def it_taps_a_switch_on_a_quick_click(tmp_path):
        view, sent, clock = _view(tmp_path)
        view.press(*_row(view, "s_target"))
        view.release(*_row(view, "s_target"))
        clock["now"] = 0.1
        view.tick()
        expect([m["state"] for m in sent]).to_equal([1, 0])

    def it_holds_a_switch_while_the_button_is_down(tmp_path):
        view, sent, clock = _view(tmp_path)
        view.press(*_row(view, "s_target"))
        clock["now"] = 0.2
        view.tick()
        expect(sent).to_equal([{"type": "switch", "name": "s_target", "state": 1}])
        view.release(*_row(view, "s_target"))
        expect(sent[-1]["state"]).to_equal(0)

    def it_cues_a_mode_on_a_click(tmp_path):
        view, sent, _ = _view(tmp_path)
        view.press(*_row(view, "frenzy"))
        view.release(*_row(view, "frenzy"))
        expect(sent).to_equal([{"type": "cue", "mode": "frenzy"}])

    def it_does_nothing_for_a_mode_that_needs_a_cue(tmp_path):
        view, sent, _ = _view(tmp_path)
        view.press(*_row(view, "hurry"))
        view.release(*_row(view, "hurry"))
        expect(sent).to_equal([])

    def it_never_places_a_mode(tmp_path):
        view, sent, _ = _view(tmp_path)
        field = view.area("playfield")
        view.press(*_row(view, "frenzy"))
        view.drag_to(*field.at(0.5, 0.5))
        view.release(*field.at(0.5, 0.5))
        expect((tmp_path / "dashboard.yaml").exists()).to_equal(False)
        expect(sent).to_equal([])                       # nor cues it, let go elsewhere

    def it_places_a_switch_dragged_onto_the_playfield(tmp_path):
        view, sent, _ = _view(tmp_path)
        field = view.area("playfield")
        view.press(*_row(view, "s_target"))
        view.drag_to(field.x + field.w / 2, field.y + field.h / 4)
        view.release(field.x + field.w / 2, field.y + field.h / 4)
        expect(sent).to_equal([])  # placing it never presses it
        expect(_saved(tmp_path)["playfield"]).to_equal({"s_target": [0.5, 0.25]})

    def it_places_a_switch_held_a_moment_before_its_dragged(tmp_path):
        view, sent, clock = _view(tmp_path)
        field = view.area("playfield")
        view.press(*_row(view, "s_target"))
        clock["now"] = 0.3
        view.tick()                                     # held still: pressed
        view.drag_to(field.x + field.w / 2, field.y + field.h / 4)
        view.release(field.x + field.w / 2, field.y + field.h / 4)
        expect([m["state"] for m in sent]).to_equal([1, 0])   # let go as it's carried
        expect(_saved(tmp_path)["playfield"]).to_equal({"s_target": [0.5, 0.25]})

    def it_moves_a_light_from_the_playfield_to_the_backbox(tmp_path):
        view, _, _ = _view(
            tmp_path,
            positions={"backbox": {}, "playfield": {"l_frenzy": [0.5, 0.5]}},
        )
        field, box = view.area("playfield"), view.area("backbox")
        view.press(*field.at(0.5, 0.5))
        view.drag_to(*box.at(0.1, 0.9))
        view.release(*box.at(0.1, 0.9))
        saved = _saved(tmp_path)
        expect((saved.get("playfield"), saved["backbox"])).to_equal(
            (None, {"l_frenzy": [0.1, 0.9]})
        )

    def it_takes_a_switch_off_when_dropped_on_the_list(tmp_path):
        view, _, _ = _view(
            tmp_path,
            positions={"backbox": {}, "playfield": {"s_target": [0.5, 0.5]}},
        )
        view.press(*view.area("playfield").at(0.5, 0.5))
        view.drag_to(100, 400)
        view.release(100, 400)
        expect(_saved(tmp_path).get("playfield")).to_equal(None)

    def it_changes_nothing_when_the_arrangement_is_locked(tmp_path):
        view, _, _ = _view(tmp_path, lock=True)
        view.press(400, 400)
        view.drag_to(300, 400)
        view.release(300, 400)
        field = view.area("playfield")
        view.press(*_row(view, "s_target"))
        view.drag_to(*field.at(0.5, 0.5))
        view.release(*field.at(0.5, 0.5))
        expect(view.arrangement).to_equal(Arrangement())
        expect((tmp_path / "dashboard.yaml").exists()).to_equal(False)

    def it_keeps_the_playfield_1_to_2_and_the_backbox_square_however_the_panes_are_sized(tmp_path):
        view, _, _ = _view(tmp_path)
        for edge, percent in (("x1", 50.0), ("x1", 5.0), ("x1", 30.0)):
            view.drag_to(0, 0)  # (nothing grabbed)
            view.arrangement = view.arrangement.drag(edge, percent)
            view.layout_panes()
            field, box = view.area("playfield"), view.area("backbox")
            expect(round(field.h / field.w, 3)).to_equal(2.0)
            expect(round(box.h / box.w, 3)).to_equal(1.0)

    def describe_a_segment_display():
        def _with_display(tmp_path, positions=None, shows=("  1986", False), color=None):
            view, sent, clock = _view(tmp_path, positions=positions)
            display = {"name": "display1", "size": 6} | ({"color": color} if color else {})
            view.state.layout["segment_displays"] = [display]
            view.state.layout_version += 1
            view.take_layout()
            view.state.devices = {"segment_displays": {"display1": list(shows)}}
            return view, sent, clock

        def it_places_one_dragged_into_the_backbox(tmp_path):
            view, sent, _ = _with_display(tmp_path)
            box = view.area("backbox")
            view.press(*_row(view, "display1"))
            view.drag_to(*box.at(0.5, 0.75))
            view.release(*box.at(0.5, 0.75))
            expect(sent).to_equal([])
            expect(_saved(tmp_path)["backbox"]).to_equal({"display1": [0.5, 0.75]})

        def it_can_be_picked_up_anywhere_on_its_glass(tmp_path):
            view, _, _ = _with_display(
                tmp_path,
                positions={"backbox": {"display1": [0.5, 0.5]}, "playfield": {}},
            )
            glass = lay.segment_display_rect(view.area("backbox"), 0.5, 0.5, 6)
            expect(view.item_at(glass.x + 2, glass.y + 2)).to_equal(
                ("display1", "segment_display"),
            )

        def it_lights_the_segments_of_each_digit(tmp_path):
            view, _, _ = _with_display(tmp_path)
            lit = [letter for letter in "abcdefg" if view.is_segment_lit("display1", 2, letter)]
            expect("".join(lit)).to_equal("bc")                       # the 1 of 1986
            expect(view.is_segment_lit("display1", 0, "g")).to_equal(False)   # a blank

        def it_glows_in_its_color(tmp_path):
            blue = _with_display(tmp_path, color="2e8bff")[0]
            expect(blue.segment_color("display1")).to_equal((46, 139, 255))
            orange = _with_display(tmp_path)[0]                      # an engine that doesn't say
            expect(orange.segment_color("display1")).to_equal((255, 96, 40))

        def it_blinks_while_its_flashing(tmp_path):
            view, _, clock = _with_display(tmp_path, shows=("  1986", True))
            on = view.is_segment_lit("display1", 5, "a")
            clock["now"] = 0.35
            expect((on, view.is_segment_lit("display1", 5, "a"))).to_equal((True, False))

    def it_scrolls_the_list_with_the_wheel_but_not_past_its_end(tmp_path):
        view, _, _ = _view(tmp_path)
        view.list_total = view.list_area.h + 100
        view.scroll_by(100, 400, -5)
        expect(view.scroll).to_equal(100.0)
        view.scroll_by(100, 400, 5)
        expect(view.scroll).to_equal(0.0)


def describe_full_screen():
    def _welcomed(state, is_full):
        state.apply({"type": "welcome", "displays": {}, "slides": {}, "showing": {},
                     "players": {}, "state": {},
                     "dashboard": {"panes": Arrangement().to_panes(), "is_full_screen": is_full}})

    def it_opens_full_screen_when_the_config_says():
        from vukery.dashboard.app import DashboardView

        state, window = DashboardState(), _Window()
        _welcomed(state, True)
        DashboardView(window, state, [].append).take_layout()
        expect(window.fullscreen).to_equal(True)

    def it_isnt_undone_by_the_engine_welcoming_it_again():
        from vukery.dashboard.app import DashboardView

        state, window = DashboardState(), _Window()
        view = DashboardView(window, state, [].append)
        _welcomed(state, True)
        view.take_layout()
        window.set_fullscreen(False)          # F11
        _welcomed(state, True)                # the engine, restarted
        view.take_layout()
        expect(window.fullscreen).to_equal(False)


def describe_a_macs_full_screen():
    class _Mac:                       # a Mac window's: the green button's full screen
        def __init__(self):
            self.style = 0

        def styleMask(self):
            return self.style

        def toggleFullScreen_(self, _sender):
            self.style ^= 1 << 14

    def it_is_the_green_buttons_a_desktop_of_its_own():
        from vukery.dashboard.full_screen import is_full, make_full

        window = _Window()
        window._nswindow = _Mac()
        make_full(window, True)
        expect((is_full(window), window.fullscreen)).to_equal((True, False))

    def it_knows_when_the_green_button_did_it():
        from vukery.dashboard.full_screen import is_full, make_full

        window = _Window()
        window._nswindow = _Mac()
        window._nswindow.toggleFullScreen_(None)        # clicked
        make_full(window, True)                         # and the config says so too
        expect(is_full(window)).to_equal(True)
