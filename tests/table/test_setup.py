"""A game's table, from its table: section and what's placed on its playfield."""

import pytest

from vukery.core.errors import ConfigError
from vukery.table.setup import setup, vukerys_own
from vukery.testing import expect

LAYOUT = {
    "switches": [
        {"name": "s_start", "tags": ["start"]},
        {"name": "s_left", "tags": []},
        {"name": "s_target", "tags": ["playfield_active"]},
        {"name": "s_trough1", "tags": []},
        {"name": "s_lane", "tags": []},
        {"name": "s_coin", "tags": ["coin"]},
    ],
    "flippers": [{"name": "left_flipper", "coil": "c_left", "switch": "s_left"}],
    "ball_devices": [
        {"name": "bd_trough", "switches": ["s_trough1"], "tags": ["drain"],
         "eject_targets": ["bd_lane"]},
        {"name": "bd_lane", "switches": ["s_lane"], "eject_targets": ["playfield"],
         "is_mechanical_eject": True},
        {"name": "bd_hole", "switches": [], "entrance": "s_hole", "eject_targets": ["playfield"]},
    ],
    "positions": {"playfield": {
        "s_start": [0.9, 0.1], "s_left": [0.1, 0.1], "s_target": [0.5, 0.5],
        "s_trough1": [0.5, 0.03], "s_lane": [0.93, 0.2], "s_coin": [0.2, 0.2],
    }},
}


def describe_a_tables_setup():
    def it_closes_the_switches_placed_on_the_playfield():
        made = setup({}, LAYOUT, 2.0)
        expect([(s.name, s.x, s.y) for s in made.switches]).to_equal([("s_target", 0.5, 1.0)])

    def it_leaves_out_a_switch_said_to_be_off_the_table():
        made = setup({"switches": {"s_target": False}}, LAYOUT, 2.0)
        expect(made.switches).to_equal([])

    def it_gives_a_device_a_mouth_where_its_switch_is_placed():
        trough = setup({}, LAYOUT, 2.0).devices["bd_trough"]
        expect((trough.mouth.x, trough.mouth.y)).to_equal((0.5, 0.06))
        expect(trough.eject).to_be_none()

    def it_keeps_a_mechanical_devices_ball_on_the_table():
        lane = setup({}, LAYOUT, 2.0).devices["bd_lane"]
        expect(lane.mouth).to_be_none()
        expect((lane.rests.name, lane.rests.x, lane.rests.y)).to_equal(("s_lane", 0.93, 0.4))

    def it_ejects_where_and_how_its_told():
        section = {"devices": {"bd_hole": {"mouth": [0.3, 0.8],
                                           "eject": {"angle": 270, "speed": 2}}}}
        hole = setup(section, LAYOUT, 2.0).devices["bd_hole"]
        expect((hole.eject.at, hole.eject.angle, hole.eject.speed)).to_equal(((0.3, 1.6), 270, 2))

    def it_has_a_flipper_follow_the_machines():
        section = {"flippers": {"left_flipper": {"pivot": [0.3, 0.2]},
                                "upper": {"follows": "left_flipper", "pivot": [0.2, 0.6]}}}
        made = setup(section, LAYOUT, 2.0)
        expect([(f.name, f.switch) for f in made.flippers]).to_equal(
            [("left_flipper", "s_left"), ("upper", "s_left")],
        )
        expect(made.follows["upper"]).to_equal("left_flipper")

    def it_needs_a_flipper_the_machine_has():
        with pytest.raises(ConfigError, match="no flipper 'middle'"):
            setup({"flippers": {"middle": {"pivot": [0.5, 0.2]}}}, LAYOUT, 2.0)

    def it_needs_a_flippers_pivot():
        with pytest.raises(ConfigError, match="pivot"):
            setup({"flippers": {"left_flipper": {}}}, LAYOUT, 2.0)

    def it_takes_its_own_keys():
        made = setup({"keys": {"plunger": "space"}}, LAYOUT, 2.0)
        expect((made.keys["plunger"], made.keys["nudge_left"])).to_equal(("space", "left"))


def describe_vukerys_own_table():
    def it_puts_the_flippers_where_vukerys_picture_draws_them():
        flippers = vukerys_own(LAYOUT)["flippers"]
        expect(flippers["left_flipper"]["pivot"]).to_equal([0.24, 0.215])

    def it_drains_into_the_device_tagged_drain():
        expect(list(vukerys_own(LAYOUT)["devices"])).to_equal(["bd_trough"])
