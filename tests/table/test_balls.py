"""Balls rolling on the table: down the slope, off the walls and each other, and held."""

from vukery.table.ball import RADIUS
from vukery.testing import expect

from .drawn import table


def describe_a_ball():
    def it_rolls_down_the_table():
        played = table()
        ball = played.add(0.5, 1.5)
        played.step(0.5)
        expect(ball.y).to_be_less_than(1.4)
        expect(ball.vy).to_be_less_than(0)

    def it_speeds_up_as_it_goes():
        played = table()
        ball = played.add(0.5, 1.8)
        played.step(0.2)
        early = -ball.vy
        played.step(0.2)
        expect(-ball.vy).to_be_greater_than(early * 1.5)

    def it_comes_to_rest_on_a_wall_not_through_it():
        played = table()
        ball = played.add(0.5, 0.3)
        played.step(4)
        expect(ball.y).to_be_close_to(0.02 + RADIUS, 0.005)
        expect(ball.speed()).to_be_less_than(0.05)

    def it_bounces_off_a_wall_slower():
        played = table()
        ball = played.add(0.5, 1.0)
        ball.vx = 2.0
        played.step(0.4)
        expect(ball.vx).to_be_less_than(0)
        expect(-ball.vx).to_be_less_than(2.0)

    def it_knocks_another_ball_on():
        played = table()
        moving, still = played.add(0.3, 1.0), played.add(0.5, 1.0)
        moving.vx = 2.0
        played.step(0.12)
        expect(still.vx).to_be_greater_than(1.0)
        expect(moving.vx).to_be_less_than(still.vx)


def describe_holding_a_ball():
    def it_grabs_the_one_near_the_mouse():
        played = table()
        ball = played.add(0.5, 1.0)
        expect(played.grab(0.51, 1.0)).to_be(ball)
        expect(played.grab(0.8, 1.0)).to_be_none()

    def it_stays_where_its_held():
        played = table()
        ball = played.grab(0.5, 1.0) if played.add(0.5, 1.0) else None
        played.step(0.5)
        expect(ball.y).to_equal(1.0)

    def it_goes_where_its_dragged():
        played = table()
        played.add(0.5, 1.0)
        ball = played.grab(0.5, 1.0)
        ball.drag(0.3, 1.6, 0.1)
        played.step(0.01)
        expect((ball.x, ball.y)).to_equal((0.3, 1.6))

    def it_is_thrown_as_its_let_go():
        played = table()
        played.add(0.5, 1.0)
        ball = played.grab(0.5, 1.0)
        ball.drag(0.6, 1.0, 0.05)
        ball.drag(0.7, 1.0, 0.05)
        ball.let_go()
        played.step(0.05)
        expect(ball.vx).to_be_greater_than(1.0)

    def it_drops_from_where_its_let_go_when_still():
        played = table()
        played.add(0.5, 1.0)
        ball = played.grab(0.5, 1.0)
        ball.drag(0.5, 1.2, 0.5)
        for _ in range(4):
            ball.drag(0.5, 1.2, 0.05)
        ball.let_go()
        played.step(0.05)
        expect(abs(ball.vy)).to_be_less_than(0.2)
