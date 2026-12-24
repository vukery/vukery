"""Decoding sounds for pyglet: ``.wav`` with pyglet's own decoder, everything else with the
``ffmpeg`` command.

pyglet can decode ``.ogg`` and ``.mp3`` itself, through its FFmpeg binding.
With FFmpeg 8.1 on macOS (pyglet 2.1.19) that binding read the files'
length but returned no audio, so players ran in silence. The ``ffmpeg``
command decodes the same files the same way on every FFmpeg version, so
vukery runs it and hands pyglet plain 16-bit stereo PCM:

- short sounds are decoded once, into memory (``decoded``);
- long ones (music) stream from an ``ffmpeg`` pipe as they play
  (``PipeSource``), so a song doesn't sit in memory or stall a frame. One
  that loops is a single stream that never ends: the next time around has its
  own ``ffmpeg``, open and waiting before this one's done, so there's no gap.
  It can go back to partway in (``loop_start_at``).

Starting an ``ffmpeg`` takes about half a second on a small computer, so a
machine with hundreds of sounds would take minutes to decode them all. What's
decoded, and a long sound's length, is kept (``kept_folder``) for the next
time, until the file changes.
"""

import hashlib
import os
import shutil
import subprocess
import time
from fractions import Fraction
from pathlib import Path
from typing import Any

from vukery.core.errors import VukeryError

CHANNELS, SAMPLE_BITS, SAMPLE_RATE = 2, 16, 44100
BYTES_PER_SECOND = CHANNELS * SAMPLE_BITS // 8 * SAMPLE_RATE
FRAME_RATE = 30.0      # a video's, when ffprobe can't tell
KEPT_FOR_DAYS = 30     # what's kept but hasn't been used for this long is forgotten
KEPT_VERSION = 1       # what's kept is decoded again when how vukery decodes changes


class SoundDecodeError(VukeryError):
    """A sound file couldn't be decoded (no ffmpeg command, or a file it can't read)."""


def will_use_ffmpeg(file: str) -> bool:
    """Whether vukery decodes this file with the ffmpeg command (anything but .wav)."""
    return not file.lower().endswith(".wav")


def ffmpeg_command() -> str:
    command = shutil.which("ffmpeg")
    if command is None:
        raise SoundDecodeError("Sounds other than .wav need the ffmpeg command "
                               "(macOS: brew install ffmpeg; Debian: apt install ffmpeg)")
    return command


def _arguments(file: str, start: float = 0.0, exact: bool = False) -> list[str]:
    """``exact``: from that very sample, by decoding what's before it too. Otherwise ffmpeg jumps
    there, and some files (.ogg) start a few milliseconds off."""
    seek = ["-ss", f"{start:.3f}"] if start > 0 else []
    jump, skip = ([], seek) if exact else (seek, [])
    return [
        ffmpeg_command(),
        "-v",
        "error",
        "-nostdin",
        *jump,
        "-i",
        file,
        *skip,
        "-f",
        "s16le",
        "-acodec",
        "pcm_s16le",
        "-ac",
        str(CHANNELS),
        "-ar",
        str(SAMPLE_RATE),
        "pipe:1",
    ]


def picture_arguments(file: str, width: int, height: int) -> list[str]:
    """Every picture of a video as RGB bytes, at this size."""
    return [
        ffmpeg_command(),
        "-v",
        "error",
        "-nostdin",
        "-i",
        file,
        "-an",
        "-vf",
        f"scale={width}:{height}",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "pipe:1",
    ]


def frame_rate(file: str) -> float:
    """A video's pictures a second, from ffprobe (30 if it can't tell)."""
    probe = shutil.which("ffprobe")
    if probe is None:
        return FRAME_RATE
    result = subprocess.run(
        [probe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
         "-of", "csv=p=0", file],
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        return float(Fraction(result.stdout.strip().rstrip(","))) or FRAME_RATE
    except ValueError, ZeroDivisionError:
        return FRAME_RATE


def decoded(file: str) -> bytes:
    """The whole file as 16-bit stereo PCM at 44.1 kHz: kept from before, if it hasn't changed."""
    kept = _kept(file, "pcm")
    if kept is not None and (data := _read_kept(kept)) is not None:
        return data

    try:
        result = subprocess.run(_arguments(file), capture_output=True, check=True)
    except subprocess.CalledProcessError as e:
        raise SoundDecodeError(
            f"ffmpeg couldn't decode {file}: {e.stderr.decode(errors='replace').strip()}"
        ) from e

    _keep(kept, result.stdout)
    return result.stdout


def duration(file: str) -> float | None:
    """The file's length in seconds, from ffprobe (it comes with ffmpeg), if it can tell: kept
    from before, if it hasn't changed."""
    kept = _kept(file, "seconds")
    if (seconds := _kept_seconds(kept)) is not None:
        return seconds

    seconds = _probe(file)
    if seconds is not None:
        _keep(kept, str(seconds).encode())
    return seconds


def _kept_seconds(kept: Path | None) -> float | None:
    known = None if kept is None else _read_kept(kept)
    if known is None:
        return None
    try:
        return float(known)
    except ValueError:
        return None


def _probe(file: str) -> float | None:
    """What ffprobe says, if it's there and can tell."""
    probe = shutil.which("ffprobe")
    if probe is None:
        return None
    result = subprocess.run(
        [probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", file],
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        return float(result.stdout.strip())
    except ValueError:
        return None


def kept_folder() -> Path:
    """Where decoded sounds are kept: the user's cache (``$XDG_CACHE_HOME``, or ``~/.cache``),
    outside the game, so it's never copied or committed with it."""
    cache = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(cache) / "vukery" / "sounds"


def forget_unused(days: float = KEPT_FOR_DAYS) -> None:
    """Forget what's kept but hasn't been used for ``days``: a sound since changed or gone."""
    folder = kept_folder()
    if not folder.is_dir():
        return

    before = time.time() - days * 86_400
    for kept in folder.iterdir():
        try:
            if kept.stat().st_mtime < before:
                kept.unlink()
        except OSError:
            pass                          # another vukery got there first


def _kept(file: str, kind: str) -> Path | None:
    """Where what's decoded from this version of ``file`` is kept (None: it can't be found)."""
    try:
        path = Path(file).resolve()
        known = path.stat()
    except OSError:
        return None
    key = f"{KEPT_VERSION}|{path}|{known.st_size}|{known.st_mtime_ns}"
    return kept_folder() / f"{hashlib.sha256(key.encode()).hexdigest()[:32]}.{kind}"


def _read_kept(kept: Path) -> bytes | None:
    try:
        data = kept.read_bytes()
        os.utime(kept)                    # used: not forgotten for a while
    except OSError:
        return None
    return data


def _keep(kept: Path | None, data: bytes) -> None:
    """Keep ``data`` for the next time, whole or not at all: if it can't be, it's decoded again."""
    if kept is None:
        return
    partial = kept.with_name(f"{kept.name}.{os.getpid()}.partial")
    try:
        kept.parent.mkdir(parents=True, exist_ok=True)
        partial.write_bytes(data)
        partial.replace(kept)
    except OSError:
        _discard(partial)


def _discard(partial: Path) -> None:
    try:
        partial.unlink(missing_ok=True)
    except OSError:
        pass                          # there's no folder to write it in


def audio_format() -> Any:
    from pyglet.media.codecs.base import AudioFormat

    return AudioFormat(channels=CHANNELS, sample_size=SAMPLE_BITS, sample_rate=SAMPLE_RATE)


def memory_source(data: bytes) -> Any:
    """A short sound, already ``decoded``: pyglet can play it on any number of players at once."""
    from pyglet.media.codecs.base import StaticSource

    class Decoded(StaticSource):
        # pyglet's StaticSource decodes another source; this has PCM
        def __init__(self, data: bytes) -> None:
            self.audio_format = audio_format()
            self._data = data
            self._duration = len(data) / BYTES_PER_SECOND

    return Decoded(data)


class Around:
    """A sound's bytes, read round and round: from the end straight back to ``start``."""

    def __init__(self, data: bytes, start: int = 0) -> None:
        self.data = data
        self.start = start if start < len(data) else 0   # past the end: nothing to loop
        self.at = 0

    def seek(self, at: int) -> None:
        self.at = min(at, len(self.data))

    def read(self, count: int) -> bytes:
        pieces: list[bytes] = []
        got = 0
        while got < count and self.data:
            if self.at >= len(self.data):     # around again
                self.at = self.start
            piece = self.data[self.at : self.at + count - got]
            pieces.append(piece)
            got += len(piece)
            self.at += len(piece)
        return b"".join(pieces)


def loop_source(sound: Any, loop_start_at: float = 0.0) -> Any:
    """A short sound already in memory (a static source), going around without a gap, back to
    ``loop_start_at`` each time, until the player stops. Each player needs its own."""
    from pyglet.media.codecs.base import AudioData, StreamingSource

    audio_format = sound.audio_format
    per_second = audio_format.bytes_per_second
    around = Around(sound._data or b"", audio_format.align(int(loop_start_at * per_second)))

    class LoopSource(StreamingSource):
        def __init__(self) -> None:
            self.audio_format = audio_format
            self._duration = len(around.data) / per_second
            self._time = 0.0  # how long it's played, all the way round

        def seek(self, timestamp: float) -> None:
            around.seek(audio_format.align(int(timestamp * per_second)))
            self._time = timestamp

        def get_audio_data(self, num_bytes: float, compensation_time: float = 0.0) -> Any:
            data = around.read(audio_format.align(int(num_bytes)))
            if not data:
                return None
            timestamp = self._time
            self._time += len(data) / per_second
            return AudioData(data, len(data), timestamp, len(data) / per_second)

    return LoopSource()


def pipe_source(
    file: str,
    length: float | None,
    loop: bool = False,
    loop_start_at: float = 0.0,
) -> Any:
    """A long sound, decoded as it plays. Each player needs its own; with ``loop`` it goes around
    without a gap, back to ``loop_start_at`` each time, until the player stops."""
    ffmpeg_command()   # first: explain a missing ffmpeg before anything else
    from pyglet.media.codecs.base import AudioData, StreamingSource

    class PipeSource(StreamingSource):
        def __init__(self) -> None:
            self.audio_format = audio_format()
            self._duration = length
            self._process: subprocess.Popen[bytes] | None = None
            self._next: subprocess.Popen[bytes] | None = None   # the next time around, ready
            self._at = 0.0
            self._start(0.0)

        def _start(self, at: float) -> None:
            self.delete()
            self._at = at

            self._process = self._open(at)
            if loop:
                self._next = self._open(loop_start_at, exact=True)

        def _open(self, at: float, exact: bool = False) -> subprocess.Popen[bytes]:
            return subprocess.Popen(
                _arguments(file, at, exact),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )

        def seek(self, timestamp: float) -> None:
            self._start(timestamp)

        def get_audio_data(self, num_bytes: float, compensation_time: float = 0.0) -> Any:
            wanted = self.audio_format.align(int(num_bytes))
            data = self._around(self._read(wanted), wanted)
            if not data:
                return None
            timestamp = self._at
            self._at += len(data) / BYTES_PER_SECOND
            return AudioData(data, len(data), timestamp, len(data) / BYTES_PER_SECOND)

        def _around(self, data: bytes, wanted: int) -> bytes:
            """Around again, for a loop: the rest from where it goes back to."""
            while len(data) < wanted and self._next is not None:
                self._close(self._process)
                self._process, self._next = self._next, self._open(loop_start_at, exact=True)
                more = self._read(wanted - len(data))
                if not more:          # nothing there to loop
                    break
                data += more
            return data

        def _read(self, count: int) -> bytes:
            assert self._process is not None
            stdout = self._process.stdout
            return stdout.read(count) if stdout else b""

        def _close(self, process: subprocess.Popen[bytes] | None) -> None:
            if process is not None:
                process.kill()
                process.wait()
                if process.stdout:
                    process.stdout.close()

        def delete(self) -> None:
            self._close(self._process)
            self._close(self._next)
            self._process = self._next = None

    return PipeSource()
