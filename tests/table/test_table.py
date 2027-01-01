"""The table: the switches a ball hits, and the devices that take one."""

from vukery.table.table import Level, Spot, Table
from vukery.table.target import DropTarget
from vukery.testing import expect

from .drawn import field, table

POP = (0.45, 1.0, 0.55, 1.1)  # a bumper's cap, square: only its wall counts


def _said(changes):
    return [(change.kind, change.name, change.state) for change in changes]


def describe_the_table():
    def it_closes_a_switch_as_a_ball_rolls_over_it_then_opens_it():
        played = table(switches=[Spot("s_rollover", 0.5, 1.0)])
        played.add(0.5, 1.2)
        expect(_said(played.step(1.0))).to_equal(
            [("switch", "s_rollover", 1), ("switch", "s_rollover", 0)],
        )

    def it_keeps_a_switch_closed_while_a_ball_sits_on_it():
        played = table(switches=[Spot("s_trough1", 0.5, 0.05)])
        played.add(0.5, 0.06)
        expect(_said(played.step(2.0))).to_equal([("switch", "s_trough1", 1)])

    def it_gives_a_ball_to_the_device_whose_mouth_it_rolls_into():
        played = table(mouths=[Spot("bd_drain", 0.5, 0.06, radius=0.04)])
        played.add(0.5, 0.6)
        expect(_said(played.step(2.0))).to_equal([("taken", "bd_drain", 1)])
        expect(played.balls).to_equal([])

    def it_doesnt_take_back_a_ball_put_down_in_its_mouth_until_its_left():
        played = table(mouths=[Spot("bd_saucer", 0.5, 1.0, radius=0.04)])
        ball = played.add(0.5, 1.0)
        ball.vy = -1.5
        expect(_said(played.step(0.1))).to_equal([])
        ball.x, ball.y, ball.vx, ball.vy = 0.5, 1.1, 0.0, 0.0
        expect(_said(played.step(0.5))).to_equal([("taken", "bd_saucer", 1)])

    def it_doesnt_give_up_a_held_ball():
        played = table(mouths=[Spot("bd_drain", 0.5, 0.06, radius=0.04)])
        played.add(0.5, 0.06)
        played.grab(0.5, 0.06)
        expect(played.step(0.5)).to_equal([])


def describe_rubbers():
    def it_closes_a_rubbers_switch_only_with_a_ball_against_it():
        played = table(POP, switches=[Spot("s_pop", 0.5, 1.05, radius=0.1, is_rubber=True)])
        played.add(0.5, 1.3)
        expect(_said(played.step(0.05))).to_equal([])

        expect(_said(played.step(0.5))[:1]).to_equal([("switch", "s_pop", 1)])

    def it_kicks_a_ball_off_the_rubber():
        played = table(POP, switches=[Spot("s_pop", 0.5, 1.05, radius=0.1, is_rubber=True)])
        ball = played.add(0.5, 1.3)
        while not played.step(0.001):
            pass
        played.kick("s_pop", 3.0)
        expect(ball.vy).to_be_greater_than(2.9)


def describe_a_rubbers_bounce():
    SHELF = (0.2, 0.4, 0.8, 0.5)             # a wall across the table: pixels 600 to 640 down
    RUBBER = frozenset((column, row) for column in range(60, 340) for row in range(590, 650))

    def _off_the_shelf(rubber):
        played = Table({"playfield": Level(field(SHELF), rubber=rubber)})
        ball = played.add(0.5, 0.7)
        ball.vy = -2.0
        while ball.vy < 0:
            played.step(0.001)
        return ball.vy

    def it_sends_a_ball_back_off_a_rubber_livelier_than_off_a_bare_wall():
        expect(_off_the_shelf(RUBBER)).to_be_greater_than(_off_the_shelf(frozenset()) * 1.5)


def describe_drop_targets():
    def it_knocks_a_target_down_and_closes_its_switch():
        target = DropTarget("s_drop", 0.5, 1.0)
        played = table(targets=[target])
        ball = played.add(0.5, 0.9)
        ball.vy = 1.5
        expect(_said(played.step(0.2))).to_equal([("switch", "s_drop", 1)])
        expect(target.is_up).to_be_false()
        expect(ball.vy).to_be_less_than(0)

    def it_lets_a_ball_through_where_a_target_is_down():
        played = table(targets=[DropTarget("s_drop", 0.5, 1.0, is_up=False)])
        ball = played.add(0.5, 0.9)
        ball.vy = 1.5
        played.step(0.2)
        expect(ball.y).to_be_greater_than(1.0)
