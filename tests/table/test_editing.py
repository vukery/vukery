"""The table, edited in vuk me: flippers moved and aimed, ejects aimed, and saved."""

import math

import yaml

from tests.table.drawn import table
from vukery.media.arrangement import Arrangement, write_config
from vukery.media.table_file import table_file, write_table
from vukery.table.editor import Editor
from vukery.table.flipper import Flipper, FlipperShape
from vukery.table.play import Play
from vukery.table.setup import Device, Eject, Setup
from vukery.testing import expect


def _edited(section=None):
    flipper = Flipper("left_flipper", FlipperShape((0.3, 0.4), length=0.15, rest=-30, up=30))
    hole = Device("bd_hole", ("s_hole",), eject=Eject((0.5, 1.5), 270.0, 1.0))
    play = Play(table(flippers=[flipper]), Setup(flippers=[flipper], devices={"bd_hole": hole}))
    return Editor(play, section or {}), flipper


def _tip(degrees, length=0.15, pivot=(0.3, 0.4)):
    return (pivot[0] + length * math.cos(math.radians(degrees)),
            pivot[1] + length * math.sin(math.radians(degrees)))


def describe_editing_a_flipper():
    def it_moves_a_flipper_by_its_pivot():
        editor, flipper = _edited()
        expect(editor.grab(0.3, 0.4, is_shift=False)).to_be_true()
        editor.move(0.35, 0.5)
        expect(flipper.shape.pivot).to_equal((0.35, 0.5))
        expect(editor.section["flippers"]["left_flipper"]["pivot"]).to_equal([0.35, 0.25])

    def it_aims_a_flipper_at_rest_and_sets_its_length_by_its_tip():
        editor, flipper = _edited()
        editor.grab(*_tip(-30), is_shift=False)
        editor.move(*_tip(-40, length=0.2))
        expect((flipper.shape.rest, flipper.shape.length)).to_equal((-40.0, 0.2))
        expect(flipper.angle).to_equal(math.radians(-40))

    def it_aims_it_up_with_shift():
        editor, flipper = _edited()
        editor.grab(*_tip(30), is_shift=True)
        editor.move(*_tip(40))
        expect((flipper.shape.rest, flipper.shape.up)).to_equal((-30.0, 40.0))

    def it_keeps_what_else_the_section_said_of_it():
        editor, _ = _edited({"flippers": {"left_flipper": {"base": 0.03, "pivot": [0.3, 0.2]}}})
        editor.grab(0.3, 0.4, is_shift=False)
        editor.move(0.3, 0.42)
        expect(editor.section["flippers"]["left_flipper"]["base"]).to_equal(0.03)

    def it_takes_nothing_where_theres_no_handle():
        editor, _ = _edited()
        expect(editor.grab(0.8, 1.0, is_shift=False)).to_be_false()
        expect(editor.let_go()).to_be_false()


def describe_editing_an_eject():
    def it_aims_an_eject_by_its_arrow_its_length_the_speed():
        editor, _ = _edited()
        expect(editor.grab(0.5, 1.44, is_shift=False)).to_be_true()
        editor.move(0.62, 1.5)
        eject = editor.play.setup.devices["bd_hole"].eject
        expect((eject.angle, eject.speed)).to_equal((0.0, 2.0))
        expect(editor.section["devices"]["bd_hole"]["eject"]).to_equal({"angle": 0.0, "speed": 2.0})


FLIPPERS = {"flippers": {"left": {"pivot": [0.3, 0.2]}}}


def describe_saving_the_table():
    def it_saves_to_the_development_environment(tmp_path):
        expect(table_file(tmp_path)).to_equal(
            tmp_path / "config" / "environments" / "development.yaml")

    def it_saves_to_its_folder_for_one_kept_as_a_folder(tmp_path):
        (tmp_path / "config" / "environments" / "development").mkdir(parents=True)
        expect(table_file(tmp_path).name).to_equal("dashboard.yaml")

    def it_keeps_the_files_comments_and_other_settings(tmp_path):
        path = tmp_path / "development.yaml"
        path.write_text("# mine\nlogging:\n  level: info\ndashboard:\n  table: {}\n  x: 1\n")
        write_table(path, FLIPPERS)
        expect(path.read_text()).to_start_with("# mine\nlogging:\n  level: info\n")
        saved = yaml.safe_load(path.read_text())
        expect(saved["dashboard"]).to_equal({"table": FLIPPERS, "x": 1})

    def it_makes_the_file_if_theres_none(tmp_path):
        path = tmp_path / "environments" / "development.yaml"
        write_table(path, FLIPPERS)
        expect(yaml.safe_load(path.read_text())).to_equal({"dashboard": {"table": FLIPPERS}})

    def it_leaves_the_dashboards_own_file_alone(tmp_path):
        path = tmp_path / "dashboard.yaml"
        path.write_text("dashboard:\n  table: {flippers: {}}\nother: 1\n")
        write_config(path, Arrangement())
        saved = yaml.safe_load(path.read_text())
        expect((saved["dashboard"]["table"], saved["other"])).to_equal(({"flippers": {}}, 1))
