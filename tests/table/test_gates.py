"""One-way gates, painted in the map: green beside red. A ball goes through from the green side,
and from the red side it's a wall."""

from PIL import Image, ImageDraw

from vukery.table.field import Field
from vukery.table.gate import gates
from vukery.table.table import Level, Table
from vukery.testing import expect

ACROSS, DOWN = 400, 800
GREEN, RED = (0, 255, 0), (255, 0, 0)


def _map(heading_up=True):
    """An open box, a gate across its middle: green under red lets a ball go up through it."""
    image = Image.new("RGB", (ACROSS, DOWN), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, ACROSS - 1, DOWN - 1), outline="black", width=8)
    under, over = (GREEN, RED) if heading_up else (RED, GREEN)
    draw.rectangle((8, 400, ACROSS - 9, 405), fill=under)    # rows count down from the top
    draw.rectangle((8, 394, ACROSS - 9, 399), fill=over)
    return image


def _table(image, slope=0.0):
    level = Level(Field.from_image(image), slope=slope, gates=tuple(gates(image)))
    return Table({"playfield": level})


def describe_a_gate():
    def it_is_found_where_its_painted_pointing_from_green_to_red():
        (gate,) = gates(_map())
        expect(round(gate.heading)).to_equal(90)
        expect(round(gate.ends[0][1], 2)).to_equal(1.0)
        expect(sorted(round(x, 1) for (x, _) in gate.ends)).to_equal([0.0, 1.0])

    def it_rolls_where_its_painted():
        expect(Field.from_image(_map()).distance(0.5, 1.0)).to_be_greater_than(0.05)

    def it_rolls_where_its_painted_on_a_map_thats_shrunk():
        big = _map().resize((864, 1728), Image.Resampling.NEAREST)   # green meets red
        expect(Field.from_image(big).distance(0.5, 1.0)).to_be_greater_than(0.05)

    def it_lets_a_ball_through_from_the_green_side():
        table = _table(_map())
        ball = table.add(0.5, 0.8)
        ball.vy = 1.0
        table.step(0.4)
        expect(ball.y).to_be_greater_than(1.1)

    def it_turns_back_a_ball_from_the_red_side():
        table = _table(_map())
        ball = table.add(0.5, 1.2)
        ball.vy = -1.0
        table.step(0.4)
        expect(ball.y).to_be_greater_than(1.0)
        expect(ball.vy).to_be_greater_than(0.0)

    def it_points_the_other_way_painted_the_other_way():
        (gate,) = gates(_map(heading_up=False))
        expect(round(gate.heading)).to_equal(-90)

    def it_ignores_a_stray_dab_of_one_colour():
        image = Image.new("RGB", (ACROSS, DOWN), "white")
        ImageDraw.Draw(image).rectangle((100, 100, 110, 110), fill=GREEN)
        expect(gates(image)).to_equal([])


def describe_a_painted_edge():
    def it_lets_a_ball_roll_along_a_shallow_floor_painted_in_steps():
        image = Image.new("RGB", (ACROSS, DOWN), "white")
        draw = ImageDraw.Draw(image)
        for step in range(25):     # a floor falling to the right, a pixel every 8: about 7 degrees
            draw.rectangle((step * 8 + 100, 500 + step, step * 8 + 107, DOWN), fill="black")
        table = _table(image, slope=6.5)
        ball = table.add(0.3, 0.8)
        table.leaving.clear()
        table.step(1.5)
        expect(ball.x).to_be_greater_than(0.4)


def _red_line(draw, row):
    draw.rectangle((8, row, ACROSS - 9, row + 5), fill=RED)


def _shut_both_ways():
    image = Image.new("RGB", (ACROSS, DOWN), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, ACROSS - 1, DOWN - 1), outline="black", width=8)
    _red_line(draw, 397)
    return image


def describe_a_gate_of_red_alone():
    def it_is_shut_both_ways():
        for start, speed in ((0.8, 1.0), (1.2, -1.0)):
            table = _table(_shut_both_ways())
            ball = table.add(0.5, start)
            ball.vy = speed
            table.step(0.4)
            expect((ball.y > 1.0) == (start > 1.0)).to_equal(True)

    def it_lies_along_its_stripe():
        (gate,) = gates(_shut_both_ways())
        expect(gate.heading).to_be_none()
        expect(sorted(round(x, 1) for (x, _) in gate.ends)).to_equal([0.0, 1.0])


def _two_gates():
    """A gate across the top half, and one across the bottom, both one-way, upward."""
    image = Image.new("RGB", (ACROSS, DOWN), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, ACROSS - 1, DOWN - 1), outline="black", width=8)
    for row in (200, 600):
        draw.rectangle((8, row, ACROSS - 9, row + 5), fill=GREEN)
        draw.rectangle((8, row - 6, ACROSS - 9, row - 1), fill=RED)
    return image


def _wired_play(spot):
    from vukery.table.play import Play, wire
    from vukery.table.setup import Setup

    image = _two_gates()
    spots = {"c_gate": ("playfield", *spot)}
    level = Level(Field.from_image(image), slope=0.0, gates=tuple(gates(image)))
    return Play(Table(wire({"playfield": level}, spots)), Setup(), dict(spots))


def _coming_down(play, y):
    ball = play.table.add(0.5, y)
    ball.vy = -1.0
    play.table.step(0.4)
    return ball


def describe_a_gate_a_coil_opens():
    def it_is_the_painted_one_nearest_its_spot():
        play = _wired_play((0.5, 0.6))
        expect([g.coil for g in play.table.levels["playfield"].gates]).to_contain("c_gate")
        wired = next(g for g in play.table.levels["playfield"].gates if g.coil)
        expect(round(wired.middle[1], 1)).to_equal(0.5)

    def it_is_one_way_while_its_coil_is_off():
        play = _wired_play((0.5, 0.5))
        play.update({"coils": {"c_gate": {"pulses": 0, "on": False}}})
        expect(_coming_down(play, 0.7).y).to_be_greater_than(0.5)

    def it_lets_a_ball_through_both_ways_while_its_coil_is_on():
        play = _wired_play((0.5, 0.5))
        play.update({"coils": {"c_gate": {"pulses": 0, "on": True}}})
        expect(_coming_down(play, 0.7).y).to_be_less_than(0.5)

    def it_leaves_the_other_gates_shut():
        play = _wired_play((0.5, 0.5))
        play.update({"coils": {"c_gate": {"pulses": 0, "on": True}}})
        expect(_coming_down(play, 1.7).y).to_be_greater_than(1.5)

    def it_opens_the_gate_its_spot_is_moved_to():
        play = _wired_play((0.5, 0.5))
        play.place_gate("c_gate", 0.5, 1.5)
        play.update({"coils": {"c_gate": {"pulses": 0, "on": True}}})
        expect(_coming_down(play, 1.7).y).to_be_less_than(1.5)
        expect(_coming_down(play, 0.7).y).to_be_greater_than(0.5)


def describe_where_a_coils_gate_is_said_to_be():
    def it_is_a_place_or_a_place_and_a_level():
        from vukery.table.config import gate_place

        levels = {"playfield", "upper"}
        expect(gate_place("c", [0.7, 0.4], levels)).to_equal(("playfield", 0.7, 0.4))
        expect(gate_place("c", {"at": [0.1, 0.2], "level": "upper"}, levels)).to_equal(
            ("upper", 0.1, 0.2))

    def it_needs_a_place_and_a_level_there_is():
        import pytest

        from vukery.core.errors import ConfigError
        from vukery.table.config import check

        with pytest.raises(ConfigError, match="give its place"):
            check({"gates": {"c_gate": "top"}})
        with pytest.raises(ConfigError, match="no level 'attic'"):
            check({"gates": {"c_gate": {"at": [0.5, 0.5], "level": "attic"}}})

    def it_needs_a_coil_the_machine_has():
        from types import SimpleNamespace

        import pytest

        from vukery.core.errors import ConfigError
        from vukery.media.dashboard import _with_coils

        machine = SimpleNamespace(coils={"c_loop_gate": object()})
        section = {"gates": {"c_loop_gate": [0.5, 0.5]}}
        expect(_with_coils(machine, section)).to_equal(section)
        with pytest.raises(ConfigError, match="no coil named c_loop"):
            _with_coils(machine, {"gates": {"c_loop": [0.5, 0.5]}})


def describe_dragging_a_gates_spot():
    def it_opens_the_gate_its_dragged_to_and_saves_it():
        from vukery.table.editor import Editor

        play = _wired_play((0.5, 0.5))
        editor = Editor(play, {"gates": {"c_gate": [0.5, 0.25]}})
        expect(editor.grab(0.5, 0.5, is_shift=False)).to_equal(True)
        editor.move(0.5, 1.5)
        editor.let_go()
        expect(editor.section["gates"]).to_equal({"c_gate": [0.5, 0.75]})
        wired = next(g for g in play.table.levels["playfield"].gates if g.coil)
        expect(round(wired.middle[1], 1)).to_equal(1.5)
