"""What's drawn is kept from frame to frame: made once, then only changed."""

import sys
import types
from types import SimpleNamespace
from typing import ClassVar

import pytest

from vukery.mc.paint import Box, Lettering, Paint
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
    pyglet.sprite = SimpleNamespace(Sprite=Made)
    monkeypatch.setitem(sys.modules, "pyglet", pyglet)
    return Paint()


WHITE, CLEAR = (255, 255, 255, 255), (255, 255, 255, 0)


def _text(paint, text, x=0, color=WHITE, size=20):
    paint.text(text, x, 10, Lettering(size, None, "left", color))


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
            paint.picture(picture, Box(5, 6, 200, 25), opacity, rotation=-30)
        expect(len(Made.made)).to_equal(1)
        last = Made.drawn[1]
        expect((last["scale_x"], last["scale_y"], last["rotation"])).to_equal((2, 0.5, -30))
        expect(last["opacity"]).to_equal(128)

    def it_forgets_a_video_thats_over(paint):
        picture = SimpleNamespace(width=100, height=50)
        paint.start("main")
        paint.picture(picture, Box(0, 0, 100, 50), 255)
        paint.forget(picture)
        expect(Made.made[0].deleted).to_be_true()
        paint.start("main")
        paint.picture(picture, Box(0, 0, 100, 50), 255)
        expect(len(Made.made)).to_equal(2)
