"""A level's walls, from its black and white map."""

from PIL import Image

from vukery.table.field import Field
from vukery.testing import expect

from .drawn import field

BLOCK = (0.4, 0.9, 0.6, 1.1)


def describe_a_field():
    def it_says_how_far_the_nearest_wall_is():
        expect(field(BLOCK).distance(0.3, 1.0)).to_be_close_to(0.1, 0.005)

    def it_is_negative_inside_a_wall():
        expect(field(BLOCK).distance(0.5, 1.0)).to_be_close_to(-0.1, 0.005)

    def it_faces_away_from_the_wall():
        nx, ny = field(BLOCK).normal(0.35, 1.0)
        expect(nx).to_be_close_to(-1.0, 0.01)
        expect(ny).to_be_close_to(0.0, 0.01)

    def it_is_wall_off_the_map():
        expect(field().distance(-0.1, 1.0)).to_be_less_than(0)

    def it_is_as_long_as_its_map():
        expect(field(length=1.5).length).to_equal(1.5)

    def it_works_at_its_own_size_whatever_the_maps():
        small = Image.new("L", (100, 200), 255)
        expect(Field.from_image(small).width).to_equal(400)


def describe_from_a_map_file():
    def it_keeps_the_field_for_next_time(tmp_path):
        path = tmp_path / "playfield.png"
        Image.new("L", (40, 80), 255).save(path)
        cache = tmp_path / "cache"
        first = Field.from_map(path, cache)

        expect(len(list(cache.iterdir()))).to_equal(1)
        again = Field.from_map(path, cache)
        expect(again.distance(0.5, 1.0)).to_be_close_to(first.distance(0.5, 1.0), 1e-6)
