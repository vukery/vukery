"""The audio output, with a stand-in for pyglet: what it starts, how loud, and what it stops."""

import importlib.machinery
import sys
import types

import pytest

from vukery.mc.audio import Audio
from vukery.mc.state import MediaState
from vukery.testing import expect


class Player:
    def __init__(self):
        self.queued, self.volume, self.loop, self.at, self.playing, self.deleted = (
            None,
            None,
            False,
            0.0,
            False,
            False,
        )

    def queue(self, source):
        self.queued = source

    def seek(self, seconds):
        self.at = seconds

    def play(self):
        self.playing = True

    def delete(self):
        self.deleted = True

    def dispatch_event(self, event):
        if event == "on_eos" and self.loop:   # pyglet's: a looping player starts over
            self.at = 0.0


class EventLoop:
    """pyglet's application event queue, where the audio thread posts a sound's end."""

    def __init__(self):
        self.posted = []

    def post_event(self, dispatcher, event):
        self.posted.append((dispatcher, event))

    def dispatch_posted_events(self):
        posted, self.posted = self.posted, []
        for dispatcher, event in posted:
            dispatcher.dispatch_event(event)


class Looped:
    """``decode.loop_source``'s stand-in: one player's own way round a sound in memory."""

    def __init__(self, source, loop_start_at=0.0):
        self.source, self.loop_start_at, self.deleted = source, loop_start_at, False
        self.streaming, self.duration = False, source.duration

    def delete(self):
        self.deleted = True


class Source:
    def __init__(self, file, streaming=True):
        self.file, self.streaming, self.duration = file, streaming, 2.0
        self.deleted = False

    def delete(self):
        self.deleted = True


@pytest.fixture
def pyglet(monkeypatch):
    from vukery.mc import decode

    monkeypatch.setattr(decode, "loop_source", Looped)
    fake, media, exceptions, app = (
        types.ModuleType(name)
        for name in ("pyglet", "pyglet.media", "pyglet.media.exceptions", "pyglet.app")
    )
    exceptions.MediaException = type("MediaException", (Exception,), {})
    media.Player, media.load, media.exceptions = Player, Source, exceptions
    app.platform_event_loop = EventLoop()
    fake.media, fake.app = media, app
    for name, module in (
        ("pyglet", fake),
        ("pyglet.media", media),
        ("pyglet.media.exceptions", exceptions),
        ("pyglet.app", app),
    ):
        # so tools that inspect modules don't trip
        module.__spec__ = importlib.machinery.ModuleSpec(name, None)
        monkeypatch.setitem(sys.modules, name, module)
    return fake


class Clock:
    def __init__(self):
        self.time = 0.0

    def __call__(self):
        return self.time


def _connected(tmp_path):
    (tmp_path / "boom.wav").write_bytes(b"x")
    clock = Clock()
    state = MediaState(now=clock, audio=True)
    state.apply(
        {
            "type": "welcome",
            "tracks": {"sfx": {"volume": 0.5, "simultaneous_sounds": 8}},
            "sounds": {"boom": {"file": str(tmp_path / "boom.wav"), "track": "sfx"}},
        }
    )
    return state, clock


def _welcome(state):
    return {"type": "welcome", "sounds": state.sound_files}


def _play(state, sound_id, **options):
    state.apply(
        {
            "type": "sound",
            "action": "play",
            "id": sound_id,
            "sound": "boom",
            "name": "boom",
            "track": "sfx",
            "volume": 0.8,
        }
        | options
    )


def describe_audio():
    def it_plays_what_the_mixer_says_at_the_mixed_volume(pyglet, tmp_path):
        state, _ = _connected(tmp_path)
        audio = Audio(state)
        _play(state, 1, start_at=0.5, loops=-1)
        audio.frame()
        player = audio.players[1]
        expect((player.playing, player.at)).to_equal((True, 0.5))
        expect(player.volume).to_be_close_to(0.4)          # 0.8 times the track's 0.5
        expect(player.queued.source.streaming).to_be_false()   # a small file: decoded once

    def it_follows_the_machines_volume(pyglet, tmp_path):
        state, _ = _connected(tmp_path)
        audio = Audio(state)
        _play(state, 1, loops=-1)
        audio.frame()
        state.apply({"type": "volume", "volume": 0.5})     # the operator turned it down
        audio.frame()
        expect(audio.players[1].volume).to_be_close_to(0.2)
        state.apply({"type": "volume", "volume": 7})       # never louder than full
        audio.frame()
        expect(audio.players[1].volume).to_be_close_to(0.4)

    def it_loops_a_short_sound_in_its_source_without_a_gap(pyglet, tmp_path):
        state, _ = _connected(tmp_path)
        audio = Audio(state)
        _play(state, 1, loops=-1, loop_start_at=0.5)
        _play(state, 2)
        audio.frame()

        looped, once = audio.players[1].queued, audio.players[2].queued
        # its own way round the sound in memory, which it shares with a sound played once
        expect((looped.source, looped.loop_start_at)).to_equal((once, 0.5))
        expect(audio.players[1].loop).to_be_false()        # pyglet's would stop, then go back

    def it_hands_on_what_pyglet_posts(pyglet, tmp_path):
        state, _ = _connected(tmp_path)
        audio = Audio(state)
        _play(state, 1, loops=-1)
        audio.frame()
        player = audio.players[1]

        player.loop = True
        player.at = 2.0
        pyglet.app.platform_event_loop.post_event(player, "on_eos")
        audio.frame()

        expect(player.at).to_equal(0.0)

    def it_stops_a_player_when_the_sound_ends(pyglet, tmp_path):
        state, clock = _connected(tmp_path)
        audio = Audio(state)
        _play(state, 1)
        audio.frame()
        player = audio.players[1]
        # the stand-in's sounds are 2 seconds long
        clock.time = 2.0
        audio.frame()
        expect(player.deleted).to_be_true()
        expect(audio.players).to_equal({})

    def it_closes_a_streams_source_when_the_sound_ends(pyglet, tmp_path, monkeypatch):
        from vukery.mc import audio as audio_module

        monkeypatch.setattr(audio_module, "STREAM_BYTES", 0)   # everything streams
        state, clock = _connected(tmp_path)
        audio = Audio(state)
        _play(state, 1)
        audio.frame()
        stream = audio.players[1].queued
        expect(stream.deleted).to_be_false()

        clock.time = 2.0
        audio.frame()
        expect(stream.deleted).to_be_true()   # its ffmpeg would run on otherwise

    def it_closes_every_stream_when_the_engine_starts_over(pyglet, tmp_path, monkeypatch):
        from vukery.mc import audio as audio_module
        from vukery.mc import decode

        monkeypatch.setattr(audio_module, "STREAM_BYTES", 0)
        # a long loop streams, even a .wav: it goes around without a gap
        monkeypatch.setattr(decode, "pipe_source", lambda file, *_options: Source(file))
        state, _ = _connected(tmp_path)
        audio = Audio(state)
        _play(state, 1, loops=-1)
        audio.frame()
        stream = audio.players[1].queued

        state.apply({**_welcome(state), "tracks": {"sfx": {"volume": 0.5}}})
        audio.frame()
        expect(stream.deleted).to_be_true()

    def it_keeps_a_short_sounds_source_for_its_next_play(pyglet, tmp_path):
        state, clock = _connected(tmp_path)
        audio = Audio(state)
        _play(state, 1)
        audio.frame()
        source = audio.players[1].queued

        clock.time = 2.0
        audio.frame()
        expect(source.deleted).to_be_false()

    def describe_loading():
        def _with_songs(tmp_path, monkeypatch, **track):
            from vukery.mc import decode

            state, _ = _connected(tmp_path)
            for name in ("ping", "song"):
                (tmp_path / f"{name}.ogg").write_bytes(b"x" * (1 if name == "ping" else 2_000_000))
                state.sound_files[name] = {"file": str(tmp_path / f"{name}.ogg"), "track": "sfx"}
            state.tracks["sfx"] |= track
            monkeypatch.setattr(decode, "decoded", lambda _file: b"audio")
            monkeypatch.setattr(decode, "duration", lambda _file: 81.1)
            monkeypatch.setattr(decode, "memory_source", lambda _data: Source("ping.ogg"))
            return state

        def _wait(audio):
            for future in list(audio._loading.values()):
                future.result()
            audio.frame()

        def it_decodes_short_sounds_and_measures_long_ones(pyglet, tmp_path, monkeypatch):
            audio = Audio(_with_songs(tmp_path, monkeypatch))
            expect(audio.is_loading).to_be_true()
            audio.frame()
            _wait(audio)
            expect(audio.is_loading).to_be_false()
            expect(list(audio._static)).to_equal(["ping"])
            expect(audio._lengths["song"]).to_equal(81.1)

        def it_plays_one_thats_still_loading(pyglet, tmp_path, monkeypatch):
            state = _with_songs(tmp_path, monkeypatch)
            audio = Audio(state)
            _play(state, 1, sound="ping")
            audio.frame()
            expect(list(audio.players)).to_equal([1])

        def it_leaves_a_track_for_later_when_told_to(pyglet, tmp_path, monkeypatch):
            audio = Audio(_with_songs(tmp_path, monkeypatch, is_preloaded=False))
            audio.frame()
            expect(audio.is_loading).to_be_false()
            expect(audio._static).to_equal({})

    def it_picks_up_whats_already_playing_when_it_connects(pyglet, tmp_path):
        state, clock = _connected(tmp_path)
        clock.time = 10
        state.apply(
            {
                **_welcome(state),
                "tracks": {"sfx": {"volume": 0.5}},
                "playing": [
                    {
                        "type": "sound",
                        "action": "play",
                        "id": 7,
                        "sound": "boom",
                        "name": "boom",
                        "track": "sfx",
                        "volume": 1.0,
                        "loops": -1,
                        "elapsed": 3.5,
                    }
                ],
            }
        )
        audio = Audio(state)
        audio.frame()
        expect(audio.players[7].at).to_be_close_to(1.5)   # 3.5 s into a 2 s loop
        expect(list(state.played)).to_equal([])           # not played again, as far as specs go

    def it_skips_a_sound_it_cant_decode_and_plays_the_rest(pyglet, tmp_path, monkeypatch):
        from vukery.mc import decode

        state, _ = _connected(tmp_path)
        (tmp_path / "song.ogg").write_bytes(b"x")
        state.sound_files["song"] = {"file": str(tmp_path / "song.ogg"), "track": "sfx"}
        monkeypatch.setattr(decode.shutil, "which", lambda _name: None)   # no ffmpeg command
        audio = Audio(state)
        _play(state, 1, sound="song")
        _play(state, 2)
        audio.frame()
        expect(sorted(audio.players)).to_equal([2])   # the .wav still plays
        expect(audio.broken).to_be_false()

    def it_ends_one_whose_file_isnt_there_at_once_as_silence(pyglet, tmp_path):
        state, clock = _connected(tmp_path)
        state.sound_files["walk_in"] = {"file": str(tmp_path / "walk_in.ogg"), "track": "sfx"}
        audio = Audio(state)
        _play(state, 1, sound="walk_in", report=True)
        audio.frame()
        clock.time = 0.02
        audio.frame()
        expect(audio.players).to_equal({})
        expect(audio.mixer.playing).to_equal([])      # over, so its events_when_stopped post

    def it_streams_a_long_sound_that_loops_as_one_endless_stream(pyglet, tmp_path, monkeypatch):
        from vukery.mc import audio as audio_module
        from vukery.mc import decode

        state, _ = _connected(tmp_path)
        (tmp_path / "waves.ogg").write_bytes(b"long")
        state.sound_files["waves"] = {"file": str(tmp_path / "waves.ogg"), "track": "sfx"}
        streams = []
        monkeypatch.setattr(audio_module, "STREAM_BYTES", 1)
        monkeypatch.setattr(decode, "duration", lambda _file: 81.1)
        monkeypatch.setattr(
            decode,
            "pipe_source",
            lambda _file, _length, loop=False, _loop_start_at=0.0: streams.append(loop),
        )
        audio = Audio(state)

        _play(state, 1, sound="waves", name="waves", loops=-1)
        _play(state, 2, sound="waves", name="waves", loops=0)
        audio.frame()
        expect(streams[:2]).to_equal([True, False])

    def it_streams_a_long_sound_that_loops_from_partway_in(pyglet, tmp_path, monkeypatch):
        from vukery.mc import audio as audio_module
        from vukery.mc import decode

        state, _ = _connected(tmp_path)
        streams = []

        def pipe_source(_file, _length, loop, loop_start_at):
            streams.append((loop, loop_start_at))
            return Source("boom.wav")

        monkeypatch.setattr(audio_module, "STREAM_BYTES", 0)
        monkeypatch.setattr(decode, "pipe_source", pipe_source)
        audio = Audio(state)
        _play(state, 1, loops=-1, loop_start_at=0.5)
        audio.frame()
        expect(streams).to_equal([(True, 0.5)])

    def it_waits_for_the_engine(pyglet):
        audio = Audio(MediaState(audio=True))
        audio.frame()
        expect(audio.mixer).to_be_none()

    def it_carries_on_quietly_when_sound_output_fails(pyglet, tmp_path, monkeypatch):
        state, _ = _connected(tmp_path)
        audio = Audio(state)

        def broken():
            raise RuntimeError("no sound card")

        monkeypatch.setattr(pyglet.media, "Player", broken)
        _play(state, 1)
        audio.frame()
        expect(audio.broken).to_be_true()
        _play(state, 2)
        audio.frame()                                      # and stays quiet
        expect(audio.players).to_equal({})


def describe_starting_sounds_on_time():
    def it_hands_a_sound_to_the_mixer_as_its_message_arrives():   # not at the next frame
        import asyncio

        from vukery.mc.app import Wire, connect
        from vukery.media import protocol

        state = MediaState(audio=True)
        seen: list[int] = []

        async def engine(reader, writer):
            await reader.readline()   # the hello
            writer.write(
                protocol.encode(
                    {
                        "type": "sound",
                        "action": "play",
                        "id": 7,
                        "sound": "ping",
                        "track": "sfx",
                        "volume": 1.0,
                    }
                )
            )
            await writer.drain()
            writer.close()

        def on_sound():
            seen.append(len(state.sound_messages))
            state.engine_stopped = True   # one connection is enough here

        async def run():
            server = await asyncio.start_server(engine, "127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]
            async with server:
                wire = Wire([], is_audio=True, on_sound=on_sound)
                await asyncio.wait_for(connect(state, port, wire), 5)

        asyncio.run(run())
        expect(seen).to_equal([1])
