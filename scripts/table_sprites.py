"""Make vukery's own table: in vukery/assets/table/, ball.png, ball_shadow.png, flipper.png and
playfield.png.

The pictures vuk me draws balls and flippers with, on a game's playfield, unless the game has its
own (assets/table/ in the game, by the same names). Made here from nothing, so they're vukery's,
MIT like the rest.

- **ball.png:** a steel ball, lit from above left, the playfield's light along its lower edge.
- **ball_shadow.png:** the soft shadow under it.
- **flipper.png:** a flipper pointing right, its pivot at the middle of its round end (the left
  of the picture, a quarter of its height in from that edge); a white bat, tintable, in a red
  rubber.
- **playfield.png:** the collision map for vukery's own playfield picture (assets/playfield.jpg),
  for a game without its own: white rolls, black is a wall. A round top, a guide down each side
  to its flipper, and the apron, with the drain between the flippers. The flippers' pivots are the
  dashboard's (``vukery.dashboard.layout.flipper_spots``).

    uv run python scripts/table_sprites.py
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).parents[1] / "vukery" / "assets" / "table"
BIGGER = 4                    # drawn this much larger, then scaled down: smooth edges

BALL = 128                    # pixels across
FLIPPER = (384, 112)          # pointing right: 3 inches long, its round end 1.1 inches across
TIP = 0.5                     # the tip's radius, as a share of the base's
RUBBER = 0.16                 # of the base's radius
RUBBER_RED = (196, 30, 36)

MAP = (400, 800)              # the collision map: a 1:2 playfield, 1.3 mm a pixel
EDGE = 0.02                   # widths of wall around it
ARCH = 0.4                    # the round top's radius, in widths
# the left side's guide and apron, in widths from the bottom left (the right's is its mirror,
# about the playfield's middle as the flippers are: their pivots are at 0.24 and 0.72)
LEFT_SIDE = [(0, 0.95), (0.035, 0.95), (0.035, 0.62), (0.215, 0.478), (0.235, 0.40),
             (0.36, 0.316), (0.36, 0), (0, 0)]
MIRROR = 0.96                 # x on the right is this less x on the left
BAT_WHITE = (246, 244, 238)


def _ball():
    size = BALL * BIGGER
    picture = Image.new("RGBA", (size, size))
    pixels = picture.load()
    middle = size / 2

    for y in range(size):
        for x in range(size):
            dx, dy = (x - middle) / middle, (y - middle) / middle
            if dx * dx + dy * dy <= 1:
                pixels[x, y] = _steel(dx, dy)

    return picture.resize((BALL, BALL), Image.Resampling.LANCZOS)


def _steel(dx, dy):
    """The ball's color at (dx, dy), each -1 to 1 from its middle: a chrome sphere."""
    dz = math.sqrt(max(0.0, 1 - dx * dx - dy * dy))
    light = max(0.0, -0.45 * dx - 0.55 * dy + 0.7 * dz)
    shine = light**24 * 255
    sky = 90 + 70 * (1 - dy) / 2                # the room above, lighter at the top
    floor = max(0.0, dy - 0.35) * 160           # the lit playfield, along the lower edge
    rim = (1 - dz) ** 3 * 70                    # darker toward the edge

    gray = max(0.0, min(255.0, sky * dz + 40 * light + shine - rim))
    return (
        int(min(255, gray + floor * 0.9)),
        int(min(255, gray + floor * 0.8)),
        int(min(255, gray + floor * 0.6)),
        255,
    )


def _shadow():
    size = BALL * 2
    picture = Image.new("RGBA", (size, size))
    draw = ImageDraw.Draw(picture)
    inset = size // 4
    draw.ellipse((inset, inset, size - inset, size - inset), fill=(0, 0, 0, 150))
    return picture.filter(ImageFilter.GaussianBlur(size / 10))


def _flipper():
    width, height = FLIPPER[0] * BIGGER, FLIPPER[1] * BIGGER
    picture = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(picture)
    base = height / 2
    tip = base * TIP
    pivot, end = (base, height / 2), (width - tip, height / 2)

    _bat(draw, pivot, end, base, tip, RUBBER_RED)
    rubber = base * RUBBER
    _bat(draw, pivot, end, base - rubber, tip - rubber, BAT_WHITE)
    _pivot(draw, pivot, base * 0.28)

    return picture.resize(FLIPPER, Image.Resampling.LANCZOS)


def _bat(draw, pivot, end, base, tip, color):
    """A tapered bat: two round ends, and the lines that touch both."""
    (x1, y1), (x2, y2) = pivot, end
    draw.ellipse((x1 - base, y1 - base, x1 + base, y1 + base), fill=color)
    draw.ellipse((x2 - tip, y2 - tip, x2 + tip, y2 + tip), fill=color)

    lean = math.asin((base - tip) / (x2 - x1))
    upper = [(x1 - base * math.sin(lean), y1 - base * math.cos(lean)),
             (x2 - tip * math.sin(lean), y2 - tip * math.cos(lean))]
    lower = [(x2 - tip * math.sin(lean), y2 + tip * math.cos(lean)),
             (x1 - base * math.sin(lean), y1 + base * math.cos(lean))]
    draw.polygon(upper + lower, fill=color)


def _pivot(draw, at, radius):
    """The flipper's shaft, through the round end."""
    x, y = at
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=(190, 186, 178))
    inner = radius * 0.55
    draw.ellipse((x - inner, y - inner, x + inner, y + inner), fill=(120, 116, 110))


def _map():
    width, height = MAP
    picture = Image.new("L", MAP, 255)
    draw = ImageDraw.Draw(picture)

    def pixel(point):
        return point[0] * width, (height / width - point[1]) * width

    draw.rectangle((0, 0, width - 1, height - 1), outline=0, width=round(EDGE * width))
    draw.polygon([pixel(p) for p in LEFT_SIDE], fill=0)
    draw.polygon([pixel((MIRROR - x if x else 1, y)) for x, y in LEFT_SIDE], fill=0)
    _arch(draw, width)
    return picture.convert("1")


def _arch(draw, width):
    """The top's corners, rounded: black outside a circle in each."""
    radius = ARCH * width
    for left in (0, width - radius):
        corner = (left, 0, left + radius, radius)
        draw.rectangle(corner, fill=0)
        centre_x = left + radius if left == 0 else left
        draw.ellipse((centre_x - radius, 0, centre_x + radius, 2 * radius), fill=255)
    draw.rectangle((0, 0, width - 1, round(EDGE * width)), fill=0)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pictures = (("ball", _ball()), ("ball_shadow", _shadow()), ("flipper", _flipper()),
                ("playfield", _map()))
    for name, picture in pictures:
        picture.save(OUT / f"{name}.png", optimize=True)
        print(OUT / f"{name}.png")


if __name__ == "__main__":
    main()
