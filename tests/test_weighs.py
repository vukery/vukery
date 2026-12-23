"""vuk what weighs: a game's memory on vukery-os, from its assets, and what would lighten it."""

from tests.media.test_images import png
from vukery import weighs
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
