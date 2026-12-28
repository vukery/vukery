"""Draw Comet Chasers' table: its playfield and backbox pictures, and the maps balls roll on in
vuk me, all from the one set of places below, so they line up.

    uv run python scripts/draw_table.py

- ``assets/images/playfield.png`` and ``backbox.png``: what vuk me shows.
- ``assets/table/playfield.png``: the playfield's map: white rolls and black is a wall; blue
  kicks (the slingshots and pop bumpers), yellow is a target (the star), magenta a drop target
  (the meteors), cyan a rollover (the top lanes), green alone a spinner (the scope's), green
  beside red a one-way gate (the shooter lane's), and red alone a gate shut both ways (the
  scope's shutter, which its coil opens).
- ``assets/table/observatory.png``: the observatory ramp's, a level up.
- ``assets/table/playfield_over.png``: the ramp's clear plastic, over the playfield's balls.

Places are (x, y): fractions of the playfield from its bottom left, as ``config/dashboard.yaml``'s
are. Sizes are in playfield widths.
"""

import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

GAME = Path(__file__).parents[1]
MAP = 400                     # a map's width, in pixels
ART = 800                     # the pictures'
EDGE = 0.02                   # the outer wall
ARCH = 0.45                   # the top corners' radius

# the playfield's walls: rectangles (x1, y1, x2, y2) and polygons (lists of points); the right
# side mirrors the left about MIDDLE
MIDDLE = 0.45
RUBBER = (0, 0, 255)          # in the map: blue kicks
TARGET = (255, 255, 0)        # yellow is a target
DROP = (255, 0, 255)          # magenta a drop target
ROLLOVER = (0, 255, 255)      # cyan a rollover
GREEN, RED = (0, 255, 0), (255, 0, 0)   # a gate: through from green to red
PEAK = 0.012                  # a post's top, rising to a point: no ball balances on it


def _post(x1, y1, x2, y2):
    """A thin wall, pointed at the top."""
    return [(x1, y1), (x2, y1), (x2, y2), ((x1 + x2) / 2, y2 + PEAK), (x1, y2)]


LEFT_WALLS = [
    # the inlane's guide, ending over the flipper's pivot, so the ball rolls onto the flipper
    [(0.08, 0.36), (0.095, 0.37), (0.095, 0.185), (0.255, 0.128), (0.255, 0.11), (0.08, 0.16)],
    # the apron, just under the flipper at rest, and the drain between the flippers; under it,
    # the outlane runs down to the trough
    [(0.08, 0.16), (0.255, 0.11), (0.27, 0.095), (0.40, 0.058), (0.40, 0.04), (0.08, 0.155)],
    [(0.17, 0.32), (0.17, 0.215), (0.25, 0.175)],                    # the slingshot
    [(0.02, 0.0), (0.02, 0.14), (0.40, 0.0)],                        # the outlane's floor, sloping
]
SLING = LEFT_WALLS[2]
# what the apron covers: the outlane's way to the trough, under it, as on a real machine
APRON = [(0.02, 0.16), (0.08, 0.16), (0.255, 0.11), (0.27, 0.095), (0.40, 0.058), (0.40, 0.0),
         (0.02, 0.0)]
ONE_SIDED = [
    (0.0, 0.0, 0.025, 0.62),                                         # the left wall
    (0.04, 0.42, 0.10, 0.62),                                        # the ramp entrance's left
    (0.22, 0.44, 0.24, 0.62),                                        # and right
    [(0.02, 0.62), (0.24, 0.62), (0.24, 0.645), (0.02, 0.72)],       # its roof, sloping off
    _post(0.87, 0.0, 0.885, 0.78),                                   # the shooter lane's wall
    (0.88, 0.0, 1.0, 0.03),                                          # under the plunger
    _post(0.395, 0.49, 0.41, 0.58), _post(0.49, 0.49, 0.505, 0.58),  # the scope's channel
]
POSTS = [_post(x, 0.76, x + 0.014, 0.82) for x in (0.263, 0.383, 0.503, 0.623)]   # top lanes'
POPS = {"s_pop_left": (0.33, 0.69), "s_pop_right": (0.57, 0.69), "s_pop_top": (0.45, 0.635)}
POP = 0.04                    # a bumper's radius
RAMP = [(0.16, 0.46), (0.16, 0.83), (0.22, 0.90), (0.70, 0.90), (0.76, 0.85), (0.76, 0.40)]
RAMP_WIDTH = 0.11

# what the pictures show where, for the lights and switches placed on them
LANES = {"s_lane_1": (0.33, 0.79), "s_lane_2": (0.45, 0.79), "s_lane_3": (0.57, 0.79)}
TARGETS = {"s_meteor_1": (0.58, 0.47), "s_meteor_2": (0.65, 0.47), "s_meteor_3": (0.72, 0.47)}
WIRE = (0.012, 0.012)         # a top lane's rollover: its half width, and half height
METEOR = (0.055, 0.007)       # a meteor's width, and half its height (of the length)
STAR = (0.24, 0.47, 0.252, 0.55)   # the star target, on the observatory entrance's right wall
GATE = ((0.87, 0.787), (0.99, 0.84))   # the shooter lane's gate: from the lane wall's top up
SHUTTER = ((0.405, 0.49), (0.495, 0.49))    # across the bottom of the scope's channel
SPINNER = (0.41, 0.537, 0.49, 0.543)         # the spinner's blade, across the channel
GATE_THICK = 0.008            # widths of green, and of red: through from the lane, not back
NIGHT = ((8, 10, 32), (40, 14, 60))   # the sky, bottom to top
METAL = (52, 58, 78)
RAIL = (150, 160, 190)
GOLD = (250, 200, 60)


def main():
    (GAME / "assets" / "table").mkdir(parents=True, exist_ok=True)
    (GAME / "assets" / "images").mkdir(parents=True, exist_ok=True)
    walls = _walls(MAP)
    walls.save(GAME / "assets" / "table" / "playfield.png")
    _ramp(MAP).save(GAME / "assets" / "table" / "observatory.png")
    _plastic(ART).save(GAME / "assets" / "table" / "playfield_over.png")
    _playfield(ART).save(GAME / "assets" / "images" / "playfield.png")
    _backbox(ART).save(GAME / "assets" / "images" / "backbox.png")


# --- the maps


def _solid(width):
    """The playfield's walls, black on white: what the art draws in metal."""
    image = Image.new("RGB", (width, 2 * width), "white")
    draw = ImageDraw.Draw(image)
    _arch(draw, width)            # first: its corners are rounded by painting white
    for wall in [*LEFT_WALLS, *(_mirrored(w) for w in LEFT_WALLS), *ONE_SIDED, *POSTS]:
        draw.polygon(_corners(wall, width), fill="black")
    return image


def _walls(width):
    """The playfield's map: its walls, and what's painted on them."""
    image = _solid(width)
    draw = ImageDraw.Draw(image)
    for sling in (SLING, _mirrored(SLING)):
        face = [_pixel(sling[0], width), _pixel(sling[2], width)]
        draw.line(face, fill=RUBBER, width=max(2, width // 100))
    for x, y in POPS.values():
        _circle(draw, (x, y), POP, width, RUBBER)
    for corners in _meteors():
        draw.rectangle(_box(corners, width), fill=DROP)
    draw.rectangle(_box(STAR, width), fill=TARGET)
    for corners in _wires():
        draw.rectangle(_box(corners, width), fill=ROLLOVER)
    draw.line([_pixel(end, width) for end in SHUTTER], fill=RED, width=max(3, width // 100))
    draw.rectangle(_box(SPINNER, width), fill=GREEN)
    for colour, side in ((GREEN, -1), (RED, 1)):
        draw.polygon(_corners(_gate_side(side), width), fill=colour)
    return image


def _wires():
    """Each top lane's rollover: (x1, y1, x2, y2)."""
    return [(x - WIRE[0], y - WIRE[1], x + WIRE[0], y + WIRE[1]) for x, y in LANES.values()]


def _meteors():
    """Each meteor's (x1, y1, x2, y2)."""
    half_width, half_height = METEOR[0] / 2, METEOR[1]
    return [(x - half_width, y - half_height, x + half_width, y + half_height)
            for x, y in TARGETS.values()]


def _gate_side(side):
    """The gate's green (``side`` -1: under, toward the lane) or red half (1), as a polygon."""
    (x1, y1), (x2, y2) = GATE
    dx, dy = x2 - x1, (y2 - y1) * 2                  # in widths: the length is 2
    size = (dx * dx + dy * dy) ** 0.5
    nx, ny = -dy / size * GATE_THICK * side, dx / size * GATE_THICK * side / 2
    return [(x1, y1), (x2, y2), (x2 + nx, y2 + ny), (x1 + nx, y1 + ny)]


def _box(corners, width):
    """(x1, y1, x2, y2) in places, as a rectangle in pixels."""
    (left, bottom), (right, top) = (_pixel(corners[:2], width), _pixel(corners[2:], width))
    return (left, top, right, bottom)


def _ramp(width):
    """The observatory's map: just the ramp, up the left, over the top and down the right."""
    image = Image.new("L", (width, 2 * width), 0)
    draw = ImageDraw.Draw(image)
    draw.line([_pixel(p, width) for p in RAMP], fill=255, width=round(RAMP_WIDTH * width),
              joint="curve")
    return image.convert("1")


def _arch(draw, width):
    """The top's corners rounded, and the outer wall all round."""
    height, radius = 2 * width, ARCH * width
    for left in (0, width - radius):
        draw.rectangle((left, 0, left + radius, radius), fill="black")
        centre = left + radius if left == 0 else left
        draw.ellipse((centre - radius, 0, centre + radius, 2 * radius), fill="white")
    for (x1, y1, x2, y2) in ((0, 0, width, EDGE * width), (0, 0, EDGE * width, height),
                             (width - EDGE * width, 0, width, height),
                             (0, height - EDGE * width, width, height)):
        draw.rectangle((x1, y1, x2, y2), fill="black")


# --- the pictures


def _playfield(width):
    """The playfield: a night sky, the walls in metal, the bumpers, slings and inserts."""
    sky = _sky(width)
    walls = _solid(width).convert("L")
    solid = ImageChops.invert(walls)
    sky.paste(METAL, mask=solid)
    rim = solid.filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(3))
    sky.paste(RAIL, mask=rim)
    draw = ImageDraw.Draw(sky)
    _bumpers(draw, width)
    _slings(draw, width)
    _targets(draw, width)
    _inserts(draw, width)
    _words(draw, width)
    return sky


def _sky(width):
    height = 2 * width
    sky = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(sky)
    for row in range(height):
        share = row / height
        draw.line((0, row, width, row), fill=tuple(
            round(top + (bottom - top) * share) for bottom, top in zip(*NIGHT, strict=True)))
    _nebula(sky, width)
    chance = random.Random(1986)
    for _ in range(900):
        x, y, size = chance.random() * width, chance.random() * height, chance.random()
        glow = 120 + round(135 * size)
        draw.point((x, y), fill=(glow, glow, min(255, glow + 30)))
    _comet(sky, width)
    return sky


def _nebula(sky, width):
    """Soft clouds of color, blurred."""
    clouds = Image.new("RGB", sky.size)
    draw = ImageDraw.Draw(clouds)
    for (x, y), radius, color in (((0.25, 0.55), 0.35, (90, 30, 120)),
                                  ((0.75, 0.75), 0.3, (20, 70, 130)),
                                  ((0.5, 0.3), 0.25, (110, 40, 80))):
        _circle(draw, (x, y), radius, width, color)
    blurred = clouds.filter(ImageFilter.GaussianBlur(width / 10))
    sky.paste(ImageChops.add(sky, blurred, scale=1.6))


def _comet(sky, width):
    """A comet low on the left, its tail streaming up and to the left, glowing over the sky."""
    head = (0.34, 0.37)
    tail = Image.new("RGB", sky.size)
    draw = ImageDraw.Draw(tail)
    for step in range(40, 0, -1):
        share = step / 40
        x, y = head[0] - 0.1 * share, head[1] + 0.04 * share
        glow = round(160 * (1 - share))
        _circle(draw, (x, y), 0.012 + 0.03 * share, width, (glow // 2, glow * 3 // 4, glow))
    sky.paste(ImageChops.add(sky, tail.filter(ImageFilter.GaussianBlur(width / 100))))
    _circle(ImageDraw.Draw(sky), head, 0.016, width, (255, 250, 230))


def _bumpers(draw, width):
    for xy in POPS.values():
        _circle(draw, xy, POP, width, (240, 240, 250))
        _circle(draw, xy, POP * 0.75, width, (220, 60, 90))
        _circle(draw, xy, POP * 0.35, width, GOLD)


def _slings(draw, width):
    for sling in (SLING, _mirrored(SLING)):
        draw.polygon(_corners(sling, width), fill=(60, 140, 220), outline=(255, 255, 255),
                     width=round(width * 0.008))


def _targets(draw, width):
    """The meteors (drop targets), the star (a stand-up) and the shooter lane's gate."""
    edge = max(1, width // 400)
    for corners in _meteors():
        draw.rectangle(_box(corners, width), fill=(250, 140, 50), outline=(255, 230, 200),
                       width=edge)
    draw.rectangle(_box(STAR, width), fill=GOLD, outline=(255, 250, 220), width=edge)
    draw.line([_pixel(end, width) for end in GATE], fill=RAIL, width=max(2, width // 150))
    draw.line([_pixel(end, width) for end in SHUTTER], fill=(120, 200, 255),
              width=max(3, width // 100))
    for x1, y1, x2, y2 in _wires():           # a rollover's wire, along its lane
        draw.line([_pixel(((x1 + x2) / 2, y1), width), _pixel(((x1 + x2) / 2, y2), width)],
                  fill=RAIL, width=max(2, width // 300))


def _inserts(draw, width):
    """Under the lights: the lanes', the meteors', the comet's, the ramp's arrows and shoot
    again."""
    for x, y in [*((x, 0.74) for x, _ in LANES.values()), *((x, 0.43) for x, _ in
                                                            TARGETS.values())]:
        _circle(draw, (x, y), 0.022, width, (40, 40, 70))
    for y in (0.34, 0.37, 0.40):
        _arrow(draw, (0.16, y), width, (40, 70, 90))
    _circle(draw, (0.45, 0.455), 0.03, width, (60, 30, 20))
    _circle(draw, (0.45, 0.17), 0.026, width, (60, 20, 30))


def _words(draw, width):
    font = ImageFont.load_default(size=round(width * 0.075))
    small = ImageFont.load_default(size=round(width * 0.028))
    draw.text(_pixel((0.45, 0.27), width), "COMET", font=font, anchor="mm", fill=GOLD)
    draw.text(_pixel((0.45, 0.23), width), "CHASERS", font=font, anchor="mm", fill=GOLD)
    for xy, word in (((0.16, 0.31), "OBSERVATORY"), ((0.65, 0.41), "METEORS"),
                     ((0.45, 0.43), "SCOPE"), ((0.45, 0.15), "AGAIN")):
        draw.text(_pixel(xy, width), word, font=small, anchor="mm", fill=(220, 220, 240))


def _plastic(width):
    """The ramp's clear plastic, with a rail along each side, and the aprons: over the playfield's
    balls."""
    image = Image.new("RGBA", (width, 2 * width), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for apron in (APRON, _mirrored(APRON)):
        draw.polygon(_corners(apron, width), fill=(*METAL, 255), outline=(*RAIL, 255),
                     width=max(2, width // 200))
    points = [_pixel(p, width) for p in RAMP]
    draw.line(points, fill=(220, 230, 255, 230), width=round((RAMP_WIDTH + 0.012) * width),
              joint="curve")
    draw.line(points, fill=(90, 170, 255, 110), width=round(RAMP_WIDTH * width), joint="curve")
    return image


def _backbox(width):
    """The backbox: the sky, a comet, and the game's name."""
    sky = _sky(width).crop((0, 0, width, width))
    draw = ImageDraw.Draw(sky)
    font = ImageFont.load_default(size=round(width * 0.14))
    draw.text((width / 2, width * 0.42), "COMET", font=font, anchor="mm", fill=GOLD)
    draw.text((width / 2, width * 0.58), "CHASERS", font=font, anchor="mm", fill=GOLD)
    return sky


# --- places


def _mirrored(wall):
    if isinstance(wall, tuple):
        x1, y1, x2, y2 = wall
        return (2 * MIDDLE - x2, y1, 2 * MIDDLE - x1, y2)
    return [(2 * MIDDLE - x, y) for x, y in wall]


def _corners(wall, width):
    if isinstance(wall, tuple):
        x1, y1, x2, y2 = wall
        wall = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
    return [_pixel(point, width) for point in wall]


def _pixel(point, width):
    x, y = point
    return x * width, (1 - y) * 2 * width


def _circle(draw, xy, radius, width, fill):
    x, y = _pixel(xy, width)
    r = radius * width
    draw.ellipse((x - r, y - r, x + r, y + r), fill=fill)


def _arrow(draw, xy, width, fill):
    x, y = _pixel(xy, width)
    w = 0.03 * width
    draw.polygon([(x - w, y + w / 2), (x, y - w / 2), (x + w, y + w / 2)], fill=fill)


if __name__ == "__main__":
    main()
