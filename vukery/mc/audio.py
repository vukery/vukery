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


class Audio:
    def __init__(
        self,
        state: MediaState,
        tell: Callable[[dict[str, Any]], None] = lambda _message: None,
    ) -> None:
        self.state = state
        self.tell = tell               # sends the engine a message
        self.mixer: Mixer | None = None
        self.players: dict[int, Any] = {}
        self._streams: dict[int, Any] = {}   # the sources only one player uses: closed with it
        self._static: dict[str, Any] = {}
        self._lengths: dict[str, float | None] = {}
        self._unplayable: set[str] = set()   # couldn't be decoded: logged once, then skipped
        # being loaded: a short sound's audio, or a long one's length
        self._loading: dict[str, Future[bytes] | Future[float | None]] = {}
        self._decoders: ThreadPoolExecutor | None = None
        self._tracks: Any = None
        self.broken = False

    @property
    def is_loading(self) -> bool:
        """The machine's sounds aren't all loaded yet (or the engine hasn't said which)."""
        return not self.broken and (self.mixer is None or bool(self._loading))

    def frame(self) -> None:
        """Catch up with the engine's messages and the clock."""
        if self.broken or not self.state.connected:
            return
        if self.state.tracks is not self._tracks:   # a (new) welcome: start over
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
        assert self.mixer is not None
        try:
            self._hear_ends()
            while self.state.sound_messages:
                self.mixer.handle(self.state.sound_messages.popleft())
            self.mixer.update()
            self._collect()
            playing = {sound.id: sound for sound in self.mixer.playing}
            for sound_id in [i for i in self.players if i not in playing]:
                self._stop(sound_id)
            for sound_id, sound in playing.items():
                player = self.players.get(sound_id) or self._start(sound)
                if player is not None:
                    player.volume = self.mixer.volume(sound)
        except Exception:
            log.exception("Sound output failed; carrying on without sound")
            self.broken = True
            self._stop_all()

    def _hear_ends(self) -> None:
        """Hand the players what pyglet's audio thread posted (a sound's file ran out).
        ``pyglet.app.run`` would, but vukery runs its own loop."""
        import pyglet

        pyglet.app.platform_event_loop.dispatch_posted_events()

    def _start(self, sound: Any) -> Any:
        import pyglet

        loops = sound.loops != 0
        source = self._source(sound.sound, loops, sound.loop_start_at)
        if source is None:
            return None
        if source is not self._static.get(sound.sound):
            self._streams[sound.id] = source
        player = pyglet.media.Player()
        # the mixer decides when a looping sound has played enough: its source goes around
        player.queue(source)
        assert self.mixer is not None
        if position := self.mixer.position(sound):   # start_at, or further if we joined late
            player.seek(position)
        player.volume = self.mixer.volume(sound)     # before it's heard: it may be fading in
        player.play()
        self.players[sound.id] = player
        return player

    def _preload(self) -> None:
        """Start loading the sounds (but for tracks with ``is_preloaded: false``)."""
        if self._decoders is None:
            self._decoders = ThreadPoolExecutor(DECODERS, "decode")
            self._decoders.submit(decode.forget_unused)
        for sound, entry in self.state.sound_files.items():
            track = self.state.tracks.get(str(entry.get("track")), {})
            known = sound in self._static or sound in self._lengths or sound in self._loading
            file = self._file(sound)
            if known or not track.get("is_preloaded", True) or not decode.will_use_ffmpeg(file):
                continue

            long = Path(file).stat().st_size > STREAM_BYTES
            self._loading[sound] = (
                self._decoders.submit(decode.duration, file)
                if long
                else self._decoders.submit(decode.decoded, file)
            )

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
        match result:
            case bytes():
                self._static[sound] = decode.memory_source(result)
                self._lengths[sound] = self._static[sound].duration
            case _:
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
        import pyglet

        file = self._file(sound)
        try:
            # a long one streams, and a streaming source plays once: open one each time. A loop
            # goes around in the source, without a gap: a pyglet player stops before it goes back
            if Path(file).stat().st_size > STREAM_BYTES:
                if loop or decode.will_use_ffmpeg(file):
                    return decode.pipe_source(file, self._length(sound), loop, loop_start_at)
                return pyglet.media.load(file)
            if sound not in self._static:
                self._static[sound] = (
                    decode.memory_source(decode.decoded(file))
                    if decode.will_use_ffmpeg(file)
                    else pyglet.media.load(file, streaming=False)
                )
            if loop:
                return decode.loop_source(self._static[sound], loop_start_at)
            return self._static[sound]
        except (OSError, decode.SoundDecodeError) as e:
            self._cant_play(sound, e)
            return None

    def _length(self, sound: str) -> float | None:
        if sound in self._loading:
            self._loaded(sound)
        if sound not in self._lengths:
            file = self._file(sound)
            if sound in self._static:
                self._lengths[sound] = self._static[sound].duration
            elif decode.will_use_ffmpeg(file):
                self._lengths[sound] = decode.duration(file)
            else:
                import pyglet
                from pyglet.media.exceptions import MediaException

                try:
                    self._lengths[sound] = pyglet.media.load(file).duration
                except OSError, MediaException:
                    self._lengths[sound] = None
            if self._lengths[sound] is None:
                log.warning("Can't tell how long %s is; it plays until it's stopped", sound)
        return self._lengths[sound]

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
