"""A table's design: its parts, read from ``assets/table/design.yaml`` and checked."""

from pathlib import Path

import pytest

from vukery.core.errors import ConfigError
from vukery.core.yaml_values import parse_yaml
from vukery.table.design import Box, Disc, Line, Outline, Polygon, Strip, checked, read, written
from vukery.testing import expect

SLING = [[0.17, 0.32], [0.17, 0.215], [0.25, 0.175]]


def _refused(data):
    with pytest.raises(ConfigError) as error:
        checked({"design": 1, **data})
    return str(error.value)


def describe_reading_a_design():
    def it_reads_each_kind_of_part_as_its_shape():
        design = checked({
            "design": 1,
            "walls": {"post": {"points": SLING}},
            "pops": {"s_pop": {"at": [0.3, 0.7]}},
            "targets": {"s_star": {"at": [0.25, 0.5], "angle": 0}},
            "gates": {"c_shutter": {"ends": [[0.4, 0.5], [0.5, 0.5]]}},
            "ramps": {"ramp": {"points": [[0.1, 0.4], [0.1, 0.8]]}},
        })
        shapes = {part.name: type(part.shape) for part in design.parts}
        expect(shapes).to_equal({
            "post": Polygon, "s_pop": Disc, "s_star": Box, "c_shutter": Line, "ramp": Strip,
        })

    def it_gives_a_part_left_unsized_its_usual_size():
        design = checked({"design": 1, "drop_targets": {"s_drop": {"at": [0.5, 0.5]}}})
        expect(design.parts[0].shape).to_equal(Box((0.5, 0.5), 0.05, 0.012, 270.0))

    def it_keeps_the_outline():
        design = checked({"design": 1, "outline": {"edge": 0.02, "arch": 0.45}})
        expect(design.outline).to_equal(Outline(0.02, 0.45))

    def it_puts_a_ramp_on_its_own_level_and_the_rest_on_the_playfield():
        design = checked({
            "design": 1,
            "ramps": {"observatory": {"points": [[0.1, 0.4], [0.1, 0.8]]}},
            "spinners": {"s_spin": {"at": [0.1, 0.6], "level": "observatory"}},
            "pops": {"s_pop": {"at": [0.5, 0.6]}},
        })
        expect({part.name: part.level for part in design.parts}).to_equal({
            "s_pop": "playfield", "s_spin": "observatory", "observatory": "observatory",
        })
        expect(design.levels).to_equal(("playfield", "observatory"))

    def it_says_a_one_way_gate_goes_its_way():
        gate = {"ends": [[0.1, 0.5], [0.2, 0.5]], "way": 90}
        design = checked({"design": 1, "gates": {"g": gate}})
        expect(design.parts[0].shape).to_equal(Line(((0.1, 0.5), (0.2, 0.5)), 0.01, 90.0))


    def it_reads_a_wall_with_a_width_as_a_rail_and_writes_it_back():
        design = checked({"design": 1, "walls": {"rail": {"points": SLING[:2], "width": 0.012}}})
        expect(design.parts[0].shape).to_equal(Strip(((0.17, 0.32), (0.17, 0.215)), 0.012))
        expect(checked(parse_yaml(written(design)))).to_equal(design)

    def it_reads_a_slingshots_posts_and_writes_them_back():
        design = checked({"design": 1, "slingshots": {"s": {"points": SLING, "posts": 0.0185}}})
        expect(design.parts[0].shape.posts).to_equal(0.0185)
        expect(checked(parse_yaml(written(design)))).to_equal(design)

    def it_refuses_posts_on_a_wall_and_posts_that_arent_a_size():
        expect(_refused({"walls": {"w": {"points": SLING, "posts": 0.02}}})).to_contain("posts")
        expect(_refused({"slingshots": {"s": {"points": SLING, "posts": 0}}})).to_contain("posts")

    def it_reads_a_post_bare_or_rubber_and_writes_it_back():
        design = checked({"design": 1, "posts": {
            "bare": {"at": [0.5, 0.5]}, "rubbered": {"at": [0.6, 0.5], "rubber": True},
        }})
        bare, rubbered = design.parts
        expect(bare.shape).to_equal(Disc((0.5, 0.5), 0.0185))
        expect((bare.is_rubber, rubbered.is_rubber)).to_equal((False, True))
        expect(written(design)).to_contain("rubber: true")
        expect(checked(parse_yaml(written(design)))).to_equal(design)

    def it_reads_a_rubber_wall_and_refuses_rubber_thats_not_yes_or_no():
        design = checked({"design": 1, "walls": {"w": {"points": SLING, "rubber": True}}})
        expect(design.parts[0].is_rubber).to_be(True)
        expect(_refused({"walls": {"w": {"points": SLING, "rubber": "lots"}}})).to_contain("true")
        expect(_refused({"pops": {"p": {"at": [0.5, 0.5], "rubber": True}}})).to_contain("rubber")


def describe_a_design_refused():
    def it_needs_its_format():
        with pytest.raises(ConfigError) as error:
            checked({"walls": {}})
        expect(str(error.value)).to_contain("design: 1")

    def it_refuses_a_section_it_doesnt_know():
        expect(_refused({"magnets": {}})).to_contain("not a section of a design: magnets")

    def it_refuses_a_setting_a_part_doesnt_take():
        expect(_refused({"pops": {"s_pop": {"at": [0.5, 0.5], "kick": 3}}})).to_contain(
            "pops: s_pop: not supported: kick",
        )

    def it_refuses_a_place_off_the_playfield():
        expect(_refused({"pops": {"s_pop": {"at": [1.5, 0.5]}}})).to_contain("isn't a place")

    def it_refuses_a_part_with_no_place():
        expect(_refused({"rollovers": {"s_lane": {}}})).to_contain("needs at: [x, y]")

    def it_refuses_a_wall_of_two_points():
        refused = _refused({"walls": {"w": {"points": [[0.1, 0.1], [0.2, 0.2]]}}})
        expect(refused).to_contain("a list of 3 or more places")

    def it_refuses_a_gate_with_three_ends():
        ends = [[0.1, 0.1], [0.2, 0.2], [0.3, 0.3]]
        expect(_refused({"gates": {"g": {"ends": ends}}})).to_contain("a list of 2 places")

    def it_refuses_a_size_of_nothing():
        expect(_refused({"pops": {"s_pop": {"at": [0.5, 0.5], "radius": 0}}})).to_contain(
            "isn't a size",
        )

    def it_refuses_an_angle_thats_not_a_number():
        expect(_refused({"targets": {"t": {"at": [0.5, 0.5], "angle": "up"}}})).to_contain(
            "isn't an angle",
        )

    def it_refuses_an_outline_setting_it_doesnt_know():
        expect(_refused({"outline": {"round": True}})).to_contain("outline: not supported: round")


def describe_a_box():
    def it_turns_with_its_angle():
        box = Box((0.5, 0.5), 0.1, 0.02, 45.0)
        xs = [x for x, _ in box.corners()]
        expect(box.is_square_on).to_be(False)
        expect(round(max(xs) - min(xs), 4)).to_equal(round((0.1 + 0.02) / 2**0.5, 4))


def describe_writing_a_design():
    def it_reads_back_as_it_was():
        design = read(Path(__file__).parent / "comets_design.yaml")
        expect(checked(parse_yaml(written(design)))).to_equal(design)

    def it_gives_a_level_only_where_a_part_isnt_where_its_kind_goes():
        design = checked({
            "design": 1,
            "ramps": {"ramp": {"points": [[0.1, 0.4], [0.1, 0.8]]}},
            "spinners": {"s_spin": {"at": [0.1, 0.6], "level": "ramp"}},
        })
        text = written(design)
        spinner = "s_spin: {at: [0.1, 0.6], width: 0.08, depth: 0.012, angle: 270.0, level: ramp}"
        expect(text).to_contain(spinner)
        expect(text).to_contain("ramp: {points: [[0.1, 0.4], [0.1, 0.8]], width: 0.11}\n")

    def it_rounds_what_dragging_left_long():
        design = checked({"design": 1, "pops": {"s_pop": {"at": [0.333333333, 0.5]}}})
        expect(written(design, heading="A table")).to_equal(
            "# A table\ndesign: 1\npops:\n  s_pop: {at: [0.3333, 0.5], radius: 0.04}\n",
        )
