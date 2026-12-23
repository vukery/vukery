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
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, cast

from vukery.core.log import get_logger
from vukery.mc.paint import Paint
from vukery.mc.state import DrawImage, DrawRect, DrawText, DrawVideo, MediaState, Page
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
    """What pyglet draws a text with: a font name turned into a family it has, or None (pyglet's
    default).

    A name is a machine's own font (``assets/fonts/``, added to pyglet the first time it's
    used) or a system font. One that's neither falls back to ``media: font:``, then the
    default, with one warning per name; ``"default"`` is pyglet's default. ``add_file`` and
    ``have_font`` are pyglet's, unless given (in specs).
    """

    def __init__(self, add_file: Callable[[str], Any] | None = None,
                 have_font: Callable[[str], bool] | None = None) -> None:
        if add_file is None or have_font is None:
            import pyglet.font

            add_file, have_font = _add_font_file, pyglet.font.have_font
        self._add_file, self._have_font = add_file, have_font
        self._families: dict[str, str | None] = {}

    def family(self, state: MediaState, name: str | None) -> str | None:
        if name is None or (name == DEFAULT and name not in state.fonts):
            return None
        if name not in self._families:
            self._families[name] = self._find(state, name)
        return self._families[name]

    def _find(self, state: MediaState, name: str) -> str | None:
        own = state.fonts.get(name)
        if own is not None:
            try:
                self._add_file(str(own["file"]))
            except Exception as e:  # noqa: BLE001  pyglet's errors differ by platform
                log.warning("Font %r (%s) didn't load: %s", name, own["file"], e)
            else:
                return str(own["family"])
        elif self._have_font(name):
            return name
        else:
            log.warning(
                "Font %r isn't in assets/fonts/ or on this computer (vuk what fonts lists them)",
                name,
            )
        return self.family(state, state.font) if state.font and state.font != name else None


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
    The videos playing are here too (``videos``), and what's drawn from frame to frame
    (``paint``)."""

    def __init__(self, load: Callable[[str], Any] | None = None) -> None:
        self._load = load or _load_picture
        self._loaded: dict[str, Any] = {}
        self.paint = Paint()
        self.videos = VideoBook(forget=self.paint.forget)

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

    def __init__(
        self,
        state: MediaState,
        images: ImageBook,
        audio: Any = None,
        tell: Callable[[dict[str, Any]], None] = lambda _message: None,
        at_least: float = WAITING_AT_LEAST,
    ) -> None:
        self.state, self.images, self.audio, self.tell = state, images, audio, tell
        self._at_least = at_least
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

        pictures = self.images.load_next(self.state)
        self.images.videos.prepare(self.state)
        videos = self.images.videos.is_loading
        sounds = self.audio is not None and self.audio.is_loading

        waited = self.state.now() - self._started
        self._loaded = waited >= self._at_least and not (pictures or videos or sounds)
        if waited >= WAITING_AT_MOST and not self._loaded:
            log.warning("Still loading sounds, pictures and videos after %d s: carrying on", waited)
            self._loaded = True
        return not self._loaded or self._waiting_for_the_others()

    def _waiting_for_the_others(self) -> bool:
        if not self._told:
            self._told = True
            self.tell({"type": "loaded"})
        return not self.state.started


def pixel_ratio(window: Any) -> float:
    """Framebuffer pixels per window unit. pyglet may already give window sizes in framebuffer
    pixels on a HiDPI screen (then this is 1.0, whatever ``get_pixel_ratio()`` says)."""
    return window.get_framebuffer_size()[0] / window.width if window.width else 1.0


def draw_scene(
    state: MediaState,
    display: str,
    x: float,
    y: float,
    width: float,
    height: float,
    pixel_ratio: float = 1.0,
    fonts: FontBook | None = None,
    images: ImageBook | None = None,
    waiting: bool = False,
) -> None:
    """Draw ``display``'s scene into a rect, in window units: nested scenes' backgrounds and
    every text, with entrances, exits, moves and blinks where they are now.

    Nothing is drawn outside the rect, as on a real display: an actor moving off the edge is cut
    off there. ``pixel_ratio`` is framebuffer pixels per window unit (``pixel_ratio(window)``),
    since clipping works in framebuffer pixels. The display windows use the whole window; the vuk
    me dashboard draws into a pane per display. ``fonts`` and ``images`` keep the fonts and
    pictures they found between frames. ``waiting``: the machine's still starting, so say that."""
    from pyglet import gl

    fonts, images = fonts or FontBook(), images or ImageBook()
    gl.glEnable(gl.GL_SCISSOR_TEST)
    _clip(x, y, width, height, pixel_ratio)
    try:
        if waiting or not state.connected:
            _draw_waiting(x, y, width, height)
            return
        images.videos.tidy(state)
        images.paint.start(display)
        for page in state.pages(display):
            left, bottom = x + page.dx * width, y + page.dy * height
            # the part of the page that's on the display: nothing in it spills onto another page
            visible_left, visible_bottom = max(left, x), max(bottom, y)
            _clip(
                visible_left,
                visible_bottom,
                min(left, x) + width - visible_left,
                min(bottom, y) + height - visible_bottom,
                pixel_ratio,
            )
            _draw_page(
                state,
                display,
                page,
                left,
                bottom,
                width,
                height,
                fonts,
                images,
            )
    finally:
        gl.glDisable(gl.GL_SCISSOR_TEST)


def _clip(x: float, y: float, width: float, height: float, pixel_ratio: float) -> None:
    """Draw only inside a rect, given in window units. Rects that touch leave no gap."""
    from pyglet import gl

    left, right = round(x * pixel_ratio), round((x + width) * pixel_ratio)
    bottom, top = round(y * pixel_ratio), round((y + height) * pixel_ratio)
    gl.glScissor(left, bottom, max(right - left, 0), max(top - bottom, 0))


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


def waiting_layout(
    x: float,
    y: float,
    width: float,
    height: float,
    logo_width: float | None = None,
) -> WaitingLayout:
    """``logo_width``: how wide pyglet draws "vuk" (by default, a monospaced 0.6 of its size a
    letter). Sized by the height, and smaller on a narrow display so the logo fits."""
    logo_size = min(height * 0.18, width * 0.16)
    logo_width = logo_width if logo_width is not None else len(LOGO) * logo_size * 0.6
    gap, cursor_width = logo_size * 0.1, logo_size * 0.56
    center_x, baseline = x + width / 2, y + height / 2
    logo_x = center_x - (logo_width + gap + cursor_width) / 2

    return WaitingLayout(
        logo_size=logo_size,
        logo_x=logo_x,
        baseline=baseline,
        cursor_x=logo_x + logo_width + gap,
        cursor_width=cursor_width,
        cursor_height=logo_size * 0.13,
        words_size=max(height * 0.05, 10),
        words_top=baseline - height * 0.08,
        center_x=center_x,
    )


def is_cursor_on(now: float) -> bool:
    """The cursor blinks: on for the first half of every ``BLINK_SECONDS``."""
    return now % BLINK_SECONDS < BLINK_SECONDS / 2


@cache
def _waiting_screen(
    context: Any,
    x: float,
    y: float,
    width: float,
    height: float,
) -> tuple[Any, ...]:
    """The background, logo, cursor and words for a rect, made once (a label takes ms to make).
    In the plain font: it's every machine's, and the game's hasn't loaded yet. Made again for
    another GL ``context``: a window opened later can't draw with a closed one's shaders."""
    import pyglet

    _add_font_file(str(LOGO_FONT))
    background = pyglet.shapes.Rectangle(x, y, width, height, color=(0, 0, 0))
    size = waiting_layout(x, y, width, height).logo_size
    logo = pyglet.text.Label(
        LOGO,
        font_name=LOGO_FAMILY,
        font_size=size,
        weight="bold",
        dpi=72,                           # so font sizes are pixels
        color=(*LOGO_COLOR, 255),
        anchor_y="baseline",
    )
    layout = waiting_layout(x, y, width, height, logo.content_width)
    logo.position = (layout.logo_x, layout.baseline, 0)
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

    return background, logo, cursor, words


def _draw_waiting(x: float, y: float, width: float, height: float) -> None:
    from pyglet import gl

    background, logo, cursor, words = _waiting_screen(gl.current_context, x, y, width, height)

    background.draw()
    logo.draw()
    if is_cursor_on(time.monotonic()):
        cursor.draw()
    words.draw()


def _draw_page(
    state: MediaState,
    display: str,
    page: Page,
    x: float,
    y: float,
    width: float,
    height: float,
    fonts: FontBook,
    images: ImageBook,
) -> None:
    paint = images.paint
    if page.background is not None:
        paint.rectangle(x, y, width, height, (*_rgb(page.background), 255))
    for item in page.draws:
        match item:
            case DrawRect():
                paint.rectangle(
                    x + item.x * width,
                    y + item.y * height,
                    item.width * width,
                    item.height * height,
                    (*_rgb(item.color), _alpha(item.opacity)),
                    item.radius * height,
                    item.corners,
                )
            case DrawImage() | DrawVideo():
                if isinstance(item, DrawImage):
                    picture = images.image(state, item.image)
                    rotation = -item.angle             # pyglet's is clockwise
                else:
                    picture = images.videos.picture(state, display, item)
                    rotation = 0.0
                if picture is None:
                    continue
                paint.picture(
                    picture,
                    x + item.x * width,
                    y + item.y * height,
                    item.width * width,
                    item.height * height,
                    _alpha(item.opacity),
                    rotation,
                )
            case DrawText():
                # the outline: the text in its color, all the way around, under it
                reach = item.outline * height
                for step in range(OUTLINE_STEPS if reach else 0):
                    turn = 2 * math.pi * step / OUTLINE_STEPS
                    paint.text(
                        item.text,
                        int(x + item.x * width + reach * math.cos(turn)),
                        int(y + item.y * height + reach * math.sin(turn)),
                        max(int(item.size * height * 0.75), 1),
                        fonts.family(state, item.font),
                        item.anchor,
                        (*_rgb(item.outline_color), _alpha(item.opacity)),
                    )
                paint.text(
                    item.text,
                    int(x + item.x * width),
                    int(y + item.y * height),
                    max(int(item.size * height * 0.75), 1),
                    fonts.family(state, item.font),
                    item.anchor,
                    (*_rgb(item.color), _alpha(item.opacity)),
                )


def draw(
    window: Any,
    state: MediaState,
    display: str,
    fonts: FontBook | None = None,
    images: ImageBook | None = None,
    waiting: bool = False,
) -> None:
    """Draw ``display``'s scene filling ``window``.

    pyglet's own resize handling sets the viewport and projection (including on
    HiDPI screens), as long as the window's events are dispatched before drawing.
    """
    window.switch_to()
    window.clear()
    draw_scene(
        state,
        display,
        0,
        0,
        window.width,
        window.height,
        pixel_ratio(window),
        fonts,
        images,
        waiting,
    )


async def connect(
    state: MediaState,
    port: int,
    displays: list[str],
    audio: bool,
    dashboard: bool = False,
    link: dict[str, Any] | None = None,
    on_sound: Callable[[], None] | None = None,
    watch: Path | None = None,
) -> None:
    """Stay connected to the engine, reconnecting if it restarts.

    ``link["writer"]`` is the open connection while there is one (the dashboard
    sends switch changes through it). ``on_sound`` runs as each sound message
    arrives, so a sound starts then, not at the next frame. ``watch``: a dashboard
    watching a machine (``vuk me --from``), through a tunnel to its port, finding
    the machine's asset files in this copy of the game; it sends nothing.
    """
    while not state.engine_stopped:
        try:
            reader, writer = await asyncio.open_connection(
                "127.0.0.1",
                port,
                limit=protocol.LINE_LIMIT,
            )
        except OSError:
            await asyncio.sleep(0.5)
            continue
        hello: dict[str, Any] = {
            "type": "hello",
            "version": protocol.VERSION,
            "displays": displays,
            "audio": audio,
        }
        if dashboard:
            hello["dashboard"] = True
        if watch is not None:
            hello["watch"] = True
        writer.write(protocol.encode(hello))
        if link is not None and watch is None:
            link["writer"] = writer
        machine_dir: str | None = None
        log.info("Connected to the engine on port %s", port)
        try:
            while line := await reader.readline():
                message = protocol.decode(line)
                if watch is not None:
                    machine_dir = message.get("game_dir", machine_dir)
                    message = relocated(message, machine_dir, watch)
                state.apply(message)
                if on_sound is not None and message.get("type") == "sound":
                    on_sound()
        except (ConnectionError, ValueError) as e:
            log.error("Lost the engine: %s", e)
            await asyncio.sleep(0.5)   # then connect again
        finally:
            # closed here too when the window closes first, and cancels this
            state.connected = False
            if link is not None:
                link.pop("writer", None)
            writer.close()
        log.info("Disconnected from the engine")


def run(
    port: int,
    display_configs: dict[str, dict[str, Any]],
    only: str | None = None,
    windowed: bool = False,
    audio: bool = False,
) -> int:
    """Open a full-screen window for each display (or just ``only``) and draw until the engine
    stops.

    ``windowed`` opens them at their configured size instead (``--windowed``). ``audio``:
    this process plays the machine's sounds too (``vuk us`` picks one); with no displays,
    it only plays sound.
    """
    import pyglet  # imported here so nothing else needs pyglet

    from vukery.mc.audio import Audio

    names = [only] if only else list(display_configs)
    state = MediaState(audio=audio)
    windows: dict[str, Any] = {}
    fonts = FontBook()
    images = ImageBook()
    link: dict[str, Any] = {}

    def tell(message: dict[str, Any]) -> None:
        if (writer := link.get("writer")) is not None:
            writer.write(protocol.encode(message))

    sound = Audio(state, tell) if audio else None
    boot = Boot(state, images, sound, tell)
    screens = pyglet.display.get_display().get_screens()
    for name in names:
        size = display_configs[name]
        if windowed:
            window = pyglet.window.Window(
                int(size.get("width", 800)),
                int(size.get("height", 480)),
                caption=f"vukery: {name}",
            )
        else:
            index = int(size.get("screen", list(display_configs).index(name)))
            window = pyglet.window.Window(
                fullscreen=True,
                screen=screens[min(index, len(screens) - 1)],
                caption=f"vukery: {name}",
            )
            # a machine's displays have no mouse cursor, whatever the desktop
            window.set_mouse_visible(False)
        windows[name] = window
    if windows:
        sizes = [window.get_framebuffer_size() for window in windows.values()]
        images.videos.most = (max(w for w, _ in sizes), max(h for _, h in sizes))

    async def frames() -> None:
        while not state.engine_stopped and all(not w.has_exit for w in windows.values()):
            pyglet.clock.tick()
            if sound is not None:
                sound.frame()
            waiting = boot.waiting()
            for name, window in windows.items():
                window.dispatch_events()
                draw(window, state, name, fonts, images, waiting)
                window.flip()
            await asyncio.sleep(FRAME_SECONDS)

    async def main() -> None:
        connection = asyncio.create_task(
            connect(
                state,
                port,
                names,
                audio=audio,
                link=link,
                on_sound=None if sound is None else sound.frame,
            )
        )
        try:
            await frames()
        finally:
            connection.cancel()
            images.videos.close()
            for window in windows.values():
                window.close()

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(run(protocol.DEFAULT_PORT, {"main": {"width": 800, "height": 480}}))


def relocated(message: Any, machine_dir: str | None, game_dir: Path) -> Any:
    """``message`` with the machine's game folder in its file names swapped for ``game_dir``:
    ``/home/vukery/game/assets/images/car.png`` is ``assets/images/car.png`` here."""
    if machine_dir is None:
        return message

    prefix = machine_dir.rstrip("/") + "/"
    match message:
        case str() if message.startswith(prefix):
            return str(game_dir / message.removeprefix(prefix))
        case dict():
            items = cast(dict[str, Any], message)
            return {key: relocated(value, machine_dir, game_dir) for key, value in items.items()}
        case list():
            values = cast(list[Any], message)
            return [relocated(value, machine_dir, game_dir) for value in values]
        case _:
            return message
