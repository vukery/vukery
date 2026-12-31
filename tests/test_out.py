"""vuk out: a table's maps, drawn from its design."""

import shutil
from pathlib import Path

from PIL import Image

from vukery import out
from vukery.cli import main
from vukery.testing import expect

COMETS = Path(__file__).parent / "table" / "comets_design.yaml"


def _game(tmp_path, design=None):
    table = tmp_path / "assets" / "table"
    table.mkdir(parents=True)
    if design:
        (table / "design.yaml").write_text(design)
    return tmp_path


def describe_vuk_out():
    def it_draws_each_levels_map_from_the_design(tmp_path, capsys):
        game = _game(tmp_path)
        shutil.copy(COMETS, game / "assets" / "table" / "design.yaml")
        expect(main(["-C", str(game), "out"])).to_equal(0)
        with Image.open(game / "assets" / "table" / "observatory.png") as drawn:
            expect(drawn.size).to_equal((400, 800))
        expect(capsys.readouterr().out).to_contain("drew assets/table/playfield.png")

    def it_says_when_theres_no_design(tmp_path, capsys):
        expect(main(["-C", str(_game(tmp_path)), "out"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("no assets/table/design.yaml")

    def it_says_whats_wrong_with_the_design(tmp_path, capsys):
        game = _game(tmp_path, "design: 1\nmagnets: {}\n")
        expect(main(["-C", str(game), "out"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("vuk out: design.yaml: not a section")


def describe_vuk_playground():
    def it_opens_the_editor_on_the_game(tmp_path, monkeypatch):
        opened = []
        monkeypatch.setattr(out, "_editor", lambda: lambda game: opened.append(game) or 0)
        expect(main(["-C", str(tmp_path), "playground"])).to_equal(0)
        expect(opened).to_equal([tmp_path])

    def it_says_how_to_get_the_editor_when_its_not_installed(tmp_path, monkeypatch, capsys):
        monkeypatch.setattr(out, "PLAYGROUND", "vukery.nothing_gives_this")
        expect(main(["-C", str(tmp_path), "playground"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("the editor is vukery-pg")
