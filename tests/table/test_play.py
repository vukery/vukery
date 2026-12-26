"""A table played as vuk me plays it: told the switch changes it sends and the game's state."""

from tests.table.drawn import table
from vukery.table.flipper import Flipper, FlipperShape
from vukery.table.play import Play, table_section
from vukery.table.setup import Device, Eject, Setup
from vukery.table.table import Spot
from vukery.testing import expect

LEFT = Flipper("left_flipper", FlipperShape(pivot=(0.3, 0.4)), "s_left")
UPPER = Flipper("upper", FlipperShape(pivot=(0.3, 1.4)), "s_left")
LANE = Device("bd_lane", ("s_lane",), rests=Spot("s_lane", 0.9, 0.3))
HOLE = Device(
    "bd_hole",
    ("s_hole1", "s_hole2"),
    mouth=Spot("bd_hole", 0.5, 1.0),
    eject=Eject((0.5, 1.0), 270.0, 1.0),
)
KICKER = Device("bd_kicker", (), entrance="s_kicker", mouth=Spot("bd_kicker", 0.2, 1.5))


def _play(**parts):
    made = Setup(**parts)
    mouths = [d.mouth for d in made.devices.values() if d.mouth]
    rests = [d.rests for d in made.devices.values() if d.rests]
    return Play(table(flippers=made.flippers, switches=rests, mouths=mouths), made)


def _devices(*devices):
    return {d.name: d for d in devices}


def _state(rules=None, **balls):
    return {
        "rules": rules or {},
        "switches": {},
        "ball_devices": {name: [count, 3] for name, count in balls.items()},
    }


def describe_the_flippers():
    def it_flips_while_its_button_is_held_and_the_game_has_it_on():
        play = _play(flippers=[LEFT])
        play.update(_state({"left_flipper": True}))
        play.heard({"type": "switch", "name": "s_left", "state": 1})
        expect(LEFT.is_up).to_be_true()

        play.heard({"type": "switch", "name": "s_left", "state": 0})
        expect(LEFT.is_up).to_be_false()

    def it_stays_down_while_the_game_has_it_off():
        play = _play(flippers=[LEFT])
        play.update(_state({"left_flipper": False}))
        play.heard({"type": "switch", "name": "s_left", "state": 1})
        expect(LEFT.is_up).to_be_false()

    def it_flips_one_that_follows_the_machines_with_it():
        play = _play(flippers=[LEFT, UPPER], follows={"upper": "left_flipper"})
        play.update(_state({"left_flipper": True}))
        play.heard({"type": "switch", "name": "s_left", "state": 1})
        expect(UPPER.is_up).to_be_true()


def describe_a_table_that_places_no_flippers():
    def it_starts_with_vukerys_two_to_drag_into_place():
        layout = {
            "table": {"section": {}},
            "flippers": [{"name": "left_flipper"}, {"name": "right_flipper"}],
        }
        expect(sorted(table_section(layout)["flippers"])).to_equal(
            ["left_flipper", "right_flipper"]
        )

    def it_keeps_the_ones_it_places():
        placed = {"left_flipper": {"pivot": [0.3, 0.1]}}
        layout = {"table": {"section": {"flippers": placed}}}
        expect(table_section(layout)["flippers"]).to_equal(placed)


def describe_the_devices():
    def it_puts_a_ball_out_where_a_device_ejects():
        play = _play(devices=_devices(HOLE))
        play.update(_state(bd_hole=1))
        play.update(_state(bd_hole=0))
        expect([(b.x, b.y, round(b.vy, 3)) for b in play.table.balls]).to_equal([(0.5, 1.0, -1.0)])

    def it_puts_a_shooter_lanes_ball_in_the_lane_and_plunges_it():
        play = _play(devices=_devices(LANE))
        play.update(_state(bd_lane=0))
        play.update(_state(bd_lane=1))
        expect(len(play.table.balls)).to_equal(1)

        play.plunge(0.5)
        expect(play.table.balls[0].vy).to_equal(play.setup.plunges / 2)

    def it_launches_a_shooter_lanes_ball_the_game_ejects_with_its_coil():
        from dataclasses import replace

        for is_auto, launched in ((True, True), (False, False)):
            play = _play(devices=_devices(replace(LANE, is_auto_launch=is_auto)))
            play.update(_state(bd_lane=1))
            play.update(_state(bd_lane=0))
            expect(play.table.balls[0].vy > 0).to_equal(launched)

    def it_launches_only_a_lane_with_a_coil_unless_its_section_says():
        from vukery.table.setup import setup

        def lane(coil, settings):
            device = {"name": "bd_lane", "switches": ["s_lane"], "is_mechanical_eject": True,
                      "eject_coil": coil}
            layout = {"ball_devices": [device], "positions": {"playfield": {"s_lane": [0.9, 0.1]}}}
            return setup({"devices": {"bd_lane": settings}}, layout, 2.0).devices["bd_lane"]

        expect(lane("c_auto_kicker", {}).is_auto_launch).to_be_true()
        expect(lane("", {}).is_auto_launch).to_be_false()
        expect(lane("c_auto_kicker", {"is_auto_launch": False}).is_auto_launch).to_be_false()

    def it_puts_a_ball_already_in_a_shooter_lane_on_the_table():
        play = _play(devices=_devices(LANE))
        play.update(_state(bd_lane=1))
        expect(len(play.table.balls)).to_equal(1)

    def it_closes_a_devices_next_open_switch_as_a_ball_rolls_in():
        play = _play(devices=_devices(HOLE))
        play.table.add(0.5, 1.06)
        expect(play.step(0.3)).to_contain({"type": "switch", "name": "s_hole1", "state": 1})
        expect(play.table.balls).to_equal([])

    def it_taps_an_entrance_switch():
        play = _play(devices=_devices(KICKER))
        play.table.add(0.2, 1.56)
        expect(play.step(0.3)).to_equal([{"type": "switch", "name": "s_kicker", "state": 1}])
        expect(play.step(0.1)).to_equal([{"type": "switch", "name": "s_kicker", "state": 0}])


def describe_nudging():
    def it_shoves_every_ball():
        play = _play()
        ball = play.table.add(0.5, 1.0)
        play.nudge(1.0, 0.0)
        expect(ball.vx).to_be_greater_than(0)

    def it_swings_the_tilt_bob_on_two_quick_nudges():
        play = _play(tilt_bob="s_tilt_bob")
        play.step(2.0)
        expect(play.nudge(1.0, 0.0)).to_equal([])
        tapped = play.nudge(1.0, 0.0)
        expect(tapped).to_equal([{"type": "switch", "name": "s_tilt_bob", "state": 1}])
