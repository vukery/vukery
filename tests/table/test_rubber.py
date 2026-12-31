"""A slingshot's rubber, wrapped round its posts."""

import math

from vukery.table.design import Polygon
from vukery.table.rubber import face, outline
from vukery.testing import expect

POSTS = ((0.2, 0.3), (0.2, 0.2), (0.3, 0.15))           # top, bottom, tip: its face top to tip
RADIUS = 0.02


def _widths(place):
    return place[0], place[1] * 2


def describe_the_rubber():
    def it_is_the_points_themselves_with_no_posts():
        expect(outline(Polygon(POSTS))).to_equal(POSTS)
        expect(face(Polygon(POSTS))).to_equal((POSTS[0], POSTS[-1]))

    def it_wraps_each_post_a_radius_out():
        rubber = outline(Polygon(POSTS, RADIUS))
        nearest = [
            min(math.dist(_widths(spot), _widths(post)) for post in POSTS) for spot in rubber
        ]
        expect(len(rubber) > 2 * len(POSTS)).to_be(True)
        expect({round(apart, 9) for apart in nearest}).to_equal({RADIUS})

    def it_wraps_the_same_whichever_way_round_its_posts_go():
        backwards = Polygon(tuple(reversed(POSTS)), RADIUS)
        xs = [x for x, _ in outline(backwards)]
        expect((round(min(xs), 3), round(max(xs), 3))).to_equal((0.18, 0.32))

    def it_kicks_from_its_face_a_radius_out_from_its_first_and_last_posts():
        (x1, y1), (x2, y2) = face(Polygon(POSTS, RADIUS))
        expect(round(math.dist(_widths((x1, y1)), _widths(POSTS[0])), 9)).to_equal(RADIUS)
        expect(round(math.dist(_widths((x2, y2)), _widths(POSTS[-1])), 9)).to_equal(RADIUS)
        expect(x1 > POSTS[0][0]).to_be(True)                 # out, away from the bottom post
