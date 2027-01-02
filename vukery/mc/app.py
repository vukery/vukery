"""The default media controller: pyglet windows, one per display, fed by the engine.

Runs as its own process (``python -m vukery.mc``), started by ``vuk us``. It connects to
the engine, retrying until the engine is up, and draws what ``MediaState``
says. Each display is full screen on its own monitor (``screen:`` in its
``displays:`` entry, or the next one in order). pyglet is only imported
here and in the dashboard, so the engine never needs it.
"""

import asyncio
import math
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path
from typing import Any, cast

from vukery.core.log import get_logger
from vukery.mc.paint import Box, Face, Lettering, Look, Paint
from vukery.mc.shading import ShaderBook
from vukery.mc.shapes import ShapeBook
from vukery.mc.state import (
    Draw,
    DrawImage,
    DrawRect,
    DrawShader,
    DrawShape,
    DrawText,
    DrawVideo,
    MediaState,
    Page,
)
from vukery.mc.video import VideoBook
from vukery.media import protocol
from vukery.media.fonts import DEFAULT

log = get_logger("mc")
FRAME_SECONDS = 1 / 60
# a text's outline: copies of it in the outline's color, this many around it
OUTLINE_STEPS = 16
# on every display as the machine starts, until it's ready (and in vuk me, until the engine answers)
WAITING = "brace for vukery…"
WAITING_AT_LEAST = 1.0          # seconds, so it can be read
WAITING_AT_MOST = 30.0          # for sounds and pictures to load: then the rest load as they play
# above it, vukery's logo: "vuk" and a blinking cursor (vukery-os boots to the same screen)
LOGO = "vuk"
LOGO_FONT = Path(__file__).parent / "fonts" / "vuk-logo.ttf"   # JetBrains Mono Bold, "vuk" only
LOGO_FAMILY = "vukery logo"
LOGO_COLOR = (244, 241, 234)
CURSOR_COLOR = (182, 243, 92)
WAITING_COLOR = (212, 209, 202)
BLINK_SECONDS = 1.1             # the cursor's on for the first half


def _rgb(color: str) -> tuple[int, int, int]:
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def _alpha(opacity: float) -> int:
    return max(0, min(255, round(opacity * 255)))


class FontBook:
    """What pyglet draws a text with: a font name turned into a face it has (pyglet's default, with
    no family, if none).

    A name is a machine's own font (``assets/fonts/``, added to pyglet the first time it's
    used, and drawn with the weight and slant its file has) or a system font. One that's neither
    falls back to ``media: font:``, then the default, with one warning per name; ``"default"`` is
    pyglet's default. ``add_file`` and ``have_font`` are pyglet's, unless given (in specs).
    """

    def __init__(self, add_file: Callable[[str], Any] | None = None,
                 have_font: Callable[[str], bool] | None = None) -> None:
        if add_file is None or have_font is None:
            import pyglet.font

            add_file, have_font = _add_font_file, pyglet.font.have_font
        self._add_file, self._have_font = add_file, have_font
        self._faces: dict[str, Face] = {}

    def face(self, state: MediaState, name: str | None) -> Face:
        if name is None or (name == DEFAULT and name not in state.fonts):
            return Face()
        if name not in self._faces:
            self._faces[name] = self._find(state, name)
        return self._faces[name]

    def _find(self, state: MediaState, name: str) -> Face:
        own = state.fonts.get(name)
        if own is not None and self._added(name, own):
            return _own_face(own)
        if own is None and self._have_font(name):
            return Face(name)
        if own is None:
            log.warning(
                "Font %r isn't in assets/fonts/ or on this computer (vuk what fonts lists them)",
                name,
            )
        return self.face(state, state.font) if state.font and state.font != name else Face()

    def _added(self, name: str, own: dict[str, Any]) -> bool:
        """A machine's own font, added to pyglet: False if it didn't load."""
        try:
            self._add_file(str(own["file"]))
        except Exception as e:  # noqa: BLE001  pyglet's errors differ by platform
            log.warning("Font %r (%s) didn't load: %s", name, own["file"], e)
            return False
        return True


def _own_face(own: dict[str, Any]) -> Face:
    """A machine's own font as its file has it (an engine from before 0.4.23 sent no weight)."""
    return Face(
        str(own["family"]),
        str(own.get("weight", "normal")),
        bool(own.get("is_italic", False)),
    )


def _add_font_file(file: str) -> None:
    import pyglet.font

    # opened here, so it's closed after: pyglet leaves a file it opens itself open
    with open(file, "rb") as opened:
        pyglet.font.add_file(opened)


def _load_picture(file: str) -> Any:
    import pyglet.image  # not before there's a picture: on Linux, this needs a screen

    # opened here, so it's closed after: pyglet leaves a file it opens itself open
    with open(file, "rb") as opened:
        return pyglet.image.load(str(file), file=opened)


class ImageBook:
    """The pictures pyglet draws, loaded the first time each one's shown. ``load`` is pyglet's
    image loader unless given (in specs). An image that won't load is skipped, with one warning.
    The videos playing are here too (``videos``), the shaders (``shaders``) and shapes
    (``shapes``), and what's drawn from frame to frame (``paint``)."""

    def __init__(self, load: Callable[[str], Any] | None = None) -> None:
        self._load = load or _load_picture
        self._loaded: dict[str, Any] = {}
        self.paint = Paint()
        self.videos = VideoBook(forget=self.paint.forget)
        self.shaders = ShaderBook()
        self.shapes = ShapeBook()

    def image(self, state: MediaState, name: str) -> Any:
        if name not in self._loaded:
            self._loaded[name] = self._find(state, name)
        return self._loaded[name]

    def load_next(self, state: MediaState) -> bool:
        """Load one more of the machine's pictures (not ``vuk me``'s artwork, unless it's shown).
        False once they all are."""
        name = next(
            (
                name
                for name, known in state.images.items()
                if name not in self._loaded and not known.get("is_artwork")
            ),
            None,
        )
        if name is None:
            return False
        picture = self.image(state, name)
        if hasattr(picture, "get_texture"):
            picture.get_texture()        # onto the graphics card too
        return True

    def _find(self, state: MediaState, name: str) -> Any:
        known = state.images.get(name)
        if known is None:
            log.warning("Image %r isn't in assets/images/", name)
            return None
        return self._picture(name, known)

    def _picture(self, name: str, known: dict[str, Any]) -> Any:
        try:
            picture = self._load(str(known["file"]))
        except Exception as e:  # noqa: BLE001  pyglet's decoders raise their own errors
            log.warning("Image %r (%s) didn't load: %s", name, known["file"], e)
            return None
        # placed by its center
        picture.anchor_x, picture.anchor_y = picture.width // 2, picture.height // 2
        return picture


class Boot:
    """The machine starting: every display says "brace for vukery…" until the engine has answered
    and its sounds and pictures are loaded, so nothing's late in the first game. Then it tells the
    engine (``tell``), which starts attract once every display has: music and picture together.

    It's for the start only. Later, an engine that went away brings it back until it answers."""

    at_least = WAITING_AT_LEAST

    def __init__(
        self,
        state: MediaState,
        images: ImageBook,
        audio: Any = None,
        tell: Callable[[dict[str, Any]], None] = lambda _message: None,
    ) -> None:
        self.state, self.images, self.audio, self.tell = state, images, audio, tell
        self._told = False
        self._started = state.now()
        self._loaded = False

    def waiting(self) -> bool:
        """Load a little more, and say whether to keep waiting."""
        if not self.state.connected:
            self._told = False           # the next engine to answer hasn't heard
            return True
        if self._loaded:
            return self._waiting_for_the_others()

        self._loaded = self._has_loaded()
        return not self._loaded or self._waiting_for_the_others()

    def _has_loaded(self) -> bool:
        """Load a little more: done once it's all loaded, or it's waited long enough."""
        pictures = self.images.load_next(self.state)
        self.images.videos.prepare(self.state)
        videos = self.images.videos.is_loading
        sounds = self.audio is not None and self.audio.is_loading

        waited = self.state.now() - self._started
        loaded = waited >= self.at_least and not (pictures or videos or sounds)
        if waited >= WAITING_AT_MOST and not loaded:
            log.warning("Still loading sounds, pictures and videos after %d s: carrying on", waited)
            return True
        return loaded

    def _waiting_for_the_others(self) -> bool:
        if not self._told:
            self._told = True
            self.tell({"type": "loaded"})
        return not self.state.started


def pixel_ratio(window: Any) -> float:
    """Framebuffer pixels per window unit. pyglet may already give window sizes in framebuffer
    pixels on a HiDPI screen (then this is 1.0, whatever ``get_pixel_ratio()`` says)."""
    return window.get_framebuffer_size()[0] / window.width if window.width else 1.0


@dataclass(frozen=True)
class Brushes:
    """What a scene is drawn with: the fonts and pictures kept from frame to frame, framebuffer
    pixels per window unit (``pixel_ratio(window)``, since clipping works in those), and whether
    the machine's still starting (then that's what's drawn)."""

    fonts: FontBook
    images: ImageBook
    pixel_ratio: float = 1.0
    is_waiting: bool = False


def draw_scene(state: MediaState, display: str, box: Box, brushes: Brushes) -> None:
    """Draw ``display``'s scene into a box, in window units: nested scenes' backgrounds and
    every text, with entrances, exits, moves and blinks where they are now.

    Nothing is drawn outside the box, as on a real display: an actor moving off the edge is cut
    off there. The display windows use the whole window; the vuk me dashboard draws into a pane
    per display."""
    from pyglet import gl

    gl.glEnable(gl.GL_SCISSOR_TEST)
    _clip(box, brushes.pixel_ratio)
    try:
        if brushes.is_waiting or not state.connected:
            _draw_waiting(box)
        else:
            _Painter(state, display, brushes).draw(box)
    finally:
        gl.glDisable(gl.GL_SCISSOR_TEST)


def _clip(box: Box, pixel_ratio: float) -> None:
    """Draw only inside a box, given in window units. Boxes that touch leave no gap."""
    from pyglet import gl

    left, right = round(box.x * pixel_ratio), round((box.x + box.width) * pixel_ratio)
    bottom, top = round(box.y * pixel_ratio), round((box.y + box.height) * pixel_ratio)
    gl.glScissor(left, bottom, max(right - left, 0), max(top - bottom, 0))


class _Painter:
    """One display's pages, drawn: what its state says, with the brushes it has."""

    def __init__(self, state: MediaState, display: str, brushes: Brushes) -> None:
        self.state, self.display, self.brushes = state, display, brushes
        self.paint = brushes.images.paint

    def draw(self, box: Box) -> None:
        self.brushes.images.videos.tidy(self.state)
        self.paint.start(self.display)
        self.brushes.images.shaders.start(self.display, self.brushes.pixel_ratio)
        self.brushes.images.shapes.start(self.display)
        for page in self.state.pages(self.display):
            self._page_in(page, box)

    def _page_in(self, page: Page, box: Box) -> None:
        """A page where it is now: the part of it on the display, so nothing in it spills onto
        another page."""
        left, bottom = box.x + page.dx * box.width, box.y + page.dy * box.height
        visible_left, visible_bottom = max(left, box.x), max(bottom, box.y)
        visible = Box(
            visible_left,
            visible_bottom,
            min(left, box.x) + box.width - visible_left,
            min(bottom, box.y) + box.height - visible_bottom,
        )
        _clip(visible, self.brushes.pixel_ratio)
        self._page(page, replace(box, x=left, y=bottom))

    def _page(self, page: Page, box: Box) -> None:
        if page.background is not None:
            self.paint.rectangle(box, (*_rgb(page.background), 255))
        for item in page.draws:
            self._item(item, box)

    def _item(self, item: Draw, box: Box) -> None:
        match item:
            case DrawRect():
                self._rectangle(item, box)
            case DrawImage() | DrawVideo():
                self._picture(item, box)
            case DrawText():
                self._text(item, box)
            case DrawShader() | DrawShape():
                self._drawn(item, box)

    def _drawn(self, item: DrawShader | DrawShape, box: Box) -> None:
        """What the graphics card draws itself: a shader, or a shape."""
        images = self.brushes.images
        if isinstance(item, DrawShape):
            images.shapes.draw(item, box)
            return

        picture = None if item.picture is None else images.image(self.state, item.picture)
        images.shaders.draw(self.state.shaders, item, _placed(item, box), picture)

    def _rectangle(self, item: DrawRect, box: Box) -> None:
        color = (*_rgb(item.color), _alpha(item.opacity))
        self.paint.rectangle(_placed(item, box), color, item.radius * box.height, item.corners)

    def _picture(self, item: DrawImage | DrawVideo, box: Box) -> None:
        if isinstance(item, DrawImage):
            picture = self.brushes.images.image(self.state, item.image)
            # pyglet turns clockwise
            look = Look(_alpha(item.opacity), -item.angle, item.part, _rgb(item.tint))
        else:
            picture = self.brushes.images.videos.picture(self.state, self.display, item)
            look = Look(_alpha(item.opacity))
        if picture is not None:
            self.paint.picture(picture, _placed(item, box), look)

    def _text(self, item: DrawText, box: Box) -> None:
        """A text, over its outline (the text in its outline's color, all the way around it), over
        its shadow (the text in its shadow's color, down and to the right)."""
        x, y = box.x + item.x * box.width, box.y + item.y * box.height
        reach, drop = item.outline * box.height, item.shadow * box.height
        outline = Lettering(
            max(int(item.size * box.height * 0.75), 1),
            self.brushes.fonts.face(self.state, item.font),
            item.anchor,
            (*_rgb(item.outline_color), _alpha(item.opacity)),
        )
        if drop:            # pyglet's y goes up
            shadow = replace(outline, color=(*_rgb(item.shadow_color), _alpha(item.opacity)))
            self.paint.text(item.text, int(x + drop), int(y - drop), shadow)
        self._outline(item.text, (x, y), reach, outline)
        color = (*_rgb(item.color), _alpha(item.opacity))
        self.paint.text(item.text, int(x), int(y), replace(outline, color=color))

    def _outline(self, text: str, at: tuple[float, float], reach: float, look: Lettering) -> None:
        """The text, ``reach`` away from where it goes, all the way around it."""
        x, y = at
        for step in range(OUTLINE_STEPS if reach else 0):
            turn = 2 * math.pi * step / OUTLINE_STEPS
            around = int(x + reach * math.cos(turn)), int(y + reach * math.sin(turn))
            self.paint.text(text, *around, look)


def _placed(item: DrawRect | DrawImage | DrawVideo | DrawShader, box: Box) -> Box:
    """Where an item goes in the box: its place and size are fractions of the box's."""
    return Box(
        box.x + item.x * box.width,
        box.y + item.y * box.height,
        item.width * box.width,
        item.height * box.height,
    )


@dataclass(frozen=True)
class WaitingLayout:
    """Where the waiting screen's parts go, in window units: the logo's baseline sits in the
    middle, with the cursor on it after "vuk" and the words under it."""

    logo_size: float          # pixels
    logo_x: float             # its left edge
    baseline: float
    cursor_x: float
    cursor_width: float
    cursor_height: float
    words_size: float         # pixels
    words_top: float
    center_x: float


def waiting_layout(box: Box, logo_width: float | None = None) -> WaitingLayout:
    """``logo_width``: how wide pyglet draws "vuk" (by default, a monospaced 0.6 of its size a
    letter). Sized by the height, and smaller on a narrow display so the logo fits."""
    logo_size = min(box.height * 0.18, box.width * 0.16)
    logo_width = logo_width if logo_width is not None else len(LOGO) * logo_size * 0.6
    gap, cursor_width = logo_size * 0.1, logo_size * 0.56
    center_x, baseline = box.x + box.width / 2, box.y + box.height / 2
    logo_x = center_x - (logo_width + gap + cursor_width) / 2

    return WaitingLayout(
        logo_size=logo_size,
        logo_x=logo_x,
        baseline=baseline,
        cursor_x=logo_x + logo_width + gap,
        cursor_width=cursor_width,
        cursor_height=logo_size * 0.13,
        words_size=max(box.height * 0.05, 10),
        words_top=baseline - box.height * 0.08,
        center_x=center_x,
    )


def is_cursor_on(now: float) -> bool:
    """The cursor blinks: on for the first half of every ``BLINK_SECONDS``."""
    return now % BLINK_SECONDS < BLINK_SECONDS / 2


@cache
def _waiting_screen(context: Any, box: Box) -> tuple[Any, ...]:
    """The background, logo, cursor and words for a box, made once (a label takes ms to make).
    In the plain font: it's every machine's, and the game's hasn't loaded yet. Made again for
    another GL ``context``: a window opened later can't draw with a closed one's shaders."""
    import pyglet

    _add_font_file(str(LOGO_FONT))
    background = pyglet.shapes.Rectangle(box.x, box.y, box.width, box.height, color=(0, 0, 0))
    logo = pyglet.text.Label(
        LOGO,
        font_name=LOGO_FAMILY,
        font_size=waiting_layout(box).logo_size,
        weight="bold",
        dpi=72,                           # so font sizes are pixels
        color=(*LOGO_COLOR, 255),
        anchor_y="baseline",
    )
    layout = waiting_layout(box, logo.content_width)
    logo.position = (layout.logo_x, layout.baseline, 0)
    return background, logo, *_cursor_and_words(layout)


def _cursor_and_words(layout: WaitingLayout) -> tuple[Any, Any]:
    import pyglet

    cursor = pyglet.shapes.Rectangle(
        layout.cursor_x,
        layout.baseline,
        layout.cursor_width,
        layout.cursor_height,
        color=CURSOR_COLOR,
    )
    words = pyglet.text.Label(
        WAITING,
        font_size=layout.words_size,
        dpi=72,
        color=(*WAITING_COLOR, 255),
        x=int(layout.center_x),
        y=int(layout.words_top),
        anchor_x="center",
        anchor_y="top",
    )
    return cursor, words


def _draw_waiting(box: Box) -> None:
    from pyglet import gl

    background, logo, cursor, words = _waiting_screen(gl.current_context, box)

    background.draw()
    logo.draw()
    if is_cursor_on(time.monotonic()):
        cursor.draw()
    words.draw()


def draw(window: Any, state: MediaState, display: str, brushes: Brushes) -> None:
    """Draw ``display``'s scene filling ``window``: stretched on a monitor of another shape, or,
    ``is_letterboxed``, as big as it fits keeping its shape (its ``width`` and ``height``),
    centered, with black bars.

    pyglet's own resize handling sets the viewport and projection (including on
    HiDPI screens), as long as the window's events are dispatched before drawing.
    """
    window.switch_to()
    window.clear()
    size = state.displays.get(display, {})
    box = Box(0, 0, window.width, window.height)
    if size.get("is_letterboxed"):
        box = box.fitted(
            float(size.get("width", window.width)),
            float(size.get("height", window.height)),
        )
    draw_scene(state, display, box, replace(brushes, pixel_ratio=pixel_ratio(window)))


def screenshot(window: Any, folder: str, name: str) -> str:
    """The window, as it's just been drawn, saved as ``<folder>/<name>.png``: its path."""
    import pyglet

    path = Path(folder) / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    window.switch_to()
    with path.open("wb") as file:                 # pyglet leaves a file it opens open
        pyglet.image.get_buffer_manager().get_color_buffer().save(str(path), file=file)
    return str(path)


@dataclass
class Wire:
    """How a media controller or dashboard talks to the engine: the ``displays`` it draws,
    whether it plays the machine's sound, and whether it's a dashboard. ``watch``: a dashboard
    watching a machine (``vuk me --from``), through a tunnel to its port, finding the machine's
    asset files in this copy of the game; it sends nothing. ``on_sound`` runs as each sound
    message arrives, so a sound starts then, not at the next frame. ``writer`` is the open
    connection while there is one."""

    displays: list[str]
    is_audio: bool = False
    is_dashboard: bool = False
    watch: Path | None = None
    on_sound: Callable[[], None] | None = None
    writer: asyncio.StreamWriter | None = None

    def tell(self, message: dict[str, Any]) -> None:
        """Send the engine a message, while it's connected (the dashboard's switch changes)."""
        if self.writer is not None:
            self.writer.write(protocol.encode(message))

    def hello(self) -> dict[str, Any]:
        hello: dict[str, Any] = {
            "type": "hello",
            "version": protocol.VERSION,
            "displays": self.displays,
            "audio": self.is_audio,
        }
        if self.is_dashboard:
            hello["dashboard"] = True
        if self.watch is not None:
            hello["watch"] = True
        return hello

    def attach(self, writer: asyncio.StreamWriter) -> None:
        """Say hello on a new connection, and send through it (unless only watching)."""
        writer.write(protocol.encode(self.hello()))
        if self.watch is None:
            self.writer = writer


async def connect(state: MediaState, port: int, wire: Wire) -> None:
    """Stay connected to the engine, reconnecting if it restarts."""
    while not state.engine_stopped:
        opened = await _open(port)
        if opened is None:
            continue
        log.info("Connected to the engine on port %s", port)
        await _talk(state, *opened, wire)


async def _open(port: int) -> tuple[asyncio.StreamReader, asyncio.StreamWriter] | None:
    """A connection to the engine, or None after a moment, if it isn't up yet."""
    try:
        return await asyncio.open_connection("127.0.0.1", port, limit=protocol.LINE_LIMIT)
    except OSError:
        await asyncio.sleep(0.5)
        return None


async def _talk(
    state: MediaState,
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    wire: Wire,
) -> None:
    wire.attach(writer)
    try:
        await _hear(state, reader, wire)
    except (ConnectionError, ValueError) as e:
        log.error("Lost the engine: %s", e)
        await asyncio.sleep(0.5)   # then connect again
    finally:
        # closed here too when the window closes first, and cancels this
        _hang_up(state, writer, wire)
    log.info("Disconnected from the engine")


async def _hear(state: MediaState, reader: asyncio.StreamReader, wire: Wire) -> None:
    machine_dir: str | None = None
    while line := await reader.readline():
        message = protocol.decode(line)
        if wire.watch is not None:
            machine_dir = message.get("game_dir", machine_dir)
            message = relocated(message, machine_dir, wire.watch)
        state.apply(message)
        if wire.on_sound is not None and message.get("type") == "sound":
            wire.on_sound()


def _hang_up(state: MediaState, writer: asyncio.StreamWriter, wire: Wire) -> None:
    state.connected = False
    wire.writer = None
    writer.close()


@dataclass(frozen=True)
class Opening:
    """Which windows ``run`` opens: every display's, or ``only`` one's; full screen, or at their
    configured size (``is_windowed``, ``--windowed``); and whether this process plays the
    machine's sounds too (``is_audio``: ``vuk us`` picks one). With no displays, it only plays
    sound."""

    only: str | None = None
    is_windowed: bool = False
    is_audio: bool = False


def run(port: int, display_configs: dict[str, dict[str, Any]], opening: Opening = Opening()) -> int:
    """Open a full-screen window for each display (or just one) and draw until the engine
    stops."""
    import pyglet  # imported here so nothing else needs pyglet

    names = [opening.only] if opening.only else list(display_configs)
    screens = pyglet.display.get_display().get_screens()
    windows = {
        name: _window(name, display_configs, screens, opening.is_windowed) for name in names
    }
    try:
        asyncio.run(_Running(port, windows, opening.is_audio).main())
    except KeyboardInterrupt:
        pass
    return 0


def _window(
    name: str,
    display_configs: dict[str, dict[str, Any]],
    screens: list[Any],
    is_windowed: bool,
) -> Any:
    import pyglet

    size = display_configs[name]
    if is_windowed:
        width, height = int(size.get("width", 800)), int(size.get("height", 480))
        return pyglet.window.Window(width, height, caption=f"vukery: {name}")

    window = _on_screen(name, size, _screen(name, display_configs, screens))
    window.set_mouse_visible(False)     # a machine's displays have no mouse cursor
    return window


def _on_screen(name: str, size: dict[str, Any], screen: Any) -> Any:
    """The display's window on its monitor: full screen, or where its ``at`` says."""
    import pyglet

    placed = placing(size, screen)
    window = pyglet.window.Window(screen=screen, caption=f"vukery: {name}", **placed.window)
    if placed.location is not None:
        window.set_location(*placed.location)
    return window


def _screen(name: str, display_configs: dict[str, dict[str, Any]], screens: list[Any]) -> Any:
    """The display's monitor: its ``screen``, or the next one, in config order."""
    index = int(display_configs[name].get("screen", list(display_configs).index(name)))
    return screens[min(index, len(screens) - 1)]


@dataclass(frozen=True)
class Placed:
    """How a display's window opens: pyglet's settings, and where it goes, if not full screen."""

    window: dict[str, Any]
    location: tuple[int, int] | None = None


def placing(size: dict[str, Any], screen: Any) -> Placed:
    """Full screen; or, with ``at``, a borderless window of the display's size at that place on
    its screen (two displays on one monitor)."""
    at = size.get("at")
    if at is None:
        return Placed({"fullscreen": True})

    width, height = int(size.get("width", 800)), int(size.get("height", 480))
    window = {"width": width, "height": height, "style": "borderless"}
    return Placed(window, (int(screen.x) + int(at[0]), int(screen.y) + int(at[1])))


def _biggest(windows: dict[str, Any]) -> tuple[int, int] | None:
    """The biggest window's size, in framebuffer pixels: videos are never read bigger."""
    if not windows:
        return None
    sizes = [window.get_framebuffer_size() for window in windows.values()]
    return max(w for w, _ in sizes), max(h for _, h in sizes)


class _Running:
    """A media controller's windows, drawn each frame until the engine stops, and its sound."""

    def __init__(self, port: int, windows: dict[str, Any], is_audio: bool) -> None:
        from vukery.mc.audio import Audio

        self.port, self.windows = port, windows
        self.state = MediaState(audio=is_audio)
        self.brushes = Brushes(FontBook(), ImageBook())
        self.wire = Wire(list(windows), is_audio)
        self.sound = Audio(self.state, self.wire.tell) if is_audio else None
        self.wire.on_sound = None if self.sound is None else self.sound.frame
        self.boot = Boot(self.state, self.brushes.images, self.sound, self.wire.tell)
        self.brushes.images.videos.most = _biggest(windows)

    async def main(self) -> None:
        connection = asyncio.create_task(connect(self.state, self.port, self.wire))
        try:
            await self._frames()
        finally:
            connection.cancel()
            self.brushes.images.videos.close()
            for window in self.windows.values():
                window.close()

    async def _frames(self) -> None:
        import pyglet

        while not self.state.engine_stopped and all(not w.has_exit for w in self.windows.values()):
            pyglet.clock.tick()
            if self.sound is not None:
                self.sound.frame()
            self._draw(self.boot.waiting())
            await asyncio.sleep(FRAME_SECONDS)

    def _draw(self, waiting: bool) -> None:
        brushes = replace(self.brushes, is_waiting=waiting)
        folder, self.state.screenshot_folder = self.state.screenshot_folder, None

        windows = self.windows.items()
        taken = [self._drawn(name, window, brushes, folder) for name, window in windows]
        if folder is not None:
            self.wire.tell({"type": "screenshots", "paths": [path for path in taken if path]})

    def _drawn(self, name: str, window: Any, brushes: Brushes, folder: str | None) -> str | None:
        """A window drawn, and its screenshot's path, if the engine asked for one."""
        window.dispatch_events()
        draw(window, self.state, name, brushes)
        taken = None if folder is None else screenshot(window, folder, name)
        window.flip()
        return taken


if __name__ == "__main__":
    sys.exit(run(protocol.DEFAULT_PORT, {"main": {"width": 800, "height": 480}}))


def relocated(message: Any, machine_dir: str | None, game_dir: Path) -> Any:
    """``message`` with the machine's game folder in its file names swapped for ``game_dir``:
    ``/home/vukery/game/assets/images/car.png`` is ``assets/images/car.png`` here."""
    if machine_dir is None:
        return message

    return _moved(message, machine_dir.rstrip("/") + "/", game_dir)


def _moved(message: Any, prefix: str, game_dir: Path) -> Any:
    match message:
        case str() if message.startswith(prefix):
            return str(game_dir / message.removeprefix(prefix))
        case dict():
            items = cast(dict[str, Any], message).items()
            return {key: _moved(value, prefix, game_dir) for key, value in items}
        case list():
            return [_moved(value, prefix, game_dir) for value in cast(list[Any], message)]
        case _:
            return message
