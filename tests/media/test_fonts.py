"""Fonts: system fonts and a machine's own, by name, for texts, scenes, modes and media: font:."""

import struct
from types import SimpleNamespace

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.mc.app import FontBook
from vukery.mc.paint import Face
from vukery.mc.state import MediaState
from vukery.media import fonts
from vukery.media.scenes import Scene, Text
from vukery.testing import expect


def font_file(*names: tuple[int, int, int, int, str]) -> bytes:
    """A font file holding only a name table: (platform, encoding, language, name ID, text)
    records."""
    records, strings = b"", b""
    for platform, encoding, language, name_id, text in names:
        raw = text.encode("mac_roman" if platform == 1 else "utf-16-be")
        records += struct.pack(">6H", platform, encoding, language, name_id, len(raw), len(strings))
        strings += raw
    table = struct.pack(">3H", 0, len(names), 6 + len(records)) + records + strings
    return (
        struct.pack(">IHHHH", 0x00010000, 1, 16, 0, 0)
        + struct.pack(">4sIII", b"name", 0, 28, len(table))
        + table
    )


def family(name: str) -> bytes:
    return font_file((3, 1, 0x409, 1, name))


def styled(weight: int, selection: int = 0) -> bytes:
    """A font file holding only an OS/2 table: its weight (100 to 900) and fsSelection bits."""
    table = bytearray(78)
    struct.pack_into(">H", table, 4, weight)
    struct.pack_into(">H", table, 62, selection)
    return (
        struct.pack(">IHHHH", 0x00010000, 1, 16, 0, 0)
        + struct.pack(">4sIII", b"OS/2", 0, 28, len(table))
        + bytes(table)
    )


def collection(*fonts_in_it: bytes) -> bytes:
    """A .ttc: each font's offsets moved along to where it lands in the file."""
    header = 12 + 4 * len(fonts_in_it)
    offsets, body = [], b""
    for data in fonts_in_it:
        at = header + len(body)
        offsets.append(at)
        tag, checksum, table, length = struct.unpack_from(">4sIII", data, 12)
        body += data[:12] + struct.pack(">4sIII", tag, checksum, table + at, length) + data[28:]
    return (
        b"ttcf"
        + struct.pack(">HHI", 1, 0, len(fonts_in_it))
        + struct.pack(f">{len(offsets)}I", *offsets)
        + body
    )


def describe_reading_font_files():
    def it_reads_the_family_name(tmp_path):
        (tmp_path / "a.ttf").write_bytes(family("Stencil Std"))
        expect(fonts.families(tmp_path / "a.ttf")).to_equal(["Stencil Std"])

    # "Helvetica Neue", not "Helvetica Neue Light"
    def it_prefers_the_typographic_family(tmp_path):
        (tmp_path / "a.ttf").write_bytes(
            font_file((3, 1, 0x409, 1, "Helvetica Neue Light"), (3, 1, 0x409, 16, "Helvetica Neue"))
        )
        expect(fonts.families(tmp_path / "a.ttf")).to_equal(["Helvetica Neue"])

    def it_prefers_english_then_mac_names(tmp_path):
        (tmp_path / "a.otf").write_bytes(
            font_file((3, 1, 0x40C, 1, "Français"), (1, 0, 0, 1, "Mac Name"))
        )
        expect(fonts.families(tmp_path / "a.otf")).to_equal(["Mac Name"])
        (tmp_path / "b.otf").write_bytes(
            font_file((1, 0, 0, 1, "Mac Name"), (3, 1, 0x409, 1, "English"))
        )
        expect(fonts.families(tmp_path / "b.otf")).to_equal(["English"])
        (tmp_path / "c.otf").write_bytes(
            font_file((3, 1, 0x40C, 1, "Français"), (2, 0, 0, 1, "ISO"))
        )
        expect(fonts.families(tmp_path / "c.otf")).to_equal(["Français"])

    def it_reads_every_family_in_a_collection(tmp_path):
        (tmp_path / "set.ttc").write_bytes(collection(family("One"), family("Two"), family("One")))
        expect(fonts.families(tmp_path / "set.ttc")).to_equal(["One", "Two"])

    def it_reads_nothing_from_a_file_that_isnt_a_font(tmp_path):
        (tmp_path / "bad.ttf").write_bytes(b"not a font")
        expect(fonts.families(tmp_path / "bad.ttf")).to_equal([])
        expect(fonts.families(tmp_path / "missing.ttf")).to_equal([])

    def it_reads_nothing_from_a_font_without_names(tmp_path):
        (tmp_path / "a.ttf").write_bytes(struct.pack(">IHHHH", 0x00010000, 0, 16, 0, 0))
        expect(fonts.families(tmp_path / "a.ttf")).to_equal([])


def describe_reading_a_fonts_weight_and_slant():
    @pytest.mark.parametrize(
        ("weight", "name"),
        [(700, "bold"), (400, "normal"), (500, "medium"), (100, "thin"), (950, "ultrabold")],
    )
    def it_reads_the_weight_as_pyglet_names_it(tmp_path, weight, name):
        (tmp_path / "a.ttf").write_bytes(styled(weight))
        expect(fonts.style(tmp_path / "a.ttf")).to_equal((name, False))

    def it_reads_whether_its_italic(tmp_path):
        (tmp_path / "a.ttf").write_bytes(styled(400, selection=0x0001))
        expect(fonts.style(tmp_path / "a.ttf")).to_equal(("normal", True))

    def it_takes_a_font_without_an_os2_table_as_normal_and_upright(tmp_path):
        (tmp_path / "a.ttf").write_bytes(family("Stencil Std"))
        expect(fonts.style(tmp_path / "a.ttf")).to_equal(("normal", False))

    def it_takes_a_file_it_cant_read_as_normal_and_upright(tmp_path):
        (tmp_path / "a.ttf").write_bytes(b"nope")
        expect(fonts.style(tmp_path / "a.ttf")).to_equal(("normal", False))
        expect(fonts.style(tmp_path / "gone.ttf")).to_equal(("normal", False))


def describe_system_fonts():
    def it_lists_every_family_in_the_font_folders_sorted(tmp_path):
        (tmp_path / "deep" / "er").mkdir(parents=True)
        (tmp_path / "deep" / "er" / "z.ttf").write_bytes(family("zebra"))
        (tmp_path / "a.otf").write_bytes(family("Apple"))
        (tmp_path / "hidden.ttf").write_bytes(family(".SF NS"))   # macOS's own, not for apps
        (tmp_path / "notes.txt").write_text("not a font")
        expect(fonts.system_fonts([tmp_path, tmp_path / "none"])).to_equal(["Apple", "zebra"])

    @pytest.mark.parametrize(
        ("platform", "folder"),
        [("darwin", "/Library/Fonts"), ("linux", "/usr/share/fonts")],
    )
    def it_knows_where_each_system_keeps_fonts(monkeypatch, platform, folder):
        monkeypatch.setattr(fonts.sys, "platform", platform)
        expect(any(str(f).endswith(folder) for f in fonts.system_font_folders())).to_be(True)


def describe_a_machines_own_fonts():
    def it_names_them_by_file_name(tmp_path):
        (tmp_path / "assets" / "fonts").mkdir(parents=True)
        (tmp_path / "assets" / "fonts" / "stencil.ttf").write_bytes(family("Stencil Std"))
        expect(fonts.to_data(tmp_path)).to_equal(
            {
                "stencil": {
                    "file": str(tmp_path / "assets" / "fonts" / "stencil.ttf"),
                    "family": "Stencil Std",
                    "weight": "normal",
                    "is_italic": False,
                }
            }
        )

    def it_refuses_one_it_cant_read(tmp_path):
        (tmp_path / "assets" / "fonts").mkdir(parents=True)
        (tmp_path / "assets" / "fonts" / "broken.ttf").write_bytes(b"nope")
        with pytest.raises(ConfigError, match="broken.ttf: not a font vukery can read"):
            fonts.to_data(tmp_path)


def describe_where_a_text_gets_its_font():
    def _fonts(scene, **welcome):
        state = MediaState()
        state.apply(
            {
                "type": "welcome",
                "displays": {"main": {}},
                "scenes": {"s": scene},
                "showing": {"main": "s"},
                **welcome,
            }
        )
        return [(t.text, t.font) for t in state.texts("main")]

    def it_uses_the_texts_own_then_its_scenes_then_media_font():
        scene = Scene(
            Text("own", font="Menlo"),
            Text("scene's"),
            Scene(Text("inner"), font="Courier").placed(),
            Scene(Text("outer")).placed(),
            font="Helvetica",
        ).to_data()
        expect(_fonts(scene, font="Times")).to_equal(
            [
                ("own", "Menlo"),
                ("scene's", "Helvetica"),
                ("inner", "Courier"),
                ("outer", "Helvetica"),
            ]
        )

    def it_uses_media_font_without_any_other():
        expect(_fonts(Scene(Text("x")).to_data(), font="Times")).to_equal([("x", "Times")])
        expect(_fonts(Scene(Text("x")).to_data())).to_equal([("x", None)])

    def it_explains_a_font_that_isnt_a_name():
        with pytest.raises(ConfigError, match="A font is a name"):
            Text("x", font="  ")
        with pytest.raises(ConfigError, match="A font is a name"):
            Scene(font=12)  # type: ignore[arg-type]

    def it_uses_the_modes_font_for_its_scenes(tmp_path):
        from vukery.testing import GameRig

        folder = basic_machine(
            tmp_path,
            example="display",
            edit=lambda c: c.setdefault("media", {}).update(font="Times"),
            files={
                "modes/start_screen/mode.py": """
            from vukery import Mode
            from vukery.media.scenes import Scene, Text, scene


            @scene
            def start_screen():
                return Scene(Text("PRESS START"), Text("FREE PLAY", font="Menlo"))


            @scene
            def credits():
                return Scene(Text("CREDITS"), font="Courier")


            class StartScreen(Mode):
                start_on = "reset_complete"
                is_game = False
                font = "stencil"
                scenes = (start_screen, credits)

                def mode_start(self, **_):
                    self.show_scene(start_screen)
        """
            },
        )
        (folder / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
        (folder / "assets" / "fonts" / "stencil.ttf").write_bytes(family("Stencil Std"))
        rig = GameRig(folder)
        expect([(t.text, t.font) for t in rig.display.texts("main")]).to_equal(
            [("PRESS START", "stencil"), ("FREE PLAY", "Menlo")]
        )
        # its own wins over the mode's
        expect(rig.display.scenes["credits"]["font"]).to_equal("Courier")
        expect(rig.display.font).to_equal("Times")
        expect(rig.display.fonts["stencil"]["family"]).to_equal("Stencil Std")
        rig.stop()

    def it_lets_a_built_in_mode_change_font():
        from vukery.modes import Tilt

        class StencilTilt(Tilt):
            font = "stencil"

        expect(StencilTilt.font).to_equal("stencil")


def describe_the_media_controllers_fonts():
    def _book(have=("Menlo", "Times")):
        added = []
        return FontBook(add_file=added.append, have_font=lambda name: name in have), added

    def _state(font=None):
        state = MediaState()
        state.font = font
        state.fonts = {
            "stencil": {"file": "/m/assets/fonts/stencil.ttf", "family": "Stencil Std"},
            "caslon": {
                "file": "/m/assets/fonts/caslon.ttf",
                "family": "Caslon Antique",
                "weight": "bold",
                "is_italic": False,
            },
        }
        return state

    def it_loads_a_machines_own_font_once_by_its_family():
        book, added = _book()
        state = _state()
        expect(book.face(state, "stencil")).to_equal(Face("Stencil Std"))
        expect(book.face(state, "stencil")).to_equal(Face("Stencil Std"))
        expect(added).to_equal(["/m/assets/fonts/stencil.ttf"])

    # fontconfig, asked for a bold-only font at a regular weight, picks another family
    def it_draws_a_machines_own_font_with_its_files_weight():
        book, _ = _book()
        expect(book.face(_state(), "caslon")).to_equal(Face("Caslon Antique", "bold"))
        expect(book.face(_state(font="caslon"), "Nope")).to_equal(Face("Caslon Antique", "bold"))

    def it_uses_a_system_font_by_name():
        book, _ = _book()
        expect(book.face(_state(), "Menlo")).to_equal(Face("Menlo"))
        expect(book.face(_state(), None)).to_equal(Face())

    def it_falls_back_to_media_font_then_the_default(caplog):
        book, _ = _book()
        expect(book.face(_state(font="Times"), "Nope")).to_equal(Face("Times"))
        expect(caplog.text).to_contain("Font 'Nope' isn't in assets/fonts/ or on this computer")
        expect(
            FontBook(add_file=print, have_font=lambda _: False).face(_state(font="Gone"), "Gone")
        ).to_equal(Face())

    def it_skips_media_font_for_the_default():
        book, _ = _book()
        expect(book.face(_state(font="stencil"), "default")).to_equal(Face())

    def it_falls_back_when_a_font_file_wont_load(caplog):
        def broken(path):
            raise OSError("bad file")

        book = FontBook(add_file=broken, have_font=lambda name: name == "Times")
        expect(book.face(_state(font="Times"), "stencil")).to_equal(Face("Times"))
        expect(caplog.text).to_contain("didn't load: bad file")


def describe_vuk_what_fonts():
    def it_lists_the_machines_fonts_then_the_systems(tmp_path, monkeypatch, capsys):
        from vukery.cli import main

        (tmp_path / "assets" / "fonts").mkdir(parents=True)
        (tmp_path / "assets" / "fonts" / "stencil.ttf").write_bytes(family("Stencil Std"))
        monkeypatch.setattr(fonts, "system_fonts", lambda: ["DejaVu Sans", "Ubuntu"])
        expect(main(["-C", str(tmp_path), "what", "fonts"])).to_equal(0)
        out = capsys.readouterr().out
        expect(out).to_contain("stencil    (Stencil Std)")
        expect(out).to_contain("Fonts on this computer (2):\n\nDejaVu Sans\nUbuntu\n")

    def it_counts_them_in_vuk_what(tmp_path, monkeypatch, capsys):
        from vukery.cli import main

        (tmp_path / "assets" / "fonts").mkdir(parents=True)
        (tmp_path / "assets" / "fonts" / "stencil.ttf").write_bytes(family("Stencil Std"))
        monkeypatch.setattr(fonts, "system_fonts", lambda: ["DejaVu Sans"])
        main(["-C", str(tmp_path), "what"])
        expect(capsys.readouterr().out).to_contain("Fonts: 1 on this computer, 1 in assets/fonts/")


def describe_vuk_what_screens():
    def it_numbers_the_screens_for_a_displays_screen_setting(monkeypatch, capsys):
        import pyglet.display  # the module itself: pyglet.display is a stand-in until then

        from vukery.cli import main

        screens = [
            SimpleNamespace(width=1920, height=1080, x=0, y=0),
            SimpleNamespace(width=1366, height=768, x=1920, y=0),
        ]
        monkeypatch.setattr(
            pyglet.display,
            "get_display",
            lambda: SimpleNamespace(get_screens=lambda: screens),
        )
        expect(main(["what", "screens"])).to_equal(0)
        expect(capsys.readouterr().out).to_equal(
            "screen: 0    1920x1080 at 0,0\nscreen: 1    1366x768 at 1920,0\n"
        )

    def it_explains_having_no_screen(monkeypatch, capsys):
        import pyglet.display  # the module itself: pyglet.display is a stand-in until then

        from vukery.cli import main

        def none():
            raise RuntimeError("no display")

        monkeypatch.setattr(pyglet.display, "get_display", none)
        expect(main(["what", "screens"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("try DISPLAY=:0")
