"""Slingshots and pop bumpers, spinners and drop targets, played as vuk me plays them."""

import itertools

from tests.table.drawn import table
from vukery.table.ball import Ball
from vukery.table.parts import Moving, Parts, parts
from vukery.table.play import Play
from vukery.table.setup import Setup
from vukery.table.table import Change, Spot
from vukery.table.target import DropTarget
from vukery.testing import expect

POP = (0.45, 1.0, 0.55, 1.1)  # a bumper's cap, square: only its wall counts
POP_SWITCH = Spot("s_pop", 0.5, 1.05, radius=0.1, is_rubber=True)
LAYOUT = {
    "autofire_coils": [{"name": "pop", "coil": "c_pop", "switch": "s_pop"}],
    "drop_targets": [
        {"name": "dt_left", "switch": "s_dt_left", "reset_coils": ["c_bank"], "knockdown_coil": ""},
        {"name": "dt_right", "switch": "s_dt_right", "reset_coils": ["c_bank"],
         "knockdown_coil": "c_knock"},
    ],
}
PLACED = {"s_dt_left": (0.4, 1.4), "s_dt_right": (0.6, 1.4)}


def _played(made, *walls, switches=()):
    return Play(table(*walls, switches=switches, targets=made.targets), Setup(parts=made))


def _state(pulses=0, active=None, is_on=True):
    return {
        "rules": {"pop": is_on},
        "switches": active or {},
        "coils": {"c_bank": {"pulses": pulses}, "c_knock": {"pulses": pulses}},
    }


def _until_switched(play):
    for _ in range(1000):
        if said := play.step(0.001):
            return said
    return []


def describe_slingshots_and_pop_bumpers():
    def it_kicks_a_ball_off_while_the_game_has_the_coil_on():
        play = _played(parts({}, LAYOUT, {}, 2.0), POP, switches=[POP_SWITCH])
        play.update(_state())
        ball = play.table.add(0.5, 1.3)
        expect(_until_switched(play)).to_equal([{"type": "switch", "name": "s_pop", "state": 1}])
        expect(ball.vy).to_be_greater_than(2.9)

    def it_doesnt_kick_while_the_coil_is_off():
        play = _played(parts({}, LAYOUT, {}, 2.0), POP, switches=[POP_SWITCH])
        play.update(_state(is_on=False))
        ball = play.table.add(0.5, 1.3)
        _until_switched(play)
        expect(ball.vy).to_be_less_than(1.0)

    def it_kicks_as_hard_as_the_section_says():
        made = parts({"switches": {"s_pop": {"kick": 5.0}}}, LAYOUT, {}, 2.0)
        expect(made.kicks).to_equal({"s_pop": ("pop", 5.0)})


def describe_spinners():
    def it_spins_more_the_faster_the_ball_goes():
        spins = []
        for speed in (2.0, 4.0):
            made = Parts(spinners=frozenset({"s_spinner"}))
            play = _played(made, switches=[Spot("s_spinner", 0.5, 1.0)])
            ball = play.table.add(0.5, 0.95)
            ball.vy = speed
            said = [m for _ in range(200) for m in play.step(0.01)]
            spins.append(len([m for m in said if m["state"]]))
        expect(spins[0]).to_be_greater_than(2)
        expect(spins[1]).to_be_greater_than(spins[0] + 4)


def _spun(speed, face=None, vx=0.0):
    """When a spinner's switch went active, a ball through it at ``speed`` up (and ``vx``
    across), its blade facing ``face``."""
    made = Parts(spinners=frozenset({"s_spinner"}), blades={"s_spinner": face} if face else {})
    moving = Moving(made, table())
    ball = Ball(0.5, 1.0)
    ball.vx, ball.vy = vx, speed
    timed = moving.switched(Change("switch", "s_spinner", 1, ball), {}, 0.0) or []
    return [at for at, message in timed if message["state"]]


def describe_a_spinners_spin():
    def it_spins_many_times_for_a_hard_shot_and_once_for_a_soft_one():
        expect(len(_spun(5.0))).to_be_greater_than(20)
        expect(len(_spun(5.0))).to_be_less_than(30)
        expect(len(_spun(1.2))).to_equal(1)

    def it_slows_down_each_spin_taking_longer():
        closes = _spun(5.0)
        spins = [after - before for before, after in itertools.pairwise(closes)]
        expect(spins).to_equal(sorted(spins))
        expect(spins[-1]).to_be_greater_than(spins[0] * 3)

    def it_doesnt_turn_for_a_ball_crawling_against_it():
        expect(_spun(0.1)).to_equal([])

    def it_spins_as_fast_as_the_ball_crosses_its_blade():
        straight = _spun(2.0, face=90.0)
        glancing = _spun(0.5, face=90.0, vx=2.0)
        expect(len(straight)).to_equal(len(_spun(2.0)))
        expect(len(glancing)).to_equal(1)


def describe_drop_targets():
    def it_places_a_target_where_its_switch_is():
        made = parts({"drop_targets": {"dt_left": {"angle": 0}}}, LAYOUT, PLACED, 2.0)
        expect([(t.name, t.x, t.y, t.angle) for t in made.targets]).to_equal(
            [("s_dt_left", 0.4, 1.4, 0.0), ("s_dt_right", 0.6, 1.4, 270.0)],
        )

    def it_raises_the_targets_a_reset_coil_fires_for():
        made = parts({}, LAYOUT, PLACED, 2.0)
        play = _played(made)
        play.update(_state())
        for target in made.targets:
            target.is_up = False
        play.update(_state(pulses=1))
        expect(play.step(0.001)).to_equal([
            {"type": "switch", "name": "s_dt_left", "state": 0},
            {"type": "switch", "name": "s_dt_right", "state": 0},
            {"type": "switch", "name": "s_dt_right", "state": 1},
        ])

    def it_drops_a_target_its_knockdown_coil_fires_for():
        made = Parts(
            targets=[DropTarget("s_dt_right", 0.6, 1.4)],
            knockdowns={"c_knock": "s_dt_right"},
        )
        play = _played(made)
        play.update(_state())
        play.update(_state(pulses=1))
        expect(made.targets[0].is_up).to_be_false()

    def it_drops_a_target_whose_switch_is_pressed_in_vuk_me():
        made = parts({}, LAYOUT, PLACED, 2.0)
        play = _played(made)
        play.update(_state())
        play.update(_state(active={"s_dt_left": 1}))
        expect([t.is_up for t in made.targets]).to_equal([False, True])
