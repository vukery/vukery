"""Sound output: plays what the mixer says, with pyglet.

Each frame, ``Audio.frame()`` hands the engine's sound messages to the
``Mixer``, then starts, stops and sets the volume of a pyglet player per
playing sound. Sounds are decoded by ``vukery.mc.decode`` (the ffmpeg
command for anything but .wav). A sound that can't be decoded is logged and
skipped; if the machine has no working sound output at all, that's logged
once and it stays quiet: the displays keep going.

Short sounds are decoded as soon as the engine says which there are, a few
at a time on threads, and long ones have their length read: decoding a
sound as it's played makes it late, and holds up the displays. ``loading``
is true until they're done. What's decoded is kept for the next start (see
``vukery.mc.decode``).
"""

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

from vukery.core.log import get_logger
from vukery.mc import decode
from vukery.mc.mixer import Mixer
from vukery.mc.state import MediaState

log = get_logger("mc.audio")
# files bigger than this (music) stream from disk; smaller ones are decoded once
STREAM_BYTES = 1_000_000
DECODERS = 4
STANDING_IN = 0.01      # seconds of silence for a sound whose file isn't there (0 is "unknown")


class _Loading:
    """The machine's sounds, decoded ahead (the short ones) or measured (the long ones), and opened
    to play."""

    state: MediaState
    _static: dict[str, Any]
    _lengths: dict[str, float | None]
    _unplayable: set[str]              # couldn't be decoded: logged once, then skipped
    # being loaded: a short sound's audio, or a long one's length
    _loading: dict[str, Future[bytes] | Future[float | None]]
    _decoders: ThreadPoolExecutor | None = None

    def _preload(self) -> None:
        """Start loading the sounds (but for tracks with ``is_preloaded: false``)."""
        if self._decoders is None:
            self._decoders = ThreadPoolExecutor(DECODERS, "decode")
            self._decoders.submit(decode.forget_unused)
        for sound, entry in self.state.sound_files.items():
            if self._is_to_preload(sound, entry):
                self._loading[sound] = self._submit(self._decoders, self._file(sound))

    def _is_to_preload(self, sound: str, entry: dict[str, Any]) -> bool:
        track = self.state.tracks.get(str(entry.get("track")), {})
        known = sound in self._static or sound in self._lengths or sound in self._loading
        file = self._file(sound)
        is_there = Path(file).is_file()           # one standing in for a missing file is silence
        is_ffmpegs = is_there and decode.will_use_ffmpeg(file)
        return not known and track.get("is_preloaded", True) and is_ffmpegs

    def _submit(
        self,
        decoders: ThreadPoolExecutor,
        file: str,
    ) -> Future[bytes] | Future[float | None]:
        """A long one has its length read; a short one is decoded."""
        if Path(file).stat().st_size > STREAM_BYTES:
            return decoders.submit(decode.duration, file)
        return decoders.submit(decode.decoded, file)

    def _collect(self) -> None:
        """Keep what's finished loading."""
        for sound in [name for name, future in self._loading.items() if future.done()]:
            self._loaded(sound)

    def _loaded(self, sound: str) -> None:
        """Wait for a sound that's loading, and keep it."""
        future = self._loading.pop(sound)
        try:
            result = future.result()
        except (OSError, decode.SoundDecodeError) as e:
            self._cant_play(sound, e)
            return
        if isinstance(result, bytes):
            self._static[sound] = decode.memory_source(result)
            self._lengths[sound] = self._static[sound].duration
        else:
            self._lengths[sound] = result

    def _cant_play(self, sound: str, error: Exception) -> None:
        log.warning("Can't play %s: %s", sound, error)
        self._unplayable.add(sound)

    def _file(self, sound: str) -> str:
        return str(self.state.sound_files[sound]["file"])

    def _source(self, sound: str, loop: bool = False, loop_start_at: float = 0.0) -> Any:
        """A pyglet source for the sound, or None if it can't be decoded (logged once)."""
        if sound in self._loading:
            self._loaded(sound)
        if sound in self._unplayable:
            return None
        file = self._file(sound)
        try:
            return self._open(sound, file, loop, loop_start_at)
        except (OSError, decode.SoundDecodeError) as e:
            self._cant_play(sound, e)
            return None

    def _open(self, sound: str, file: str, loop: bool, loop_start_at: float) -> Any:
        """A long one streams, and a streaming source plays once: open one each time. A loop goes
        around in the source, without a gap: a pyglet player stops before it goes back."""
        if Path(file).stat().st_size > STREAM_BYTES:
            return self._stream(sound, file, loop, loop_start_at)
        if sound not in self._static:
            self._static[sound] = _decoded(file)
        if loop:
            return decode.loop_source(self._static[sound], loop_start_at)
        return self._static[sound]

    def _stream(self, sound: str, file: str, loop: bool, loop_start_at: float) -> Any:
        if loop or decode.will_use_ffmpeg(file):
            return decode.pipe_source(file, self._length(sound), loop, loop_start_at)
        import pyglet

        return pyglet.media.load(file)

    def _length(self, sound: str) -> float | None:
        if sound in self._loading:
            self._loaded(sound)
        if sound not in self._lengths:
            self._lengths[sound] = self._measured(sound)
            if self._lengths[sound] is None:
                log.warning("Can't tell how long %s is; it plays until it's stopped", sound)
        return self._lengths[sound]

    def _measured(self, sound: str) -> float | None:
        file = self._file(sound)
        if not Path(file).is_file():
            return STANDING_IN        # standing in for a missing file: over at once, as silence
        if sound in self._static:
            return self._static[sound].duration
        if decode.will_use_ffmpeg(file):
            return decode.duration(file)
        return _pyglet_length(file)


class Audio(_Loading):
    mixer: Mixer | None = None
    _tracks: Any = None
    broken = False

    def __init__(
        self,
        state: MediaState,
        tell: Callable[[dict[str, Any]], None] = lambda _message: None,
    ) -> None:
        self.state = state
        self.tell = tell               # sends the engine a message
        self.players: dict[int, Any] = {}
        self._streams: dict[int, Any] = {}   # the sources only one player uses: closed with it
        self._static = {}
        self._lengths = {}
        self._unplayable = set()
        self._loading = {}

    @property
    def is_loading(self) -> bool:
        """The machine's sounds aren't all loaded yet (or the engine hasn't said which)."""
        return not self.broken and (self.mixer is None or bool(self._loading))

    def frame(self) -> None:
        """Catch up with the engine's messages and the clock."""
        if self.broken or not self.state.connected:
            return
        if self.state.tracks is not self._tracks:   # a (new) welcome: start over
            self._start_over()
        try:
            self._catch_up()
        except Exception:
            log.exception("Sound output failed; carrying on without sound")
            self.broken = True
            self._stop_all()

    def _start_over(self) -> None:
        self._stop_all()
        self._tracks = self.state.tracks
        self.mixer = Mixer(
            self.state.tracks,
            self.state.now,
            self._length,
            lambda: self.state.volume,
            tell=self.tell,
        )
        self._preload()

    def _catch_up(self) -> None:
        mixer = self.mixer
        assert mixer is not None
        self._hear_ends()
        while self.state.sound_messages:
            mixer.handle(self.state.sound_messages.popleft())
        mixer.update()
        self._collect()
        self._follow(mixer)

    def _follow(self, mixer: Mixer) -> None:
        """A player for each sound the mixer has playing, as loud as it says, and none for the
        others."""
        playing = {sound.id: sound for sound in mixer.playing}
        for sound_id in [i for i in self.players if i not in playing]:
            self._stop(sound_id)
        for sound_id, sound in playing.items():
            player = self.players.get(sound_id) or self._start(sound)
            if player is not None:
                player.volume = mixer.volume(sound)

    def _hear_ends(self) -> None:
        """Hand the players what pyglet's audio thread posted (a sound's file ran out).
        ``pyglet.app.run`` would, but vukery runs its own loop."""
        import pyglet

        pyglet.app.platform_event_loop.dispatch_posted_events()

    def _start(self, sound: Any) -> Any:
        source = self._source(sound.sound, sound.loops != 0, sound.loop_start_at)
        if source is None:
            return None
        if source is not self._static.get(sound.sound):
            self._streams[sound.id] = source
        player = self._play(source, sound)
        self.players[sound.id] = player
        return player

    def _play(self, source: Any, sound: Any) -> Any:
        import pyglet

        player = pyglet.media.Player()
        # the mixer decides when a looping sound has played enough: its source goes around
        player.queue(source)
        assert self.mixer is not None
        if position := self.mixer.position(sound):   # start_at, or further if we joined late
            player.seek(position)
        player.volume = self.mixer.volume(sound)     # before it's heard: it may be fading in
        player.play()
        return player

    def _stop(self, sound_id: int) -> None:
        """Stop a sound, and close its stream: pyglet's player leaves that open, and its ffmpeg
        running."""
        player = self.players.pop(sound_id, None)
        if player is not None:
            player.delete()   # first: nothing reads the stream after this

        stream = self._streams.pop(sound_id, None)
        if stream is not None:
            stream.delete()

    def _stop_all(self) -> None:
        for sound_id in [*self.players, *self._streams]:
            self._stop(sound_id)


def _decoded(file: str) -> Any:
    """A short sound's whole audio, in memory."""
    if decode.will_use_ffmpeg(file):
        return decode.memory_source(decode.decoded(file))
    import pyglet

    return pyglet.media.load(file, streaming=False)


def _pyglet_length(file: str) -> float | None:
    import pyglet
    from pyglet.media.exceptions import MediaException

    try:
        return pyglet.media.load(file).duration
    except OSError, MediaException:
        return None
