"""Videos: Video actors from assets/videos/, their sizes, and which picture is drawn when."""

import logging
import shutil
import struct
import subprocess
import threading
import time

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.mc.state import DrawVideo, MediaState
from vukery.mc.video import UNUSED_AFTER, Pictures, VideoBook
from vukery.media import videos
from vukery.media.scenes import Scene, Video, videos_in
from vukery.testing import GameRig, expect

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None,
    reason="the ffmpeg command isn't installed",
)


def mp4(width: int, height: int) -> bytes:
    """The boxes that say how big an .mp4 is: a sound track, then a picture track."""
    def box(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", 8 + len(data)) + kind + data

    def track(w: int, h: int) -> bytes:
        return box(b"trak", box(b"tkhd", bytes(76) + struct.pack(">II", w << 16, h << 16)))

    movie = box(b"moov", box(b"mvhd", bytes(100)) + track(0, 0) + track(width, height))
    return box(b"ftyp", b"isom" + bytes(4)) + box(b"mdat", bytes(64)) + movie


def _machine(tmp_path, scene, files):
    def edit(config):
        config["displays"] = {"main": {"width": 800, "height": 480}}

    folder = basic_machine(tmp_path, edit=edit)
    (folder / "config" / "dashboard.yaml").unlink()         # its panes are for no displays
    (folder / "assets" / "videos").mkdir(parents=True)
    for name, data in files.items():
        (folder / "assets" / "videos" / name).write_bytes(data)
    mode = folder / "modes" / "intro"
    mode.mkdir(parents=True)
    (mode / "mode.py").write_text(
        "from vukery import Mode\n"
        "from vukery.media.scenes import Scene, Video, scene\n\n\n"
        "@scene\n"
        "def intro():\n"
        f"    return Scene({scene})\n\n\n"
        "class Intro(Mode):\n"
        "    start_on = 'mode_attract_started'\n"
        "    is_game = False\n"
        "    scenes = (intro,)\n\n"
        "    def mode_start(self, **_):\n"
        "        self.show_scene(intro)\n"
    )
    return folder


def describe_reading_video_files():
    def it_reads_the_size(tmp_path):
        (tmp_path / "a.mp4").write_bytes(mp4(1280, 720))
        expect(videos.size(tmp_path / "a.mp4")).to_equal((1280, 720))

    def it_reads_nothing_from_a_file_that_isnt_a_video(tmp_path):
        (tmp_path / "a.mp4").write_bytes(b"not a video, whatever its name is")
        (tmp_path / "b.mp4").write_bytes(mp4(8, 8)[:90])
        for name in ("a.mp4", "b.mp4", "missing.mp4"):
            expect(videos.size(tmp_path / name)).to_be_none()

    @needs_ffmpeg
    def it_reads_a_real_one(tmp_path):
        expect(videos.size(_clip(tmp_path))).to_equal((64, 48))


def describe_a_video_in_a_scene():
    def it_is_drawn_from_when_its_scene_is_shown(tmp_path):
        rig = GameRig(_machine(tmp_path, "Video('splash')", {"splash.mp4": mp4(1280, 720)}))
        try:
            rig.advance(2)
            (video,) = rig.display.draws("main")
            expect(video.video).to_equal("splash")
            expect(video.seconds).to_be_close_to(2, within=0.05)
            expect((video.x, video.y, video.width)).to_equal((0.5, 0.5, 1.0))
            # 16 by 9, on a display that's 5 by 3: as big as fits
            expect(video.height).to_be_close_to(0.9375)
        finally:
            rig.stop()

    def it_stands_in_for_a_video_that_isnt_there_outside_production(tmp_path, caplog):
        folder = _machine(tmp_path, "Video('splash')", {})
        with caplog.at_level(logging.WARNING):
            GameRig(folder).stop()
        expect(caplog.text).to_contain("shows video 'splash', which isn't in assets/video")

    def it_refuses_a_video_that_isnt_there_in_production(tmp_path):
        with pytest.raises(ConfigError, match=r"shows video 'splash', which isn't in assets/video"):
            videos.check(tmp_path, {"splash"}, "Scene intro", will_stand_in=False)

    def it_explains_a_video_it_cant_read(tmp_path):
        folder = _machine(tmp_path, "Video('splash')", {"splash.mov": b"nope"})
        with pytest.raises(ConfigError, match=r"splash.mov isn't a video vukery can read"):
            GameRig(folder)

    def it_is_found_in_a_scene_inside_the_scene():
        inner = Scene(Video("small", width=0.5)).placed(width=0.5)
        expect(videos_in(Scene(Video("big"), inner).to_data())).to_equal({"big", "small"})

    @pytest.mark.parametrize("make", [
        lambda: Video(""),
        lambda: Video("a", width=0),
        lambda: Video("a", x="left"),
    ])
    def it_refuses_one_that_makes_no_sense(make):
        with pytest.raises(ConfigError):
            make()


class FakePictures:
    def __init__(self, file, width, height):
        self.file, self.width, self.height, self.closed = file, width, height, False
        self.begun = threading.Event()

    def at(self, seconds):
        return f"{seconds}".encode()

    def close(self):
        self.closed = True


class Clock:
    time = 0.0

    def __call__(self):
        return self.time


def describe_playing_one():
    def _book():
        clock, played = Clock(), []

        def play(*settings):
            played.append(FakePictures(*settings))
            return played[-1]

        state = MediaState(now=clock)
        state.videos = {"intro": {"file": "intro.mp4", "width": 1280, "height": 720}}
        book = VideoBook(play, lambda picture, _width, _height, _texture: picture)
        return book, state, clock, played

    def _draw(book, state, seconds):
        item = DrawVideo("intro", 0.5, 0.5, 1.0, 1.0, seconds)
        return book.picture(state, "main", item)

    def it_plays_on_while_its_drawn():
        book, state, _, played = _book()
        expect(_draw(book, state, 0.0)).to_equal(b"0.0")
        expect(_draw(book, state, 0.5)).to_equal(b"0.5")
        expect([(p.file, p.width, p.height) for p in played]).to_equal([("intro.mp4", 1280, 720)])

    def it_starts_over_when_its_shown_again():
        book, state, _, played = _book()
        _draw(book, state, 5.0)
        _draw(book, state, 0.0)
        expect([p.closed for p in played]).to_equal([True, False])

    def it_lets_go_once_its_scene_has_gone():
        book, state, clock, played = _book()
        _draw(book, state, 1.0)
        clock.time = UNUSED_AFTER
        book.tidy(state)
        expect(played[0].closed).to_be_false()
        clock.time = UNUSED_AFTER + 0.1
        book.tidy(state)
        expect(played[0].closed).to_be_true()

    def it_is_opened_before_its_shown():
        book, state, _, played = _book()
        book.prepare(state)
        expect((len(played), book.is_loading)).to_equal((1, True))
        played[0].begun.set()                                  # its first picture's here
        expect(book.is_loading).to_be_false()
        _draw(book, state, 0.0)
        expect(len(played)).to_equal(1)                        # that's the one it shows

    def it_is_opened_again_for_next_time_once_its_over():
        book, state, clock, played = _book()
        _draw(book, state, 0.0)
        book.tidy(state)
        expect(len(played)).to_equal(1)
        clock.time = UNUSED_AFTER + 0.1
        book.tidy(state)
        expect([p.closed for p in played]).to_equal([True, False])
        book.close()
        expect([p.closed for p in played]).to_equal([True, True])

    def it_tells_the_pictures_whether_to_repeat():
        book, state, _, played = _book()
        item = DrawVideo("intro", 0.5, 0.5, 1.0, 1.0, 0.0, will_repeat=True)
        book.picture(state, "main", item)
        expect(played[0].will_repeat).to_be_true()

    def it_reads_no_more_than_the_display_shows():
        book, state, _, played = _book()
        book.most = (800, 480)
        book.prepare(state)
        expect((played[0].width, played[0].height)).to_equal((800, 450))


def _clip(tmp_path):
    """One second, 64 by 48, 10 pictures: black, then white from halfway."""
    path = tmp_path / "clip.mp4"
    source = "color=black:s=64x48:r=10:d=0.5[a];color=white:s=64x48:r=10:d=0.5[b];[a][b]concat"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", source, "-pix_fmt", "yuv420p", str(path)],
        check=True,
    )
    return path


@needs_ffmpeg
def describe_decoding_one():
    def _at(pictures, seconds):
        """As the displays do: ask each frame until it's there."""
        latest, until = None, time.monotonic() + 10
        while pictures.number < int(seconds * 10) and time.monotonic() < until:
            latest = pictures.at(seconds) or latest
            time.sleep(0.005)
        return latest

    def it_gives_the_picture_for_the_moment(tmp_path):
        pictures = Pictures(str(_clip(tmp_path)), 32, 24)
        try:
            first = _at(pictures, 0.0)
            expect(len(first)).to_equal(32 * 24 * 3)         # at the size it's drawn
            expect(max(first)).to_be_less_than(10)
            expect(pictures.at(0.05)).to_be_none()           # still on that one
            expect(min(_at(pictures, 0.8))).to_be_greater_than(245)   # the ones between: skipped
        finally:
            pictures.close()

    def it_says_when_its_first_picture_is_there(tmp_path):
        for file in (_clip(tmp_path), tmp_path / "missing.mp4"):      # or when there won't be one
            pictures = Pictures(str(file), 32, 24)
            try:
                expect(pictures.begun.wait(10)).to_be_true()
            finally:
                pictures.close()

    def it_starts_again_when_it_repeats(tmp_path):
        pictures = Pictures(str(_clip(tmp_path)), 32, 24)
        try:
            pictures.will_repeat = True
            again = _at(pictures, 1.2)                       # the third picture, the second time
            expect(pictures.number).to_be_greater_than(11)
            expect(max(again)).to_be_less_than(10)
        finally:
            pictures.close()

    def it_stays_on_the_last_one(tmp_path):
        pictures = Pictures(str(_clip(tmp_path)), 32, 24)
        try:
            _at(pictures, 0.9)
            expect(pictures.at(60)).to_be_none()
        finally:
            pictures.close()
