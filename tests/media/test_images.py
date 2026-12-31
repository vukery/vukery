"""Images: Image actors from assets/images/, their sizes, placement, and how they're drawn."""

import logging
import struct
import sys
import zlib
from types import SimpleNamespace

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.mc.app import ImageBook
from vukery.mc.state import DrawImage, MediaState, image_box
from vukery.media import images
from vukery.media.scenes import Image, Scene, Text, images_in
from vukery.testing import GameRig, expect


def png(width: int, height: int) -> bytes:
    """A tiny, real PNG (black)."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    rows = b"".join(b"\x00" + bytes(3 * width) for _ in range(height))
    return (
        images.PNG
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def jpeg(width: int, height: int, frame: int = 0xC0) -> bytes:
    """The start of a JPEG: an APP0 segment, then the frame header that holds its size."""
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + bytes(9)
    sof = bytes((0xFF, frame)) + struct.pack(">HBHHB", 11, 8, height, width, 1) + bytes(3)
    return b"\xff\xd8" + app0 + sof + b"\xff\xd9"


def describe_reading_image_files():
    def it_reads_a_pngs_size(tmp_path):
        (tmp_path / "a.png").write_bytes(png(40, 20))
        expect(images.size(tmp_path / "a.png")).to_equal((40, 20))

    @pytest.mark.parametrize("frame", [0xC0, 0xC2])   # baseline and progressive
    def it_reads_a_jpegs_size(tmp_path, frame):
        (tmp_path / "a.jpg").write_bytes(jpeg(1920, 1080, frame))
        expect(images.size(tmp_path / "a.jpg")).to_equal((1920, 1080))

    def it_reads_nothing_from_a_file_that_isnt_an_image(tmp_path):
        (tmp_path / "a.png").write_bytes(b"not an image")
        (tmp_path / "b.jpg").write_bytes(b"\xff\xd8\x00")
        expect(images.size(tmp_path / "a.png")).to_be_none()
        expect(images.size(tmp_path / "b.jpg")).to_be_none()
        expect(images.size(tmp_path / "missing.png")).to_be_none()

    def it_reads_the_built_in_artwork():   # the dashboard's own playfield and backbox are JPEGs
        from vukery.core.assets import BUILT_IN

        expect(images.size(BUILT_IN / "playfield.jpg")).not_to_be_none()


def describe_a_machines_images():
    def it_names_them_by_file_name_with_their_size(tmp_path):
        folder = tmp_path / "assets" / "images"
        folder.mkdir(parents=True)
        (folder / "attract.png").write_bytes(png(16, 9))
        (folder / "notes.txt").write_text("not an image")
        expect(images.to_data(tmp_path)).to_equal(
            {
                "attract": {
                    "file": str(folder / "attract.png"),
                    "width": 16,
                    "height": 9,
                    "is_artwork": False,
                },
            }
        )

    def it_marks_vuk_mes_artwork(tmp_path):     # the displays load it only if a scene shows it
        folder = tmp_path / "assets" / "images"
        folder.mkdir(parents=True)
        (folder / "playfield.png").write_bytes(png(10, 20))
        expect(images.to_data(tmp_path)["playfield"]["is_artwork"]).to_be_true()

    def it_finds_them_in_folders_too_by_file_name(tmp_path):
        folder = tmp_path / "assets" / "images" / "portraits"
        folder.mkdir(parents=True)
        (folder / "ace.png").write_bytes(png(4, 4))
        expect(images.to_data(tmp_path)["ace"]["file"]).to_equal(str(folder / "ace.png"))

    def it_refuses_two_of_one_name(tmp_path):
        for inside in ("codex", "backgrounds"):
            folder = tmp_path / "assets" / "images" / inside
            folder.mkdir(parents=True)
            (folder / "popup.png").write_bytes(png(4, 4))
        with pytest.raises(ConfigError, match="two files named 'popup'"):
            images.to_data(tmp_path)

    def it_leaves_out_one_it_cant_read(tmp_path):   # unless a scene shows it (below)
        folder = tmp_path / "assets" / "images"
        folder.mkdir(parents=True)
        (folder / "broken.png").write_bytes(b"nope")
        expect(images.to_data(tmp_path)).to_equal({})


def describe_the_image_actor():
    def it_is_data_with_only_the_sizes_it_was_given():
        expect(Image("logo", y=0.7, width=0.5).to_data()).to_equal(
            {"type": "image", "image": "logo", "x": 0.5, "y": 0.7, "width": 0.5}
        )

    def it_moves_like_any_actor():
        data = Image("logo").enters("left").blinks(every=0.2).to_data()
        expect(data["enter"]).to_equal({"side": "left", "seconds": 0.3})
        expect(data["blink"]["every"]).to_equal(0.2)

    def it_refuses_what_isnt_an_image():
        with pytest.raises(ConfigError, match="An image is a name"):
            Image("")
        with pytest.raises(ConfigError, match="width must be above 0"):
            Image("logo", width=0)

    def it_is_found_in_nested_scenes():
        scene = Scene(Image("a"), Text("x"), Scene(Image("b")).placed(width=0.5)).to_data()
        expect(images_in(scene)).to_equal({"a", "b"})


def describe_placing_an_image():
    WIDE = (1600, 900)   # 16:9 pixels

    def it_fills_as_much_as_it_can_in_proportion():
        # same shape: fills it
        expect(image_box({}, (1.0, 1.0), WIDE, 16 / 9)).to_equal((1.0, 1.0))
        # a squarer display
        w, h = image_box({}, (1.0, 1.0), WIDE, 4 / 3)
        expect((w, round(h, 4))).to_equal((1.0, 0.75))
        # square, on a wide one
        w, h = image_box({}, (1.0, 1.0), (100, 100), 2.0)
        expect((w, h)).to_equal((0.5, 1.0))

    def it_follows_its_proportions_from_one_size():
        expect(image_box({"width": 0.5}, (1.0, 1.0), WIDE, 16 / 9)).to_equal((0.5, 0.5))
        expect(image_box({"height": 0.5}, (1.0, 1.0), (100, 100), 2.0)).to_equal((0.25, 0.5))

    def it_stretches_to_both_sizes():
        expect(image_box({"width": 0.4, "height": 0.9}, (0.5, 1.0), WIDE, 16 / 9)).to_equal(
            (0.2, 0.9)
        )

    def it_is_placed_in_its_scene_on_the_display():
        state = MediaState()
        scene = Scene(
            Image("logo", x=0.25),
            Scene(Image("logo")).placed(x=0.75, width=0.5),
        ).to_data()
        state.apply(
            {
                "type": "welcome",
                "displays": {"main": {"width": 800, "height": 400}},
                "scenes": {"s": scene},
                "showing": {"main": "s"},
                "images": {"logo": {"file": "/m/logo.png", "width": 200, "height": 100}},
            }
        )
        expect(state.pictures("main")).to_equal(
            [DrawImage("logo", 0.25, 0.5, 1.0, 1.0), DrawImage("logo", 0.75, 0.5, 0.5, 0.5)]
        )

    def describe_a_name_with_live_values():
        def _state():
            state = MediaState()
            fuel = Scene(Image("fuel-{player.fuel}")).to_data()
            state.apply(
                {
                    "type": "welcome",
                    "displays": {"main": {"width": 800, "height": 400}},
                    "scenes": {"s": fuel},
                    "showing": {"main": "s"},
                    "images": {
                        "fuel-0": {"file": "/m/fuel-0.png", "width": 200, "height": 100},
                        "fuel-1": {"file": "/m/fuel-1.png", "width": 100, "height": 100},
                    },
                }
            )
            state.apply({"type": "turn", "number": 1})
            return state

        def it_follows_the_value():
            state = _state()
            state.apply({"type": "player", "number": 1, "vars": {"fuel": 0}})
            expect(state.pictures("main")).to_equal([DrawImage("fuel-0", 0.5, 0.5, 1.0, 1.0)])

            state.apply({"type": "player", "number": 1, "vars": {"fuel": 1}})
            expect(state.pictures("main")).to_equal([DrawImage("fuel-1", 0.5, 0.5, 0.5, 1.0)])

        def it_draws_nothing_without_an_image_for_it():
            state = _state()
            expect(state.pictures("main")).to_equal([])

            state.apply({"type": "player", "number": 1, "vars": {"fuel": 7}})
            expect(state.pictures("main")).to_equal([])


def describe_images_in_a_game():
    def _machine(tmp_path, shows="logo"):
        folder = basic_machine(
            tmp_path,
            example="display",
            files={
                "modes/start_screen/scenes.py": f"""
            from vukery.media.scenes import Image, Scene, Text, scene


            @scene
            def start_screen():
                return Scene(Image("{shows}"), Text("PRESS START"))
        """
            },
        )
        (folder / "assets" / "images" / "logo.png").write_bytes(png(20, 12))
        return folder

    def it_shows_them_and_tells_media_controllers_about_them(tmp_path):
        rig = GameRig(_machine(tmp_path))
        try:
            expect(rig.images()).to_equal(["logo"])
            expect(rig.display.images["logo"]["width"]).to_equal(20)
        finally:
            rig.stop()

    def it_stands_in_for_an_image_it_doesnt_have_outside_production(tmp_path, caplog):
        with caplog.at_level(logging.WARNING):
            rig = GameRig(_machine(tmp_path, shows="logos"))
        rig.stop()
        expect(caplog.text).to_contain("shows image 'logos', which isn't in assets/images/")

    def it_refuses_an_image_it_doesnt_have_in_production(tmp_path):
        with pytest.raises(ConfigError, match="shows image 'logos', which isn't in assets/images/"):
            images.check(tmp_path, {"logos"}, "Scene attract", will_stand_in=False)

    def it_takes_a_name_with_live_values_that_some_image_fits(tmp_path):
        rig = GameRig(_machine(tmp_path, shows="lo{player.ball}"))
        try:
            expect(rig.images()).to_equal([])    # no game: there's no ball yet
        finally:
            rig.stop()

    @pytest.mark.parametrize(
        ("name", "message"),
        [
            ("gauge-{player.ball}", "nothing in assets/images/ fits that"),
            ("logo-{player.ball", "which isn't a name"),
        ],
    )
    def it_refuses_a_name_with_live_values_that_none_fits(tmp_path, name, message):
        with pytest.raises(ConfigError, match=message):
            GameRig(_machine(tmp_path, shows=name))

    def it_refuses_a_scene_with_an_image_it_cant_read(tmp_path):
        folder = _machine(tmp_path, shows="broken")
        (folder / "assets" / "images" / "broken.png").write_bytes(b"nope")
        with pytest.raises(
            ConfigError,
            match="assets/images/broken.png isn't an image vukery can read",
        ):
            GameRig(folder)


def describe_the_media_controllers_images():
    def _state():
        state = MediaState()
        state.images = {"logo": {"file": "/m/logo.png", "width": 20, "height": 10}}
        return state

    def it_loads_each_image_once_placed_by_its_center():
        loaded = []

        def load(path):
            loaded.append(path)
            return SimpleNamespace(width=20, height=10, anchor_x=0, anchor_y=0)

        book = ImageBook(load=load)
        picture = book.image(_state(), "logo")
        expect(book.image(_state(), "logo")).to_be(picture)
        expect(loaded).to_equal(["/m/logo.png"])
        expect((picture.anchor_x, picture.anchor_y)).to_equal((10, 5))

    def it_loads_vuk_mes_artwork_only_once_its_shown():
        loaded = []

        def load(path):
            loaded.append(path)
            return SimpleNamespace(width=20, height=10, anchor_x=0, anchor_y=0)

        state = _state()
        state.images["playfield"] = {"file": "/m/playfield.png", "is_artwork": True}
        book = ImageBook(load=load)
        while book.load_next(state):
            pass
        expect(loaded).to_equal(["/m/logo.png"])

    def it_needs_no_screen_until_theres_a_picture(monkeypatch):
        # on Linux, importing this without a screen fails (as on GitHub, where specs run)
        monkeypatch.setitem(sys.modules, "pyglet.image", None)
        expect(ImageBook().load_next(MediaState())).to_be_false()

    def it_skips_one_that_wont_load(caplog):
        def broken(path):
            raise OSError("bad file")

        book = ImageBook(load=broken)
        expect(book.image(_state(), "logo")).to_be_none()
        expect(book.image(_state(), "nope")).to_be_none()
        expect(caplog.text).to_contain("didn't load: bad file")
        expect(caplog.text).to_contain("Image 'nope' isn't in assets/images/")


def describe_a_crossfade():
    class Clock:   # the media controller's, moved by hand
        time = 0.0

        def __call__(self):
            return self.time

    @pytest.fixture
    def clock():
        return Clock()

    @pytest.fixture
    def state(clock):
        scene = Scene(Image("flag-{countdown.number}", crossfade=1)).to_data()
        flags = {f"flag-{n}": {"file": "x.png", "width": 800, "height": 480} for n in (1, 2, 3)}
        state = MediaState(now=clock)
        state.apply(
            {
                "type": "welcome",
                "displays": {"main": {"width": 800, "height": 480}},
                "scenes": {"countdown": scene},
                "showing": {"main": "countdown"},
                "images": flags,
                "values": {"countdown": {"number": 3}},
            }
        )
        return state

    def _seen(state):
        return [(p.image, round(p.opacity, 2)) for p in state.pictures("main")]

    def _later(state, clock, seconds):
        """Drawn frame by frame, as a media controller does."""
        for _ in range(round(seconds / 0.05)):
            clock.time += 0.05
            _seen(state)
        return _seen(state)

    def _count(state, number):
        state.apply({"type": "values", "mode": "countdown", "values": {"number": number}})
        _seen(state)                               # the next frame, at once

    def it_fades_the_new_picture_in_over_the_old(state, clock):
        expect(_seen(state)).to_equal([("flag-3", 1)])
        _count(state, 2)
        expect(_later(state, clock, 0.5)).to_equal([("flag-3", 1), ("flag-2", 0.5)])
        expect(_later(state, clock, 0.5)).to_equal([("flag-2", 1)])

    def it_starts_with_the_picture_its_scene_comes_up_with(state, clock):
        expect(_seen(state)).to_equal([("flag-3", 1)])
        clock.time = 5                             # not drawn since: shown again, say
        _count(state, 1)
        expect(_seen(state)).to_equal([("flag-1", 1)])

    def it_refuses_seconds_that_arent_above_0():
        with pytest.raises(ConfigError, match="crossfade is seconds above 0"):
            Image("flag", crossfade=0)
