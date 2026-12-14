"""Playing videos: the ``ffmpeg`` command decodes, as it does for sounds, and pyglet draws.

Each showing of a video has an ``ffmpeg`` of its own, which hands over its
pictures at the size they're drawn. A thread reads them a little ahead, so a
slow disk doesn't hold up the displays. Which one to draw goes by the clock:
one that's late is skipped, and the last one stays once the video's over.
"""

import queue
import subprocess
import threading
from collections.abc import Callable
from typing import Any

from vukery.core.log import get_logger
from vukery.mc import decode
from vukery.mc.state import DrawVideo, MediaState

log = get_logger("mc.video")
AHEAD = 12             # pictures read before they're needed
UNUSED_AFTER = 0.5     # seconds without being drawn: its scene has gone


class Pictures:
    """One showing of a video: the picture for each moment of it, as RGB bytes."""

    def __init__(self, file: str, width: int, height: int) -> None:
        self.file, self.width, self.height = file, width, height
        self.rate = 0.0                       # pictures a second, once it's known
        self.number = -1                      # the picture we're on
        self._ready: queue.Queue[bytes] = queue.Queue(AHEAD)
        self._closed = threading.Event()
        self._reader = threading.Thread(target=self._read, name="video", daemon=True)
        self._reader.start()

    def at(self, seconds: float) -> bytes | None:
        """The picture to change to ``seconds`` in, or None to keep the one that's there."""
        latest: bytes | None = None
        while self.number < 0 or self.number < int(seconds * self.rate):
            try:
                latest = self._ready.get_nowait()
            except queue.Empty:
                break                         # not read yet, or it's over
            self.number += 1
        return latest

    def close(self) -> None:
        self._closed.set()

    def _read(self) -> None:
        process: subprocess.Popen[bytes] | None = None
        try:
            self.rate = decode.frame_rate(self.file)
            process = subprocess.Popen(
                decode.picture_arguments(self.file, self.width, self.height),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            assert process.stdout is not None
            length = self.width * self.height * 3
            while not self._closed.is_set():
                picture = process.stdout.read(length)
                if len(picture) < length:
                    return
                self._hand_over(picture)
        except (OSError, decode.SoundDecodeError) as e:
            log.warning("Can't play video %s: %s", self.file, e)
        finally:
            if process is not None:
                process.kill()
                process.wait()
                if process.stdout:
                    process.stdout.close()

    def _hand_over(self, picture: bytes) -> None:
        while not self._closed.is_set():
            try:
                self._ready.put(picture, timeout=0.1)
            except queue.Full:
                continue
            return


class _Showing:
    def __init__(self, pictures: Any) -> None:
        self.pictures = pictures
        self.texture: Any = None
        self.seconds = 0.0
        self.drawn_at = 0.0


def _texture(picture: bytes, width: int, height: int, texture: Any) -> Any:
    """The picture on the graphics card: in ``texture``, if there's one from the last picture."""
    import pyglet

    image = pyglet.image.ImageData(width, height, "RGB", picture, pitch=-width * 3)
    if texture is None:
        texture = pyglet.image.Texture.create(width, height)
        texture.anchor_x, texture.anchor_y = width // 2, height // 2    # placed by its center
    texture.blit_into(image, 0, 0, 0)
    return texture


class VideoBook:
    """The videos on the displays now. ``play`` and ``texture`` are ffmpeg and pyglet, unless given
    (in specs)."""

    def __init__(
        self,
        play: Callable[[str, int, int], Any] = Pictures,
        texture: Callable[[bytes, int, int, Any], Any] = _texture,
        forget: Callable[[Any], None] = lambda _texture: None,
    ) -> None:
        self._play, self._texture, self._forget = play, texture, forget
        self._showing: dict[tuple[str, str], _Showing] = {}

    def picture(
        self,
        state: MediaState,
        display: str,
        item: DrawVideo,
        width: int,
        height: int,
    ) -> Any:
        """The picture of ``item`` to draw now, ``width`` by ``height`` pixels, or None before the
        first one's ready."""
        key = (display, item.video)
        showing = self._showing.get(key)
        if showing is not None and item.seconds < showing.seconds:   # shown again: from the top
            self._let_go(showing)
            showing = None
        if showing is None:
            file = str(state.videos[item.video]["file"])
            showing = self._showing[key] = _Showing(self._play(file, width, height))

        showing.seconds, showing.drawn_at = item.seconds, state.now()
        pictures = showing.pictures
        if (picture := pictures.at(item.seconds)) is not None:
            showing.texture = self._texture(
                picture,
                pictures.width,
                pictures.height,
                showing.texture,
            )
        return showing.texture

    def tidy(self, state: MediaState) -> None:
        """Let go of the videos whose scenes have gone."""
        now = state.now()
        for key, showing in list(self._showing.items()):
            if now - showing.drawn_at > UNUSED_AFTER:
                self._let_go(showing)
                del self._showing[key]

    def close(self) -> None:
        for showing in self._showing.values():
            self._let_go(showing)
        self._showing.clear()

    def _let_go(self, showing: _Showing) -> None:
        showing.pictures.close()
        if showing.texture is not None:
            self._forget(showing.texture)
