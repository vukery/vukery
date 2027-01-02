"""What's drawn is kept from frame to frame: made once, then only changed."""

import sys
import types
from types import SimpleNamespace
from typing import ClassVar

import pytest

from vukery.mc.paint import Box, Face, Lettering, Look, Paint
from vukery.testing import expect


class Made:
    """Stands in for a pyglet text, rectangle or sprite: what it was given, and how it's drawn."""

    made: ClassVar[list] = []
    drawn: ClassVar[list] = []

    def __init__(self, *_settings, **settings):
        self.opacity, self.deleted = 255, False
        self.__dict__.update(settings)
        Made.made.append(self)

    def update(self, **settings):
        self.__dict__.update(settings)

    def draw(self):
        Made.drawn.append(dict(self.__dict__))

    def delete(self):
        self.deleted = True


class Label(Made):
    def __init__(self, text, **settings):
        super().__init__(text=text, **settings)


class Rectangle(Made):
    def __init__(self, x, y, width, height, color):
        super().__init__(position=(x, y), width=width, height=height, color=color)


class Sprite(Made):
    def __init__(self, image, x, y):
        super().__init__(image=image, position=(x, y), color=(255, 255, 255, 255))


class Region(SimpleNamespace):
    """Stands in for a part of a texture: where it is in it."""


class Picture(SimpleNamespace):
    """Stands in for a picture: its size, and its texture's parts."""

    def get_texture(self):
        return SimpleNamespace(get_region=lambda x, y, width, height: Region(
            at=(x, y),
            width=width,
            height=height,
        ))


class RoundedRectangle(Made):
    def __init__(self, x, y, width, height, radius, segments, color):
        super().__init__(
            position=(x, y),
            width=width,
            height=height,
            radius=radius,
            segments=segments,
            color=color,
        )


@pytest.fixture
def paint(monkeypatch):
    Made.made, Made.drawn = [], []
    pyglet = types.ModuleType("pyglet")
    pyglet.text = SimpleNamespace(Label=Label)
    pyglet.shapes = SimpleNamespace(Rectangle=Rectangle, RoundedRectangle=RoundedRectangle)
    pyglet.sprite = SimpleNamespace(Sprite=Sprite)
    monkeypatch.setitem(sys.modules, "pyglet", pyglet)
    return Paint()


WHITE, CLEAR = (255, 255, 255, 255), (255, 255, 255, 0)
PLAIN = Face()


def _text(paint, text, x=0, color=WHITE, size=20, face=PLAIN):
    paint.text(text, x, 10, Lettering(size, face, "left", color))


def describe_paint():
    def it_makes_a_text_once_and_moves_it(paint):
        for x in (0, 5, 10):
            paint.start("main")
            _text(paint, "TIP", x)
        expect(len(Made.made)).to_equal(1)
        expect([text.get("position", (0, 10, 0)) for text in Made.drawn]).to_equal(
            [(0, 10, 0), (5, 10, 0), (10, 10, 0)]
        )

    def it_changes_its_words_and_color(paint):
        paint.start("main")
        _text(paint, "1,000")
        paint.start("main")
        _text(paint, "2,000", color=CLEAR)
        expect(len(Made.made)).to_equal(1)
        expect((Made.drawn[1]["text"], Made.drawn[1]["color"])).to_equal(("2,000", CLEAR))

    def it_keeps_one_for_each_text_of_a_kind(paint):
        for _ in range(2):
            paint.start("main")
            _text(paint, "ONE")
            _text(paint, "TWO")
            _text(paint, "BIG", size=90)
        expect(len(Made.made)).to_equal(3)
        expect([text["text"] for text in Made.drawn]).to_equal(["ONE", "TWO", "BIG"] * 2)

    def it_draws_a_text_in_its_fonts_weight_and_slant(paint):   # a bold-only font, on Linux too
        paint.start("main")
        _text(paint, "TILT", face=Face("Caslon Antique", "bold", is_italic=True))
        label = Made.made[0]
        expect((label.font_name, label.weight, label.italic)).to_equal(
            ("Caslon Antique", "bold", True),
        )

    def it_keeps_one_for_each_face(paint):
        for _ in range(2):
            paint.start("main")
            _text(paint, "ONE")
            _text(paint, "ONE", face=Face("Caslon Antique", "bold"))
        expect(len(Made.made)).to_equal(2)
        expect(Made.made[0].weight).to_equal("normal")

    def it_keeps_each_displays_own(paint):   # a window can't draw another's
        for display in ("main", "apron", "main"):
            paint.start(display)
            _text(paint, "TIP")
        expect(len(Made.made)).to_equal(2)

    def it_resizes_and_recolors_a_rectangle(paint):
        paint.start("main")
        paint.rectangle(Box(0, 0, 10, 10), WHITE)
        paint.start("main")
        paint.rectangle(Box(1, 2, 30, 40), CLEAR)
        expect(len(Made.made)).to_equal(1)
        last = Made.drawn[1]
        expect((last["position"], last["width"], last["height"], last["color"])).to_equal(
            ((1, 2), 30, 40, CLEAR)
        )

    def it_rounds_the_corners_its_told_to(paint):
        paint.start("main")
        paint.rectangle(Box(0, 0, 100, 40), WHITE, 10, ("bottom_left",))
        expect(Made.drawn[0]["radius"]).to_equal((10, 0.0, 0.0, 0.0))   # pyglet's order: clockwise
        expect(Made.drawn[0]["segments"]).to_equal((14, 1, 1, 1))       # a square corner has one

    def it_rounds_no_more_than_half_its_height(paint):
        paint.start("main")
        paint.rectangle(Box(0, 0, 100, 40), WHITE, 50, ("top_right",))
        expect(Made.drawn[0]["radius"]).to_equal((0.0, 0.0, 20, 0.0))

    def it_makes_a_rounded_one_again_only_when_its_size_changes(paint):
        for x, width in ((0, 100), (5, 100), (5, 120)):
            paint.start("main")
            paint.rectangle(Box(x, 0, width, 40), WHITE, 10, ("bottom_left",))
        expect(len(Made.made)).to_equal(2)
        expect(Made.made[0].deleted).to_equal(True)

    def it_scales_turns_and_fades_a_picture(paint):
        picture = SimpleNamespace(width=100, height=50)
        for opacity in (255, 128):
            paint.start("main")
            paint.picture(picture, Box(5, 6, 200, 25), Look(opacity, rotation=-30))
        expect(len(Made.made)).to_equal(1)
        last = Made.drawn[1]
        expect((last["scale_x"], last["scale_y"], last["rotation"])).to_equal((2, 0.5, -30))
        expect(last["color"]).to_equal((255, 255, 255, 128))

    def it_tints_a_picture_and_keeps_how_solid_it_is(paint):
        paint.start("main")
        paint.picture(SimpleNamespace(width=10, height=10), Box(0, 0, 10, 10), Look(
            128,
            tint=(255, 0, 0),
        ))
        expect(Made.drawn[0]["color"]).to_equal((255, 0, 0, 128))

    def it_draws_part_of_a_picture_by_its_center(paint):
        picture = Picture(width=200, height=100)
        paint.start("main")
        paint.picture(picture, Box(0, 0, 50, 100), Look(part=(0.5, 0.0, 0.25, 1.0)))
        shown = Made.drawn[0]["image"]
        expect((shown.at, shown.width, shown.height)).to_equal(((100, 0), 50, 100))
        expect((shown.anchor_x, shown.anchor_y)).to_equal((25, 50))
        expect(Made.drawn[0]["scale_x"]).to_equal(1)

    def it_keeps_a_part_and_changes_it_on_the_same_sprite(paint):
        picture = Picture(width=200, height=100)
        for shown in (0.5, 0.5, 0.25):
            paint.start("main")
            paint.picture(picture, Box(0, 0, 50, 100), Look(part=(0.0, 0.0, shown, 1.0)))
        expect(len(Made.made)).to_equal(1)
        expect(Made.drawn[0]["image"]).to_be(Made.drawn[1]["image"])
        expect(Made.drawn[2]["image"].width).to_equal(50)

    def it_forgets_a_video_thats_over(paint):
        picture = SimpleNamespace(width=100, height=50)
        paint.start("main")
        paint.picture(picture, Box(0, 0, 100, 50))
        paint.forget(picture)
        expect(Made.made[0].deleted).to_be_true()
        paint.start("main")
        paint.picture(picture, Box(0, 0, 100, 50))
        expect(len(Made.made)).to_equal(2)


def describe_a_box():
    def it_fits_a_shape_in_it_centered_with_bars_above_and_below():   # 8:3 on a 16:9 monitor
        expect(Box(0, 0, 1920, 1080).fitted(1280, 480)).to_equal(Box(0, 180, 1920, 720))

    def it_fits_one_with_bars_at_the_sides():
        expect(Box(10, 0, 1000, 480).fitted(800, 480)).to_equal(Box(110, 0, 800, 480))

    def it_fills_one_of_its_own_shape():
        expect(Box(0, 0, 1280, 480).fitted(1280, 480)).to_equal(Box(0, 0, 1280, 480))

    def it_has_nothing_to_fit_without_a_size():
        expect(Box(0, 0, 1280, 480).fitted(0, 480)).to_equal(Box(640, 240, 0, 0))
