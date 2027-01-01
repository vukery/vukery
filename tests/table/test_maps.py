"""Each level's map, drawn from a design: read back by the table as the design says."""

from pathlib import Path

from PIL import Image, ImageChops

from vukery.table.design import checked, read
from vukery.table.gate import gates
from vukery.table.maps import maps
from vukery.table.painted import found, is_rubber, paint
from vukery.testing import expect

COMETS = Path(__file__).parents[2] / "examples" / "comets" / "assets" / "table"
ACROSS = 400


def _drawn(**sections):
    return maps(checked({"design": 1, **sections}))


def _at(image, place):
    """The pixel at a place, [x, y]."""
    x, y = place
    return image.getpixel((round(x * ACROSS), round((1 - y) * 2 * ACROSS)))


def describe_the_playfields_map():
    def it_is_floor_where_theres_nothing():
        expect(_at(_drawn()["playfield"], (0.5, 0.5))).to_equal((255, 255, 255))

    def it_draws_a_wall_black():
        drawn = _drawn(walls={"post": {"points": [[0.4, 0.4], [0.6, 0.4], [0.5, 0.6]]}})
        expect(_at(drawn["playfield"], (0.5, 0.45))).to_equal((0, 0, 0))

    def it_walls_the_outline_and_rounds_its_top_corners():
        image = _drawn(outline={"edge": 0.02, "arch": 0.45})["playfield"]
        expect(_at(image, (0.005, 0.5))).to_equal((0, 0, 0))
        expect(_at(image, (0.03, 0.98))).to_equal((0, 0, 0))     # in a rounded corner
        expect(_at(image, (0.5, 0.97))).to_equal((255, 255, 255))

    def it_paints_each_part_its_colour():
        image = _drawn(
            pops={"s_pop": {"at": [0.2, 0.8]}},
            targets={"s_star": {"at": [0.5, 0.8]}},
            drop_targets={"s_drop": {"at": [0.8, 0.8]}},
            rollovers={"s_lane": {"at": [0.2, 0.5]}},
            spinners={"s_spin": {"at": [0.5, 0.5]}},
        )["playfield"]
        paints = [paint(*_at(image, xy)) for xy in ((0.2, 0.8), (0.5, 0.8), (0.8, 0.8), (0.2, 0.5))]
        expect(paints).to_equal(["blue", "yellow", "magenta", "cyan"])
        expect(len(found(image)["spinner"])).to_equal(1)

    def it_paints_a_slingshots_face_from_its_first_point_to_its_last():
        image = _drawn(
            slingshots={"s_sling": {"points": [[0.3, 0.5], [0.3, 0.4], [0.5, 0.4]]}},
        )["playfield"]
        expect(paint(*_at(image, (0.4, 0.45)))).to_equal("blue")
        expect(_at(image, (0.3, 0.45))).to_equal((0, 0, 0))     # its other sides are black

    def it_wraps_a_slingshots_rubber_round_its_posts_and_paints_its_face_outside(tmp_path):
        posts = [[0.2, 0.3], [0.2, 0.2], [0.3, 0.15]]
        playfield = _drawn(slingshots={"s": {"points": posts, "posts": 0.02}})["playfield"]
        expect(_at(playfield, (0.185, 0.25))).to_equal((0, 0, 0))   # round the posts' side
        expect(_at(playfield, (0.265, 0.235))).to_equal((0, 0, 255))  # its face, out a post

    def it_draws_a_rail_black_along_its_points():
        playfield = _drawn(walls={"rail": {"points": [[0.2, 0.3], [0.6, 0.3]], "width": 0.02}})
        expect(_at(playfield["playfield"], (0.4, 0.3))).to_equal((0, 0, 0))
        expect(_at(playfield["playfield"], (0.4, 0.33))).to_equal((255, 255, 255))

    def it_draws_a_rubber_wall_navy_and_a_post_black_or_navy():
        playfield = _drawn(
            walls={"rubber": {"points": [[0.2, 0.3], [0.6, 0.3]], "width": 0.02, "rubber": True}},
            posts={"bare": {"at": [0.3, 0.6]}, "rubbered": {"at": [0.7, 0.6], "rubber": True}},
        )["playfield"]
        expect(_at(playfield, (0.4, 0.3))).to_equal((0, 0, 128))
        expect(_at(playfield, (0.3, 0.6))).to_equal((0, 0, 0))
        expect(_at(playfield, (0.7, 0.6))).to_equal((0, 0, 128))
        expect(is_rubber(*_at(playfield, (0.7, 0.6)))).to_be(True)
        expect(paint(*_at(playfield, (0.7, 0.6)))).to_equal("")     # no switch's

    def it_turns_a_box_with_its_angle():
        image = _drawn(targets={"s_t": {"at": [0.5, 0.5], "width": 0.2, "angle": 45}})["playfield"]
        expect(paint(*_at(image, (0.45, 0.525)))).to_equal("yellow")
        expect(paint(*_at(image, (0.55, 0.525)))).to_equal("")


def describe_gates_in_the_map():
    def it_paints_a_one_way_gate_that_lets_a_ball_through_its_way():
        for way in (90, 270):
            image = _drawn(gates={"g": {"ends": [[0.3, 0.5], [0.7, 0.5]], "way": way}})["playfield"]
            (gate,) = gates(image)
            expect(abs((gate.heading or 0) - way) % 360 < 90).to_be(True)

    def it_paints_a_gate_with_no_way_shut_both_ways():
        image = _drawn(gates={"c_gate": {"ends": [[0.3, 0.5], [0.7, 0.5]]}})["playfield"]
        (gate,) = gates(image)
        expect(gate.heading).to_be(None)


def describe_a_level_up():
    def it_is_wall_but_for_its_ramps():
        drawn = _drawn(ramps={"ramp": {"points": [[0.2, 0.3], [0.2, 0.8]], "width": 0.1}})
        expect(list(drawn)).to_equal(["playfield", "ramp"])
        expect(_at(drawn["ramp"], (0.2, 0.5))).to_equal((255, 255, 255))
        expect(_at(drawn["ramp"], (0.6, 0.5))).to_equal((0, 0, 0))


def describe_comet_chasers():
    def it_draws_the_maps_its_script_draws_pixel_for_pixel():
        drawn = maps(read(Path(__file__).parent / "comets_design.yaml"))
        for level, image in drawn.items():
            with Image.open(COMETS / f"{level}.png") as painted:
                difference = ImageChops.difference(painted.convert("RGB"), image)
            expect(difference.getbbox()).to_be(None)
        expect(sorted(drawn)).to_equal(["observatory", "playfield"])
