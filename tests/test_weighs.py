"""vuk what weighs: a game's memory on vukery-os, from its assets, and what would lighten it."""

import wave
from pathlib import Path

from tests.media.test_images import png
from tests.media.test_videos import mp4
from vukery import weighs
from vukery.mc import decode
from vukery.testing import expect

MB = weighs.MB


def a_game(tmp_path, displays="displays:\n  main:\n    width: 80\n    height: 40\n"):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "media.yaml").write_text(displays)
    (tmp_path / "assets" / "images").mkdir(parents=True)
    return tmp_path


def picture(game, name, width, height):
    path = game / "assets" / "images" / f"{name}.png"
    path.write_bytes(png(width, height))
    return path


def video(game, name, width, height):
    folder = game / "assets" / "videos"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.mp4"
    path.write_bytes(mp4(width, height))
    return path


def sound(game, name, seconds):
    folder = game / "assets" / "sounds"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.wav"
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(8000)
        file.writeframes(bytes(2 * 8000 * seconds))
    return path


def part(weight, name):
    return next(part for part in weight.parts if part.name.startswith(name))


def describe_vuk_what_weighs():
    def it_counts_a_picture_twice_decoded(tmp_path):
        game = a_game(tmp_path)
        picture(game, "logo", 80, 40)
        part = next(part for part in weighs.weigh(game).parts if part.name.startswith("pictures"))
        expect(part.size).to_equal(80 * 40 * 4 * 2)

    def it_adds_what_every_game_takes(tmp_path):
        weight = weighs.weigh(a_game(tmp_path))
        expect(weight.total).to_equal(
            weighs.SYSTEM + weighs.X + weighs.UV + weighs.ENGINE + weighs.SCREEN
        )

    def it_names_a_picture_bigger_than_the_largest_display(tmp_path):
        game = a_game(tmp_path)
        path = picture(game, "flag", 160, 80)
        picture(game, "small", 40, 20)
        (lighter,) = weighs.weigh(game).lighter
        expect((lighter.path, lighter.now, lighter.to)).to_equal((path, (160, 80), (80, 40)))
        expect(lighter.saves).to_equal((160 * 80 - 80 * 40) * 8)

    def it_wants_twice_the_size_for_a_hidpi_display(tmp_path):
        displays = "displays:\n  main:\n    width: 80\n    height: 40\n    is_hidpi: true\n"
        game = a_game(tmp_path, displays)
        picture(game, "flag", 160, 80)
        expect(weighs.weigh(game).lighter).to_equal([])

    def it_leaves_vuk_mes_artwork_out(tmp_path):     # the displays don't load it
        game = a_game(tmp_path)
        picture(game, "playfield", 400, 800)
        weight = weighs.weigh(game)
        expect(weight.lighter).to_equal([])
        expect(weight.parts[3].size).to_equal(0)

    def it_trims_a_picture_to_the_size_its_drawn(tmp_path):
        from PIL import Image

        game = a_game(tmp_path)
        path = picture(game, "flag", 160, 80)
        weight = weighs.weigh(game, is_trimming=True)
        with Image.open(path) as trimmed:
            expect(trimmed.size).to_equal((80, 40))
        expect(weight.lighter).to_equal([])


def describe_its_videos():
    def it_counts_each_videos_ffmpeg_and_the_pictures_it_holds_ahead(tmp_path):
        game = a_game(tmp_path)
        video(game, "intro", 80, 40)
        pixels = 80 * 40
        expected = weighs.FFMPEG + pixels * weighs.FFMPEG_PIXEL
        expected += weighs.AHEAD * pixels * weighs.VIDEO_PIXEL
        expect(part(weighs.weigh(game), "videos").size).to_equal(expected)

    def it_names_a_video_bigger_than_the_largest_display(tmp_path):
        game = a_game(tmp_path)
        path = video(game, "intro", 160, 80)
        (lighter,) = weighs.weigh(game).lighter
        expect((lighter.path, lighter.is_video, lighter.to)).to_equal((path, True, (80, 40)))

    def it_trims_a_video_with_ffmpeg_in_its_place(tmp_path, monkeypatch):
        game = a_game(tmp_path)
        path = video(game, "intro", 160, 80)
        ran = []

        def ffmpeg(command, check):
            ran.append(command)
            Path(command[-1]).write_bytes(mp4(80, 40))      # what ffmpeg would write

        monkeypatch.setattr(weighs.decode, "ffmpeg_command", lambda: "ffmpeg")
        monkeypatch.setattr(weighs.subprocess, "run", ffmpeg)
        weighs.weigh(game, is_trimming=True)
        expect(ran[0]).to_contain("scale=80:40")
        expect(weighs.videos.size(path)).to_equal((80, 40))
        expect(list(path.parent.iterdir())).to_equal([path])


def describe_its_sounds():
    def it_counts_a_sound_decoded(tmp_path, monkeypatch):
        game = a_game(tmp_path)
        path = sound(game, "chime", 2)
        monkeypatch.setattr(weighs.decode, "duration", lambda file: 2.0)   # ffmpeg's, without it
        weight = weighs.weigh(game)
        held = round(2 * decode.BYTES_PER_SECOND)
        expect(part(weight, "sounds").size).to_equal(held)
        expect(weight.sounds).to_equal([(held, str(path))])


def describe_its_report():
    def it_says_what_it_takes_and_the_computer_it_wants(tmp_path):
        said = weighs.report(weighs.weigh(a_game(tmp_path)), "Grand Prix")
        expect(said).to_contain("On vukery-os, Grand Prix takes about")
        expect(said).to_contain("A computer with 1 GB holds it comfortably")
        expect(said).to_contain("Every picture and video is the size it's drawn at")

    def it_lists_what_would_make_it_lighter(tmp_path):
        game = a_game(tmp_path)
        picture(game, "flag", 160, 80)
        said = weighs.report(weighs.weigh(game), "Grand Prix")
        expect(said).to_contain("flag.png 160x80 → 80x40")
        expect(said).to_contain("vuk what weighs --trim makes them so")

    def it_says_when_no_computer_holds_it(tmp_path):
        heavy = weighs.Weight([weighs.Part("pictures", 9 * weighs.GB, "")], [], [])
        expect(weighs.report(heavy, "it")).to_contain("More than 8 GB")


def describe_fitting():
    def it_keeps_the_shape():
        expect(weighs.fit((1620, 971), (800, 480))).to_equal((800, 480))
        expect(weighs.fit((1280, 720), (800, 480), even=True)).to_equal((800, 450))

    def it_never_makes_one_bigger():
        expect(weighs.fit((40, 20), (800, 480))).to_equal((40, 20))


def describe_the_computer_it_wants():
    def it_leaves_a_quarter_of_its_memory_to_spare():
        expect(weighs.computer(700 * MB)).to_equal(1)
        expect(weighs.computer(800 * MB)).to_equal(2)

    def it_says_when_nothing_holds_it():
        expect(weighs.computer(7 * weighs.GB)).to_be_none()
