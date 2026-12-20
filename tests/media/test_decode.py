"""Decoding sounds with the ffmpeg command: real audio in, 16-bit stereo PCM out."""

import array
import math
import shutil
import struct
import subprocess
import wave

import pytest

from tests.helpers import has_a_screen
from vukery.mc import decode
from vukery.testing import expect

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None,
    reason="the ffmpeg command isn't installed",
)

# pyglet.media opens the display as it's imported: without a screen, it can't load
needs_pyglet_media = pytest.mark.skipif(
    not has_a_screen(),
    reason="pyglet.media needs a screen, even for sound",
)


@pytest.fixture
def tone(tmp_path):
    """Two seconds of a 440 Hz tone, as .wav and (with ffmpeg) .flac."""
    path = tmp_path / "tone.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(
            b"".join(
                struct.pack("<h", int(16000 * math.sin(2 * math.pi * 440 * i / 22050)))
                for i in range(44100)
            )
        )
    if shutil.which("ffmpeg"):
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(path), "-c:a", "flac", str(tmp_path / "tone.flac")],
            check=True,
        )
    return tmp_path


def _counting(seconds):
    """Sound in vukery's own format whose every frame is different, so a sample out of place
    shows."""
    frames = int(seconds * decode.SAMPLE_RATE)
    return array.array("h", (i % 30_000 for i in range(frames) for _ in range(2))).tobytes()


def _peak(data):
    return max(abs(sample) for sample in array.array("h", bytes(data)))


def describe_decoding():
    def it_leaves_wav_files_to_pyglet():
        expect(decode.will_use_ffmpeg("a.wav")).to_be_false()
        expect(decode.will_use_ffmpeg("a.OGG")).to_be_true()

    @needs_ffmpeg
    def it_decodes_a_whole_file_to_16_bit_stereo(tone):
        data = decode.decoded(str(tone / "tone.flac"))
        expect(len(data) / decode.BYTES_PER_SECOND).to_be_close_to(2.0, within=0.05)
        expect(_peak(data)).to_be_greater_than(10_000)    # real sound, not silence

    @needs_ffmpeg
    def it_tells_a_files_length(tone):
        expect(decode.duration(str(tone / "tone.flac"))).to_be_close_to(2.0, within=0.05)

    @needs_ffmpeg
    @needs_pyglet_media
    def it_makes_a_source_any_number_of_players_can_play(tone):
        source = decode.memory_source(decode.decoded(str(tone / "tone.flac")))
        expect(source.duration).to_be_close_to(2.0, within=0.05)
        expect(_peak(source.get_queue_source().get_audio_data(50_000).data)).to_be_greater_than(
            10_000
        )

    @needs_ffmpeg
    @needs_pyglet_media
    def it_streams_a_long_file_from_where_its_told(tone):
        source = decode.pipe_source(str(tone / "tone.flac"), 2.0)
        try:
            source.seek(1.5)
            first = source.get_audio_data(400_000)
            expect(first.timestamp).to_equal(1.5)
            # what's left
            expect(len(first.data) / decode.BYTES_PER_SECOND).to_be_close_to(0.5, within=0.05)
            expect(source.get_audio_data(400_000)).to_be_none()
        finally:
            source.delete()

    @needs_ffmpeg
    @needs_pyglet_media
    def it_streams_a_loop_around_without_a_gap(tone):
        file = str(tone / "loop.flac")
        subprocess.run(   # at vukery's own rate: nothing is resampled, so samples compare
            ["ffmpeg", "-v", "error", "-i", str(tone / "tone.flac"), "-ar", "44100", file],
            check=True,
        )
        once = decode.decoded(file)
        start = 1.5
        source = decode.pipe_source(file, 2.0, loop=True)

        try:
            source.seek(start)
            data = source.get_audio_data(800_000).data   # 4.5 seconds: around twice
        finally:
            source.delete()

        rest = once[int(start * decode.BYTES_PER_SECOND):]
        expect(len(data)).to_equal(800_000)
        expect(data == (rest + once * 3)[:800_000]).to_be_true()   # every sample in its place

    @needs_ffmpeg
    @needs_pyglet_media
    def it_goes_back_to_where_the_loop_starts(tone):
        file = str(tone / "loop.flac")
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(tone / "tone.flac"), "-ar", "44100", file],
            check=True,
        )
        once = decode.decoded(file)
        source = decode.pipe_source(file, 2.0, loop=True, loop_start_at=1.5)

        try:
            data = b"".join(source.get_audio_data(200_000).data for _ in range(4))
        finally:
            source.delete()

        rest = once[int(1.5 * decode.BYTES_PER_SECOND):]
        expect(data == (once + rest * 6)[:800_000]).to_be_true()   # every sample in its place

    def it_loops_a_short_sound_from_memory_without_a_gap():
        once = _counting(2.0)
        around = decode.Around(once)
        around.seek(int(1.5 * decode.BYTES_PER_SECOND))

        # 4.5 seconds of it, a quarter at a time: around twice
        wanted = int(4.5 * decode.BYTES_PER_SECOND)
        data = b"".join(around.read(wanted // 4) for _ in range(4))

        rest = once[int(1.5 * decode.BYTES_PER_SECOND) :]
        expect(len(data)).to_equal(wanted // 4 * 4)
        expect(data == (rest + once * 3)[: len(data)]).to_be_true()   # every sample in its place

    def it_loops_a_short_sound_back_to_where_its_loop_starts():
        once = _counting(2.0)
        around = decode.Around(once, start=int(1.5 * decode.BYTES_PER_SECOND))

        data = b"".join(around.read(len(once) // 2) for _ in range(4))

        rest = once[int(1.5 * decode.BYTES_PER_SECOND) :]
        expect(data == (once + rest * 6)[: len(data)]).to_be_true()   # every sample in its place

    def it_doesnt_loop_from_past_the_end():
        around = decode.Around(b"abcd", start=8)
        expect(around.read(10)).to_equal(b"abcdabcdab")

    @needs_pyglet_media
    def it_makes_a_short_sound_that_loops_a_pyglet_source():
        source = decode.loop_source(decode.memory_source(_counting(1.0)), loop_start_at=0.5)
        first = source.get_audio_data(decode.BYTES_PER_SECOND * 2)
        expect(len(first.data)).to_equal(decode.BYTES_PER_SECOND * 2)   # once, and round again
        expect(source.get_audio_data(16).timestamp).to_equal(2.0)

    @needs_ffmpeg
    def it_explains_a_file_it_cant_decode(tmp_path):
        broken = tmp_path / "broken.ogg"
        broken.write_bytes(b"not audio")
        with pytest.raises(decode.SoundDecodeError, match="couldn't decode"):
            decode.decoded(str(broken))

    def it_asks_for_the_ffmpeg_command_when_it_isnt_there(monkeypatch):
        monkeypatch.setattr(decode.shutil, "which", lambda _name: None)
        with pytest.raises(decode.SoundDecodeError, match="need the ffmpeg command"):
            decode.ffmpeg_command()
        expect(decode.duration("x.ogg")).to_be_none()
