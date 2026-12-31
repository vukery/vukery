"""Playing videos: the ``ffmpeg`` command decodes, as it does for sounds, and pyglet draws.

Each showing of a video has an ``ffmpeg`` of its own, and a thread that reads
its pictures a little ahead, so a slow disk doesn't hold up the displays. Which
one to draw goes by the clock: one that's late is skipped, and the last one
stays once the video's over. One that repeats starts again as it ends: its
reader starts the next ``ffmpeg`` while the pictures read ahead are shown.

Starting an ``ffmpeg`` can take seconds on a small computer. So every video's
next showing is opened ahead of time, with its first pictures read: as the
machine loads, then again once a showing is over.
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
        self.will_repeat = False              # start again when it's over (set as it's shown)
        self._ready: queue.Queue[bytes] = queue.Queue(AHEAD)
        self.begun = threading.Event()        # the first one's here (or there won't be any)
        self._shown = threading.Event()       # it's on a display: whether it repeats is known
        self._closed = threading.Event()
        self._reader = threading.Thread(target=self._read, name="video", daemon=True)
        self._reader.start()

    def at(self, seconds: float) -> bytes | None:
        """The picture to change to ``seconds`` in, or None to keep the one that's there."""
        self._shown.set()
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
        try:
            self.rate = decode.frame_rate(self.file)
            read = self._play_through()
            # again, if it repeats: not if it had no pictures, or it would start over and over
            while read and self._will_repeat():
                read = self._play_through()
        except (OSError, decode.SoundDecodeError) as e:
            log.warning("Can't play video %s: %s", self.file, e)
        finally:
            self.begun.set()

    def _will_repeat(self) -> bool:
        """Whether to read it again, once it's on a display: one read ahead of its showing may be
        over before it's known."""
        while not self._closed.is_set() and not self._shown.wait(0.1):
            pass
        return self.will_repeat and not self._closed.is_set()

    def _play_through(self) -> int:
        """The video, once: how many pictures it had."""
        process: subprocess.Popen[bytes] | None = None
        try:
            process = subprocess.Popen(
                decode.picture_arguments(self.file, self.width, self.height),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            return self._pass_on(process)
        finally:
            _kill(process)

    def _pass_on(self, process: subprocess.Popen[bytes]) -> int:
        """Each picture ffmpeg reads, until the video's over or it's closed: how many."""
        assert process.stdout is not None
        length = self.width * self.height * 3
        read = 0
        while not self._closed.is_set():
            picture = process.stdout.read(length)
            if len(picture) < length:
                break
            self._hand_over(picture)
            read += 1
        return read

    def _hand_over(self, picture: bytes) -> None:
        while not self._closed.is_set():
            try:
                self._ready.put(picture, timeout=0.1)
            except queue.Full:
                continue
            self.begun.set()
            return


def _kill(process: subprocess.Popen[bytes] | None) -> None:
    if process is None:
        return
    process.kill()
    process.wait()
    if process.stdout:
        process.stdout.close()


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
    """The videos on the displays now, and the next showing of each, ready to go.

    ``most``: the biggest display, in pixels. Pictures are never read bigger than that; the
    graphics card draws them at their size in the scene. ``play`` and ``texture`` are ffmpeg and
    pyglet, unless given (in specs)."""

    def __init__(
        self,
        play: Callable[[str, int, int], Any] = Pictures,
        texture: Callable[[bytes, int, int, Any], Any] = _texture,
        forget: Callable[[Any], None] = lambda _texture: None,
    ) -> None:
        self._play, self._texture, self._forget = play, texture, forget
        self._showing: dict[tuple[str, str], _Showing] = {}
        self._next: dict[str, Any] = {}       # by video: opened, and waiting to be shown
        self.most: tuple[int, int] | None = None

    def prepare(self, state: MediaState) -> None:
        """Open the next showing of every video that isn't playing."""
        playing = {video for _, video in self._showing}
        for video in state.videos:
            if video not in self._next and video not in playing:
                self._next[video] = self._open(state, video)

    @property
    def is_loading(self) -> bool:
        return any(not pictures.begun.is_set() for pictures in self._next.values())

    def _open(self, state: MediaState, video: str) -> Any:
        known = state.videos[video]
        width, height = int(known["width"]), int(known["height"])
        if self.most is not None:
            scale = min(1.0, self.most[0] / width, self.most[1] / height)
            width, height = max(round(width * scale), 2), max(round(height * scale), 2)
        return self._play(str(known["file"]), width, height)

    def picture(self, state: MediaState, display: str, item: DrawVideo) -> Any:
        """The picture of ``item`` to draw now, or None before the first one's ready."""
        showing = self._showing_of(state, display, item)
        showing.seconds, showing.drawn_at = item.seconds, state.now()
        pictures = showing.pictures
        pictures.will_repeat = item.will_repeat
        if (picture := pictures.at(item.seconds)) is not None:
            showing.texture = self._texture(
                picture,
                pictures.width,
                pictures.height,
                showing.texture,
            )
        return showing.texture

    def _showing_of(self, state: MediaState, display: str, item: DrawVideo) -> _Showing:
        key = (display, item.video)
        showing = self._showing.get(key)
        if showing is not None and item.seconds < showing.seconds:   # shown again: from the top
            self._let_go(showing)
            showing = None
        if showing is None:
            ready = self._next.pop(item.video, None) or self._open(state, item.video)
            showing = self._showing[key] = _Showing(ready)
        return showing

    def tidy(self, state: MediaState) -> None:
        """Let go of the videos whose scenes have gone, and get them ready for next time."""
        now = state.now()
        for key, showing in list(self._showing.items()):
            if now - showing.drawn_at > UNUSED_AFTER:
                self._let_go(showing)
                del self._showing[key]
        self.prepare(state)

    def close(self) -> None:
        for showing in self._showing.values():
            self._let_go(showing)
        self._showing.clear()
        for pictures in self._next.values():
            pictures.close()
        self._next.clear()

    def _let_go(self, showing: _Showing) -> None:
        showing.pictures.close()
        if showing.texture is not None:
            self._forget(showing.texture)
