"""Balls on vuk me's playfield: what the engine tells the dashboard of its table, and the mouse
and keys on it."""

from pathlib import Path

import pytest

from vukery.core.errors import ConfigError
from vukery.dashboard.balls import Balls
from vukery.dashboard.layout import Rect
from vukery.dashboard.table_keys import TableKeys
from vukery.media.dashboard import table
from vukery.table.setup import Device
from vukery.table.table import Spot
from vukery.testing import GameRig, expect

EXAMPLES = Path(__file__).parents[2] / "examples"
AREA = Rect(100, 0, 400, 800)     # the playfield pane: 1 width is 400 pixels
SHIFT = 1


class _Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class _NotDrawn:
    def draw(self, *_):
        pass


@pytest.fixture
def on_it():
    rig, balls, sent, clock = _balls()
    yield rig, balls, sent, clock
    rig.stop()


def _balls(example="lanes"):
    rig = GameRig(EXAMPLES / example, has_dashboard=True)
    sent, clock = [], _Clock()
    balls = Balls(rig.dashboard, sent.append, clock, lambda _: _NotDrawn())
    balls.frame(AREA)
    return rig, balls, sent, clock


def _frames(balls, clock, seconds):
    for _ in range(round(seconds * 60)):
        clock.now += 1 / 60
        balls.frame(AREA)


def describe_what_the_engine_tells_of_its_table():
    def it_has_vukerys_own_on_vukerys_picture(tmp_path):
        described = table(tmp_path, None, tmp_path / "data")
        expect(described["is_vukerys"]).to_be_true()
        expect(Path(described["levels"]["playfield"]["map"]).name).to_equal("playfield.png")

    def it_has_none_on_a_games_own_picture_without_a_map(tmp_path):
        (tmp_path / "assets" / "images").mkdir(parents=True)
        (tmp_path / "assets" / "images" / "playfield.png").write_bytes(b"")
        expect(table(tmp_path, None, tmp_path / "data")).to_be_none()

    def it_needs_a_map_for_each_level_of_a_section(tmp_path):
        with pytest.raises(ConfigError, match="ramp"):
            table(tmp_path, {"levels": {"playfield": {}, "ramp": {}}}, tmp_path / "data")

    def it_draws_a_levels_plastics_over_its_balls(tmp_path):
        (tmp_path / "assets" / "table").mkdir(parents=True)
        for name in ("playfield", "playfield_over", "ramp"):
            (tmp_path / "assets" / "table" / f"{name}.png").write_bytes(b"")
        levels = table(tmp_path, {"levels": {"ramp": {}, "playfield": {}}}, tmp_path / "data")
        expect(list(levels["levels"])).to_equal(["playfield", "ramp"])
        expect(Path(levels["levels"]["playfield"]["over"]).name).to_equal("playfield_over.png")
        expect(levels["levels"]["ramp"]["over"]).to_equal("")

    def it_takes_a_games_own_sprites(tmp_path):
        (tmp_path / "assets" / "table").mkdir(parents=True)
        (tmp_path / "assets" / "table" / "ball.png").write_bytes(b"")
        sprites = table(tmp_path, None, tmp_path / "data")["sprites"]
        expect(Path(sprites["ball"]).parent).to_equal(tmp_path / "assets" / "table")
        expect(Path(sprites["flipper"]).parent).not_to_equal(tmp_path / "assets" / "table")


def describe_balls_on_the_dashboard():
    def it_has_none_watching_a_real_machine(on_it):
        rig, balls, _, _ = on_it
        rig.dashboard.layout["switch_input"] = False
        rig.dashboard.layout_version += 1
        balls.frame(AREA)
        expect(balls.play).to_be_none()

    def it_puts_a_ball_down_on_a_shift_click_and_drags_it(on_it):
        _, balls, _, clock = on_it
        expect(balls.press(300, 400, SHIFT, AREA)).to_be_true()
        clock.now += 0.1
        balls.drag(340, 400, AREA)
        ball = balls.play.table.balls[0]
        expect(ball.held_at).to_equal((0.6, 1.0))

    def it_lets_a_click_with_no_ball_near_through(on_it):
        _, balls, _, _ = on_it
        expect(balls.press(300, 400, 0, AREA)).to_be_false()
        expect(balls.release()).to_be_false()

    def it_throws_a_ball_as_its_let_go(on_it):
        _, balls, _, clock = on_it
        balls.press(300, 400, SHIFT, AREA)
        clock.now += 0.05
        balls.drag(320, 400, AREA)
        balls.release()
        expect(balls.play.table.balls[0].vx).to_be_greater_than(0)

    def it_shows_each_levels_map_in_turn_on_f2(on_it):
        _, balls, _, _ = on_it
        keys = TableKeys(balls)
        expect(keys.press("f2")).to_be_true()
        expect(balls.showing).to_equal("playfield")
        keys.press("f2")
        expect(balls.showing).to_be_none()
        expect(keys.press("x")).to_be_false()

    def it_shows_each_levels_map_as_its_painted_on_f5(on_it):
        _, balls, _, _ = on_it
        keys = TableKeys(balls)
        expect(keys.press("f5")).to_be_true()
        expect((balls.showing, balls.is_painted_map)).to_equal(("playfield", True))
        keys.press("f5")
        expect(balls.showing).to_be_none()

    def it_swaps_between_f2s_map_and_f5s_on_the_same_level(on_it):
        _, balls, _, _ = on_it
        keys = TableKeys(balls)
        keys.press("f2")
        keys.press("f5")
        expect((balls.showing, balls.is_painted_map)).to_equal(("playfield", True))
        keys.press("f2")
        expect((balls.showing, balls.is_painted_map)).to_equal(("playfield", False))

    def it_hides_the_plastics_on_f4_and_shows_them_again(on_it):
        _, balls, _, _ = on_it
        keys = TableKeys(balls)
        expect(keys.press("f4")).to_be_true()
        expect(balls.has_plastics).to_be_false()
        keys.press("f4")
        expect(balls.has_plastics).to_be_true()

    def it_flips_on_shift_for_a_game_without_flipper_keys(on_it):
        rig, balls, sent, _ = on_it
        rig.dashboard.layout["keyboard"] = {}      # lanes has z and /: as if it had none
        rig.dashboard.layout_version += 1
        balls.frame(AREA)
        keys = TableKeys(balls)
        expect(keys.press("shift+lshift")).to_be_true()
        expect(sent[-1]).to_equal({"type": "switch", "name": "s_left_flipper", "state": 1})
        expect(keys.release("lshift")).to_be_true()
        expect(sent[-1]).to_equal({"type": "switch", "name": "s_left_flipper", "state": 0})

    def it_leaves_shift_alone_in_a_game_with_its_own_flipper_keys(on_it):
        _, balls, _, _ = on_it
        expect(TableKeys(balls).press("shift+lshift")).to_be_false()

    def it_plunges_harder_the_longer_enter_is_held(on_it):
        _, balls, _, clock = on_it
        keys = TableKeys(balls)
        lane = Spot("s_lane", 0.9, 0.3)      # lanes has no shooter lane: one, with a ball in it
        balls.play.setup.devices["bd_lane"] = Device("bd_lane", ("s_lane",), rests=lane)
        ball = balls.play.table.add(0.9, 0.3)
        keys.press("enter")
        clock.now += 0.4
        keys.release("enter")
        expect(ball.vy).to_equal(balls.play.setup.plunges / 2)

    def it_sends_the_switches_a_ball_rolls_over(on_it):
        _, balls, sent, clock = on_it
        balls.press(300, 780, SHIFT, AREA)
        balls.release()
        _frames(balls, clock, 1.0)
        expect([m["name"] for m in sent if m["state"]]).to_contain("s_lane_b")

    def it_flips_with_a_button_it_tells_the_game(on_it):
        rig, balls, sent, clock = on_it
        rig.start_game()
        rig.advance(1)
        _frames(balls, clock, 0.1)
        balls.tell({"type": "switch", "name": "s_left_flipper", "state": 1})
        expect(balls.play.table.flippers[0].is_up).to_be_true()
        expect(sent[-1]["name"]).to_equal("s_left_flipper")


def describe_switches_dragged_to_new_places():
    def it_moves_what_the_table_has_at_them_keeping_its_balls():
        rig, balls, _, _ = _balls("comets")
        ball = balls.play.table.add(0.5, 1.0)
        positions = {**balls.state.layout["positions"]}
        positions["playfield"] = {**positions["playfield"], "s_saucer": [0.3, 0.6]}
        balls.placed(positions, 1)
        mouth = balls.play.setup.devices["bd_saucer"].mouth
        expect((mouth.x, round(mouth.y, 3))).to_equal((0.3, 1.2))
        expect(balls.play.table.balls).to_equal([ball])
        rig.stop()

    def it_keeps_what_f3_saved(on_it):
        _, balls, _, _ = on_it
        section = {"flippers": {"left_flipper": {"pivot": [0.3, 0.12], "length": 0.2}}}
        balls.edited(section)
        balls.placed(balls.state.layout["positions"], 1)
        flipper = next(f for f in balls.play.table.flippers if f.name == "left_flipper")
        expect(flipper.shape.pivot[0]).to_equal(0.3)


def describe_comet_chasers_lower_third():
    # each outlane runs under its apron to the trough, as on a real machine: no portal
    def it_drains_a_ball_down_either_outlane_into_the_trough():
        rig, balls, _, clock = _balls("comets")

        for x in (0.06, 0.84):
            ball = balls.play.table.add(x, 0.72)
            _frames(balls, clock, 2.5)
            expect(balls.play.table.balls).not_to_contain(ball)
        rig.stop()
