"""What balls and flippers look like on vuk me's playfield: sprites, from the game's
``assets/table/`` pictures or vukery's own (``scripts/table_sprites.py`` makes them), a level's
plastics drawn over its balls, and a level's map, shown over everything in red.

Drawn from the bottom level up: its balls and flippers, then its plastics; then the next."""

import math
from dataclasses import dataclass
from typing import Any

from vukery.core.log import get_logger
from vukery.core.yaml_values import mapping
from vukery.dashboard import layout as lay
from vukery.table.ball import RADIUS, Ball
from vukery.table.flipper import Flipper
from vukery.table.gate import as_rgb, colour, rgb_pixels
from vukery.table.painted import paint
from vukery.table.play import Play
from vukery.table.target import THICK, DropTarget

log = get_logger("dashboard.table_sprites")
SHADOW = (0.004, -0.006)      # widths the ball's shadow falls: lit from above left; each level
                              # up, it falls as far again
FLIPPER_TIP = 0.5             # flipper.png's tip radius, as a share of its base's
WALL = (230, 40, 40, 110)     # the map's walls, shown over the picture
PAINT = {                     # in F2: gates, and painted switches
    "green": (60, 230, 90, 230), "red": (255, 60, 60, 230),
    "blue": (60, 110, 255, 230), "yellow": (250, 220, 40, 230), "magenta": (255, 60, 220, 230),
    "cyan": (60, 230, 240, 230),
}
HIDDEN = (255, 255, 255, 170)         # the ring over a ball hidden under the plastics
PAINTED = 128                         # F5's map: half see-through
OPAQUE = 128                          # plastics this opaque hide a ball
MOUTH = (60, 220, 255)                # a ball device's mouth, with the map or the editor
PORTAL = (200, 120, 255)              # and a portal, onto another level
GATE_SHUT = (255, 255, 255, 255)      # a gate a coil opens, shut, with the map or the editor
GATE_OPEN = (255, 255, 255, 70)       # and open
TARGET_UP = (245, 240, 225, 255)      # a drop target's face, up
TARGET_DOWN = (20, 20, 24, 230)       # and the slot it's dropped into


@dataclass(frozen=True)
class Shown:
    """What's drawn besides the balls: the map of the level called ``map``, if one is; the
    plastics; and where the mouths and portals are."""

    map: str | None = None
    has_plastics: bool = True
    has_spots: bool = False
    is_painted: bool = False      # the map as it's painted, half see-through, not tinted


class TableSprites:
    def __init__(self, described: dict[str, Any]):
        import pyglet

        levels = {str(name): mapping(level) for name, level in mapping(described["levels"]).items()}
        self.images = _images(mapping(described.get("sprites")))
        self.batch = pyglet.graphics.Batch()
        self.under = {name: pyglet.graphics.Group(order=2 * i) for i, name in enumerate(levels)}
        self.overs = _overs(levels, self.batch)   # each level's plastics
        self.covers = {name: _alpha(str(level["over"])) for name, level in levels.items()
                       if level.get("over")}      # where each level's plastics hide a ball
        self.maps, self.painted = _maps(levels)   # each level's, F2's and F5's
        self.balls: list[tuple[Any, Any]] = []        # (the ball, its shadow)
        self.flippers, self.targets = dict[str, Any](), dict[str, Any]()   # sprites, by name

    def draw(self, play: Play, area: lay.Rect, shown: Shown) -> None:
        """The table in ``area``, and what else is ``shown``."""
        for over in self.overs.values():
            _cover(over, area)
            over.visible = shown.has_plastics
        self._parts(play, area)
        self._balls(play, area)
        self.batch.draw()
        self._over(play, area, shown)

    def _over(self, play: Play, area: lay.Rect, shown: Shown) -> None:
        """The map, and the mouths and portals, over everything, if they're shown."""
        maps = self.painted if shown.is_painted else self.maps
        if shown.map and (walls := maps.get(shown.map)) is not None:
            _cover(walls, area)
            walls.draw()      # see-through: a sprite blends, where a blit wouldn't
        if shown.has_spots:
            _spots(play, area)
            _gates(play, area)
        if shown.has_plastics:
            self._hidden(play, area)

    def _hidden(self, play: Play, area: lay.Rect) -> None:
        """A faint ring over the plastics for each ball under them, so none is lost from view."""
        import pyglet

        levels = list(self.under)
        for ball in play.table.balls:
            above = levels[levels.index(ball.level):]
            if any(_covers(self.covers.get(level), ball, play.setup.length) for level in above):
                x, y = _screen((ball.x, ball.y), area, play.setup.length)
                pyglet.shapes.Arc(x, y, RADIUS * area.w, thickness=2, color=HIDDEN).draw()

    def _flipper(self, flipper: Flipper, area: lay.Rect, length: float) -> None:
        import pyglet

        image = self.images["flipper"]
        if flipper.name not in self.flippers:
            group = self.under[flipper.shape.level]
            self.flippers[flipper.name] = pyglet.sprite.Sprite(image, batch=self.batch, group=group)
        sprite = self.flippers[flipper.name]
        pivot_to_tip = image.width - image.height / 2 * (1 + FLIPPER_TIP)
        sprite.scale = flipper.shape.length * area.w / pivot_to_tip
        sprite.position = (*_screen(flipper.shape.pivot, area, length), 0)
        sprite.rotation = -math.degrees(flipper.angle)

    def _parts(self, play: Play, area: lay.Rect) -> None:
        """The flippers and drop targets where they are now."""
        for flipper in play.table.flippers:
            self._flipper(flipper, area, play.setup.length)
        for target in play.table.targets:
            self._target(target, area, play.setup.length)

    def _target(self, target: DropTarget, area: lay.Rect, length: float) -> None:
        """A drop target's face while it's up; the slot it's in, down."""
        import pyglet

        if target.name not in self.targets:
            self.targets[target.name] = pyglet.shapes.Line(
                0, 0, 0, 0, batch=self.batch, group=self.under[target.level],
            )
        line = self.targets[target.name]
        (line.x, line.y), (line.x2, line.y2) = (_screen(end, area, length) for end in target.ends())
        line.thickness = 2 * THICK * area.w
        line.color = TARGET_UP if target.is_up else TARGET_DOWN

    def _balls(self, play: Play, area: lay.Rect) -> None:
        balls = play.table.balls
        self._enough(len(balls))
        for index, (sprite, shadow) in enumerate(self.balls):
            sprite.visible = shadow.visible = index < len(balls)
            if index < len(balls):
                self._ball(balls[index], (sprite, shadow), area, play.setup.length)

    def _ball(self, ball: Ball, sprites: tuple[Any, Any], area: lay.Rect, length: float) -> None:
        """A ball and its shadow where it is, under its level's plastics."""
        sprite, shadow = sprites
        x, y = _screen((ball.x, ball.y), area, length)
        scale = 2 * RADIUS * area.w / self.images["ball"].width
        sprite.group = shadow.group = self.under[ball.level]
        height = 1 + list(self.under).index(ball.level)
        sprite.update(x=x, y=y, scale=scale)
        shadow.update(x=x + SHADOW[0] * height * area.w, y=y + SHADOW[1] * height * area.w,
                      scale=scale)

    def _enough(self, count: int) -> None:
        """A sprite, and a shadow, for each of ``count`` balls."""
        import pyglet

        while len(self.balls) < count:
            shadow = pyglet.sprite.Sprite(self.images["ball_shadow"], batch=self.batch)
            self.balls.append((pyglet.sprite.Sprite(self.images["ball"], batch=self.batch), shadow))


def _images(sprites: dict[str, Any]) -> dict[str, Any]:
    """The pictures, centred; the flipper's on its pivot, the middle of its round end."""
    images = {name: _centred(_smooth(str(path))) for name, path in sprites.items()}
    images["flipper"].anchor_x = images["flipper"].height // 2
    return images


def _spots(play: Play, area: lay.Rect) -> None:
    """Each mouth and portal, a ring as big as it reaches."""
    import pyglet

    length = play.setup.length
    rings = [(m.x, m.y, m.radius, MOUTH) for m in play.table.mouths]
    rings += [(p.x, p.y, p.radius, PORTAL) for p in play.table.portals]
    for x, y, radius, colour_ in rings:
        sx, sy = _screen((x, y), area, length)
        pyglet.shapes.Arc(sx, sy, radius * area.w, closed=True, thickness=2, color=colour_).draw()


def _gates(play: Play, area: lay.Rect) -> None:
    """Each gate a coil opens: bright while it's shut, faint while it's open."""
    import pyglet

    length = play.setup.length
    for level in play.table.levels.values():
        for gate in (g for g in level.gates if g.coil):
            (x1, y1), (x2, y2) = (_screen(end, area, length) for end in gate.ends)
            colour_ = GATE_OPEN if gate.coil in level.opened else GATE_SHUT
            pyglet.shapes.Line(x1, y1, x2, y2, thickness=3, color=colour_).draw()


def _alpha(path: str) -> tuple[int, int, bytes]:
    """A plastics picture's see-through-ness: its width, height and alpha, a byte a pixel."""
    from PIL import Image

    with Image.open(path) as opened:
        alpha = opened.convert("RGBA").getchannel("A")
    return alpha.width, alpha.height, alpha.tobytes()


def _covers(cover: tuple[int, int, bytes] | None, ball: Ball, length: float) -> bool:
    """Whether the plastics ``cover`` hide ``ball``: opaque where it is."""
    if cover is None:
        return False
    width, height, alpha = cover
    column = min(width - 1, max(0, int(ball.x * width)))
    row = min(height - 1, max(0, int((1 - ball.y / length) * height)))
    return alpha[row * width + column] >= OPAQUE


def _overs(levels: dict[str, dict[str, Any]], batch: Any) -> dict[str, Any]:
    """Each level's plastics that has them: drawn over its balls, under the next level's."""
    import pyglet

    overs: dict[str, Any] = {}
    for order, (name, level) in enumerate(levels.items()):
        if level.get("over"):
            group = pyglet.graphics.Group(order=2 * order + 1)
            overs[name] = pyglet.sprite.Sprite(_loaded(level["over"]), batch=batch, group=group)
    return overs


def _loaded(path: str) -> Any:
    import pyglet

    with open(path, "rb") as file:
        return pyglet.image.load(path, file=file)


def _smooth(path: str) -> Any:
    """A sprite's picture, with its smaller sizes made (mipmaps): shrunk and turning, its edges
    stay smooth instead of shimmering. (pyglet's own mipmapped textures draw nothing on macOS.)"""
    texture = _loaded(path).get_texture()
    _mipmapped(texture)
    return texture


def _mipmapped(texture: Any) -> None:
    """``texture``'s mipmaps made, or, where OpenGL won't make them (Mesa's, on a virtual
    screen), drawn without."""
    import pyglet
    from pyglet.gl.lib import GLException

    gl: Any = pyglet.gl             # untyped
    gl.glBindTexture(texture.target, texture.id)
    try:
        gl.glGenerateMipmap(texture.target)
        gl.glTexParameteri(texture.target, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR_MIPMAP_LINEAR)
    except GLException as error:
        log.info("vuk me: the table's sprites without mipmaps: %s", error)
        gl.glTexParameteri(texture.target, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR)


def _cover(sprite: Any, area: lay.Rect) -> None:
    """``sprite``, a picture of the whole playfield, stretched over ``area``."""
    sprite.update(x=area.x, y=area.y, scale_x=area.w / sprite.image.width,
                  scale_y=area.h / sprite.image.height)


def _screen(point: tuple[float, float], area: lay.Rect, length: float) -> tuple[float, float]:
    """A place on the table (widths) in the window (pixels)."""
    return area.x + point[0] * area.w, area.y + point[1] / length * area.h


def _centred(image: Any) -> Any:
    image.anchor_x, image.anchor_y = image.width // 2, image.height // 2
    return image


def _walls(path: str) -> Any:
    """The map as a sprite, its walls red and see-through and the rest clear; None without
    one."""
    if not path:
        return None
    import pyglet

    width, height, pixels = _tinted(path)
    return pyglet.sprite.Sprite(pyglet.image.ImageData(width, height, "RGBA", pixels))


def _maps(levels: dict[str, dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Each level's map, as F2 shows it (tinted) and as F5 does (as it's painted)."""
    paths = {name: str(level.get("map", "")) for name, level in levels.items()}
    return ({name: _walls(path) for name, path in paths.items()},
            {name: _painted(path) for name, path in paths.items()})


def _painted(path: str) -> Any:
    """The map as it's painted, half see-through; None without one."""
    if not path:
        return None
    import pyglet

    width, height, pixels = _rgba(path)
    sprite = pyglet.sprite.Sprite(pyglet.image.ImageData(width, height, "RGBA", pixels))
    sprite.opacity = PAINTED
    return sprite


def _rgba(path: str) -> tuple[int, int, bytes]:
    """A map's pixels in RGBA, bottom row first, as pyglet takes a picture: read by Pillow, as a
    map in any of PNG's kinds (a 1-bit one, say) reads the same everywhere."""
    from PIL import Image

    with Image.open(path) as opened:
        rgba = opened.convert("RGBA").transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        return rgba.width, rgba.height, rgba.tobytes()


def _tinted(path: str) -> tuple[int, int, bytes]:
    """The map's walls in red, and its gates in their green and red, bottom row first, as
    pyglet takes a picture."""
    from PIL import Image

    with Image.open(path) as opened:      # read while it's open: an RGB map is itself
        rgb = as_rgb(opened)
        shown = bytes(byte for pixel in rgb_pixels(rgb) for byte in _shown(pixel))
    tinted = Image.frombytes("RGBA", rgb.size, shown)
    flipped = tinted.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    return rgb.width, rgb.height, flipped.tobytes()


def _shown(pixel: tuple[int, int, int]) -> tuple[int, int, int, int]:
    """A map's pixel, as F2 shows it: a gate's or a painted switch's bright, a wall's
    see-through red, the rest clear."""
    if name := colour(*pixel) or paint(*pixel):
        return PAINT[name]
    return WALL if sum(pixel) < 3 * 128 else (0, 0, 0, 0)
