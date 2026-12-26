"""The table drawn in vuk me's window: Comet Chasers' balls, flippers, drop targets and plastics,
its maps (F2, F5), its rings and gates, and F3's handles, dragged and saved. On a hidden window,
as the dashboard's drawing specs are."""

import shutil
from pathlib import Path

import pytest
import yaml

from tests.helpers import needs_a_screen
from vukery.testing import GameRig, expect

COMETS = Path(__file__).parents[2] / "examples" / "comets"


class Drawn:
    """Comet Chasers, a copy, drawn in a hidden window a frame at a time."""

    def __init__(self, window, game_dir):
        from vukery.dashboard.app import DashboardView
        from vukery.dashboard.balls import Balls
        from vukery.dashboard.table_editing import TableEditing

        self.rig = GameRig(game_dir, has_dashboard=True)
        self.now, self.window = 0.0, window
        self.balls = Balls(self.rig.dashboard, lambda _message: None, lambda: self.now)
        self.view = DashboardView(window, self.rig.dashboard, self.balls.tell,
                                  now=self.rig.clock.now)
        self.editing = TableEditing(self.balls, self.view)

    def frames(self, count=1):
        for _ in range(count):
            self.now += 1 / 60
            self.rig.advance(1 / 60)
            self.view.draw(between=lambda: self.balls.frame(self.area))
            self.editing.draw()

    @property
    def area(self):
        return self.view.area("playfield")

    def on_screen(self, x, y):
        """A place on the table (widths), in the window's pixels."""
        area = self.area
        return area.x + x * area.w, area.y + y / self.balls.play.setup.length * area.h


@pytest.fixture
def drawn(tmp_path):
    import pyglet

    needs_a_screen()
    shutil.copytree(COMETS, tmp_path / "comets", ignore=shutil.ignore_patterns("data", "log"))
    window = pyglet.window.Window(1200, 800, visible=False)
    drawn = Drawn(window, tmp_path / "comets")
    drawn.rig.start_game()
    drawn.frames(30)
    yield drawn
    drawn.rig.stop()
    window.close()


def describe_drawing_the_table():
    def it_draws_each_ball_and_flipper(drawn):
        table = drawn.balls.play.table
        table.add(0.3, 1.3)
        table.add(0.45, 1.79, level="observatory")
        drawn.frames()
        expect(len(drawn.balls.drawn.balls)).to_equal(len(table.balls))
        expect(sorted(drawn.balls.drawn.flippers)).to_equal(sorted(f.name for f in table.flippers))
        expect(sorted(drawn.balls.drawn.targets)).to_equal(
            ["s_meteor_1", "s_meteor_2", "s_meteor_3"])           # by their switches

    def it_rings_no_ball_under_a_clear_plastic_seen_through_it(drawn):
        from vukery.dashboard.table_sprites import _covers

        ball = drawn.balls.play.table.add(0.12, 1.4)          # under the ramp's plastic
        drawn.frames()
        cover = drawn.balls.drawn.covers["playfield"]
        expect(_covers(cover, ball, drawn.balls.play.setup.length)).to_be_false()

    def it_shows_each_map_and_the_rings_and_gates_over_it(drawn):
        for is_painted in (False, True):
            drawn.balls.showing, drawn.balls.is_painted_map = "playfield", is_painted
            drawn.frames()
        drawn.balls.has_plastics = False
        drawn.frames()
        expect(drawn.balls.drawn.painted["playfield"].opacity).to_equal(128)

    def it_draws_more_balls_as_more_come(drawn):
        for x in (0.3, 0.4, 0.5, 0.6):
            drawn.balls.play.table.add(x, 1.3)
            drawn.frames()
        expect(len(drawn.balls.drawn.balls)).to_equal(len(drawn.balls.play.table.balls))


def describe_editing_the_table_in_the_window():
    def it_moves_a_flipper_dragged_by_its_pivot_and_saves_it(drawn):
        expect(drawn.editing.key_press("f3")).to_be_true()
        drawn.frames()
        flipper = drawn.balls.play.table.flippers[0]
        expect(drawn.editing.press(*drawn.on_screen(*flipper.shape.pivot), 0)).to_be_true()
        x, y = flipper.shape.pivot
        expect(drawn.editing.drag(*drawn.on_screen(x + 0.02, y))).to_be_true()
        expect(drawn.editing.release()).to_be_true()
        drawn.frames()

        expect(round(flipper.shape.pivot[0], 2)).to_equal(round(x + 0.02, 2))
        saved = yaml.safe_load(Path(drawn.view.state.layout["table_file"]).read_text())
        pivot = saved["dashboard"]["table"]["flippers"][flipper.name]["pivot"]
        expect(round(pivot[0], 2)).to_equal(round(x + 0.02, 2))

    def it_takes_nothing_pressed_away_from_every_handle(drawn):
        drawn.editing.key_press("f3")
        expect(drawn.editing.press(*drawn.on_screen(0.5, 1.9), 0)).to_be_false()
        expect(drawn.editing.drag(10, 10)).to_be_false()
        expect(drawn.editing.release()).to_be_false()

    def it_does_nothing_with_the_mouse_until_f3(drawn):
        expect(drawn.editing.press(10, 10, 0)).to_be_false()
        expect(drawn.editing.drag(10, 10)).to_be_false()
        expect(drawn.editing.release()).to_be_false()
        expect(drawn.editing.key_press("x")).to_be_false()

    def it_stops_editing_on_f3_again(drawn):
        drawn.editing.key_press("f3")
        drawn.editing.key_press("f3")
        expect(drawn.editing.editor).to_be_none()
        expect(drawn.balls.has_spots).to_be_false()


def describe_a_sprites_mipmaps():
    def it_draws_the_sprite_without_them_where_opengl_wont_make_them(monkeypatch):
        import pyglet
        from pyglet.gl.lib import GLException

        from vukery.dashboard.table_sprites import _smooth

        needs_a_screen()
        window = pyglet.window.Window(100, 100, visible=False)
        refusals = []

        def refuse(_target):
            refusals.append(_target)
            raise GLException("invalid value")

        monkeypatch.setattr(pyglet.gl, "glGenerateMipmap", refuse)
        flipper = Path(__file__).parents[2] / "vukery" / "assets" / "table" / "flipper.png"
        texture = _smooth(str(flipper))
        window.close()
        expect(len(refusals)).to_equal(1)
        expect((texture.width, texture.height)).to_equal((384, 112))
