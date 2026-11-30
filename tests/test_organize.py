"""vuk it --organize: each config section in its conventional file, comments and all."""

import textwrap

import pytest
import yaml

from vukery.cli import main
from vukery.core.config import CONFIG_FILE, CONFIG_FILES, SUPPORTED_SECTIONS, load_game_config
from vukery.core.errors import ConfigError
from vukery.organize import organize, segments
from vukery.testing import expect

ONE_FILE = """\
# combat: the whole machine in one file.

modes:
  - tilt

# the switches, by the board
switches:
  s_start:
    number: 0
# the left side
  s_left:
    number: 1

# --- coils ---

coils:
  c_kick:
    number: 0     # the kicker

game:
  balls_per_game: 3
"""


def _machine(tmp_path, files):
    folder = tmp_path / "combat"
    (folder / "config").mkdir(parents=True)
    for name, text in files.items():
        (folder / "config" / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / "config" / name).write_text(textwrap.dedent(text))
    return folder


def _read(folder, name):
    return (folder / "config" / name).read_text()


def describe_the_convention():
    def it_gives_every_section_a_file():
        expect(sorted(SUPPORTED_SECTIONS - set(CONFIG_FILE))).to_equal([])

    def it_gives_every_file_a_description():
        expect([file for file, (about, _) in CONFIG_FILES.items() if not about]).to_equal([])


def describe_organizing():
    def it_moves_each_section_to_its_file(tmp_path):
        folder = _machine(tmp_path, {"machine.yaml": ONE_FILE})
        done = organize(folder)
        expect(done.moved).to_equal([("switches", "machine.yaml", "switches.yaml"),
                                     ("coils", "machine.yaml", "coils.yaml"),
                                     ("game", "machine.yaml", "game.yaml")])
        expect(list(yaml.safe_load(_read(folder, "machine.yaml")))).to_equal(["modes"])

    def it_keeps_the_config_the_same(tmp_path):
        folder = _machine(tmp_path, {"machine.yaml": ONE_FILE})
        before = load_game_config(folder, "test").data
        organize(folder)
        expect(load_game_config(folder, "test").data).to_equal(before)

    def it_moves_the_comments_right_above_a_section_and_inside_it(tmp_path):
        folder = _machine(tmp_path, {"machine.yaml": ONE_FILE})
        organize(folder)
        expect(_read(folder, "switches.yaml")).to_contain(
            "# the switches, by the board\nswitches:\n  s_start:\n    number: 0\n"
            "# the left side\n  s_left:\n"
        )
        expect(_read(folder, "coils.yaml")).to_contain("    number: 0     # the kicker\n")

    def it_leaves_the_files_header_and_moves_a_banner_with_its_section(tmp_path):
        folder = _machine(tmp_path, {"machine.yaml": ONE_FILE})
        organize(folder)
        expect(_read(folder, "machine.yaml")).to_equal(
            "# combat: the whole machine in one file.\n\nmodes:\n  - tilt\n"
        )
        expect(_read(folder, "coils.yaml")).to_contain("# --- coils ---\n\ncoils:\n")

    def it_heads_a_new_file_with_what_goes_in_it(tmp_path):
        folder = _machine(tmp_path, {"machine.yaml": ONE_FILE})
        organize(folder)
        expect(_read(folder, "coils.yaml")).to_start_with(
            "# combat: coils, and the hardware rules that fire them: flippers and autofire coils.\n"
        )

    def it_adds_to_a_file_that_is_already_there(tmp_path):
        folder = _machine(
            tmp_path,
            {
                "machine.yaml": ONE_FILE,
                "coils.yaml": "# mine\nflippers:\n  left:\n    main_coil: c_kick\n",
            },
        )
        organize(folder)
        expect(_read(folder, "coils.yaml")).to_start_with("# mine\nflippers:\n")
        expect(list(yaml.safe_load(_read(folder, "coils.yaml")))).to_equal(["flippers", "coils"])

    def it_leaves_a_section_that_its_file_has_too(tmp_path):
        folder = _machine(
            tmp_path,
            {"machine.yaml": ONE_FILE, "switches.yaml": "switches:\n  s_other:\n    number: 9\n"},
        )
        done = organize(folder)
        expect(done.kept).to_equal([("switches", "machine.yaml", "switches.yaml")])
        expect(yaml.safe_load(_read(folder, "machine.yaml"))).to_contain("switches")

    def it_removes_a_file_left_with_nothing(tmp_path):
        folder = _machine(
            tmp_path,
            {
                "machine.yaml": "modes: []\n",
                "stuff.yaml": "# odds and ends\nlights:\n  l_one:\n    number: 0\n",
            },
        )
        done = organize(folder)
        expect(done.removed).to_equal(["stuff.yaml"])
        expect((folder / "config" / "stuff.yaml").exists()).to_be_false()

    def it_does_nothing_when_everything_is_in_place(tmp_path):
        folder = _machine(tmp_path, {"machine.yaml": ONE_FILE})
        organize(folder)
        again = organize(folder)
        expect(again.moved).to_equal([])

    def it_leaves_the_environments_alone(tmp_path):
        folder = _machine(
            tmp_path,
            {
                "machine.yaml": ONE_FILE,
                "environments/production.yaml": "switches:\n  s_start:\n    number: io-0\n",
            },
        )
        organize(folder)
        expect(_read(folder, "environments/production.yaml")).to_equal(
            "switches:\n  s_start:\n    number: io-0\n"
        )

    def it_changes_nothing_if_the_config_would_change(tmp_path):
        # YAML keeps the last
        twice = "modes: []\ngame:\n  balls_per_game: 3\ngame:\n  max_players: 2\n"
        folder = _machine(tmp_path, {"machine.yaml": twice})
        with pytest.raises(ConfigError, match="wouldn't stay the same"):
            organize(folder)
        expect(_read(folder, "machine.yaml")).to_equal(twice)
        expect((folder / "config" / "game.yaml").exists()).to_be_false()

    def it_needs_a_machine_folder(tmp_path):
        with pytest.raises(ConfigError, match="isn't a machine folder"):
            organize(tmp_path)


def describe_reading_a_file():
    def it_tells_sections_from_what_lies_between():
        parts = segments(ONE_FILE)
        # None: the header, blank lines, the banner
        expect([part.section for part in parts]).to_equal(
            # the banner: coils' own
            [None, "modes", None, "switches", None, "coils", None, "game"]
        )


def describe_vuk_it_organize():
    def it_says_what_it_moved(tmp_path, capsys):
        folder = _machine(tmp_path, {"machine.yaml": ONE_FILE})
        expect(main(["-C", str(folder), "it", "--organize"])).to_equal(0)
        expect(capsys.readouterr().out).to_contain(
            "move  switches  config/machine.yaml → config/switches.yaml"
        )
        expect(main(["-C", str(folder), "it", "--organize"])).to_equal(0)
        expect(capsys.readouterr().out).to_contain("already in its file")

    def it_is_given_alone(tmp_path, capsys):
        folder = _machine(tmp_path, {"machine.yaml": ONE_FILE})
        expect(main(["-C", str(folder), "it", "combat", "--organize"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("give it alone")
