"""vuk it NAME: a new machine folder that plays and passes its own specs."""

import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from vukery import __version__
from vukery.cli import main
from vukery.core.errors import ConfigError
from vukery.generator import create_machine, set_font
from vukery.testing import GameRig, expect


@pytest.fixture
def made(tmp_path):
    folder = tmp_path / "my-machine"
    return folder, create_machine(folder)


def describe_vuk_it():
    def it_creates_a_complete_machine_folder(made):
        folder, created = made
        for path in (
            "config/machine.yaml",
            "config/dashboard.yaml",
            "config/environments/development.yaml",
            "config/environments/production.yaml",
            "modes/base/mode.py",
            "modes/vukery/README.md",
            "tests/test_my_machine.py",
            "pyproject.toml",
            "README.md",
            "AGENTS.md",
            "CLAUDE.md",
            ".gitignore",
            ".python-version",
            "assets/sounds/.gitkeep",
            "assets/images/.gitkeep",
            "assets/videos/.gitkeep",
            "assets/shaders/.gitkeep",
            "assets/fonts/.gitkeep",
            "config/switches.yaml",
            "config/coils.yaml",
            "config/playfield.yaml",
            "config/game.yaml",
            "config/keyboard.yaml",
        ):
            expect((folder / path).is_file()).to_be_true()
        expect(len(created)).to_equal(23)

    def it_links_claude_md_to_agents_md(made):
        folder, _ = made
        expect((folder / "CLAUDE.md").is_symlink()).to_be_true()
        expect((folder / "CLAUDE.md").readlink()).to_equal(Path("AGENTS.md"))

    def it_passes_its_own_ruff_check(made):
        folder, _ = made
        ruff = Path(sys.executable).parent / "ruff"
        result = subprocess.run(
            [str(ruff), "check", "."],
            cwd=folder,
            capture_output=True,
            text=True,
            check=False,
        )

        expect(result.stdout).to_contain("All checks passed")

    def it_keeps_each_config_section_in_its_file(made):
        folder, _ = made
        machine = yaml.safe_load((folder / "config" / "machine.yaml").read_text())
        expect(list(machine)).to_equal(["modes"])
        expect(list(yaml.safe_load((folder / "config" / "coils.yaml").read_text()))).to_equal(
            ["coils", "flippers", "autofire_coils"]
        )
        expect((folder / "config" / "switches.yaml").read_text()).to_start_with(
            "# my-machine: switches"
        )

    def it_fills_in_the_name_and_pins_this_vukery(made):
        folder, created = made
        for path in created:
            expect((folder / path).read_text()).not_to_contain("{{")  # path
        expect((folder / "pyproject.toml").read_text()).to_contain(f"vukery@v{__version__}")
        expect((folder / "pyproject.toml").read_text()).to_contain('name = "my-machine"')

    def it_makes_a_machine_that_plays(made):
        folder, _ = made
        game = GameRig(folder)
        try:
            game.start_game()
            game.switch("s_target")
            expect(game.player.score).to_equal(1000)
        finally:
            game.stop()

    def it_makes_a_machine_whose_own_specs_pass(made):
        folder, _ = made
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
            cwd=folder,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        expect(result.returncode).to_equal(0)  # result.stdout + result.stderr
        expect(result.stdout).to_contain("passed")

    def describe_in_a_folder_with_files():                  # a game moving from MPF
        def it_adds_what_isnt_there_and_keeps_what_is(tmp_path):
            folder = tmp_path / "combat"
            folder.mkdir()
            (folder / "README.md").write_text("mine")

            created = create_machine(folder)

            expect((folder / "README.md").read_text()).to_equal("mine")
            expect(Path("README.md") in created).to_be_false()
            expect((folder / "config" / "machine.yaml").is_file()).to_be_true()

        def it_keeps_its_own_config_and_leaves_out_the_example(tmp_path):
            folder = tmp_path / "combat"
            (folder / "config").mkdir(parents=True)
            (folder / "config" / "config.yaml").write_text("switches: {}\n")

            created = create_machine(folder)

            config = sorted(path.name for path in (folder / "config").iterdir())
            expect(config).to_equal(["config.yaml"])
            expect((folder / "modes" / "base").exists()).to_be_false()
            expect((folder / "tests").exists()).to_be_false()
            expect(Path("pyproject.toml") in created).to_be_true()
            expect((folder / "CLAUDE.md").is_symlink()).to_be_true()

        def it_wont_make_a_machine_of_a_machine(tmp_path):
            create_machine(tmp_path / "combat")
            with pytest.raises(ConfigError, match="a vukery machine already"):
                create_machine(tmp_path / "combat")

        def it_is_vuk_it_dot_in_the_folder(tmp_path, capsys):
            folder = tmp_path / "combat"
            folder.mkdir()
            (folder / "README.md").write_text("mine")
            expect(main(["-C", str(folder), "it", "."])).to_equal(0)
            expect(capsys.readouterr().out).to_contain("keep    what was there: README.md")
            expect((folder / "pyproject.toml").is_file()).to_be_true()

    def it_rejects_names_that_dont_make_good_folders(tmp_path):
        with pytest.raises(ConfigError, match="isn't a good machine name"):
            create_machine(tmp_path / "My Game")

    def it_is_the_vuk_it_command(tmp_path, capsys):
        expect(main(["-C", str(tmp_path), "it", "combat"])).to_equal(0)
        out = capsys.readouterr().out
        expect(out).to_contain("create  config/machine.yaml")
        expect(out).to_contain("  vuk me ")
        expect((tmp_path / "combat" / "tests" / "test_combat.py").is_file()).to_be_true()

    def it_asks_for_a_name_when_none_is_given(tmp_path, capsys, monkeypatch):
        answers = iter(["", "grand-prix"])  # an empty answer asks again
        monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
        expect(main(["-C", str(tmp_path), "it"])).to_equal(0)
        expect((tmp_path / "grand-prix" / "config" / "machine.yaml").is_file()).to_be_true()

    def it_stops_if_no_name_ever_comes(tmp_path, capsys, monkeypatch):
        def no_input(prompt):
            raise EOFError

        monkeypatch.setattr("builtins.input", no_input)
        expect(main(["-C", str(tmp_path), "it"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("no name given")


def describe_setting_the_font():
    FONTS = ["DejaVu Sans", "Ubuntu"]   # what this "computer" has

    @pytest.fixture
    def machine(tmp_path):
        create_machine(tmp_path / "combat")
        return tmp_path / "combat"

    def _config(machine):
        return (machine / "config" / "machine.yaml").read_text()

    def it_adds_media_yaml_when_no_file_has_media(machine):
        before = _config(machine)
        path, _ = set_font(machine, "Ubuntu", system=FONTS)
        expect(path).to_equal(machine / "config" / "media.yaml")
        expect(path.read_text()).to_end_with("\nmedia:\n  font: Ubuntu\n")
        expect(_config(machine)).to_equal(before)

    def it_changes_the_file_that_has_media(machine):
        (machine / "config" / "media.yaml").write_text(
            "displays:\n  main:\n    width: 800\n    height: 480\nmedia:\n  font: Old\n"
        )
        set_font(machine, "Ubuntu", system=FONTS)
        expect((machine / "config" / "media.yaml").read_text()).to_end_with(
            "media:\n  font: Ubuntu\n"
        )

    def it_changes_only_the_font_line_keeping_its_comment(machine):
        path = machine / "config" / "machine.yaml"
        path.write_text(
            "# mine\nmedia:\n    volume: 0.5   # loud\n    font: Old    # every text\n"
            "\ngame:\n  balls_per_game: 3\n"
        )
        set_font(machine, "DejaVu Sans", system=FONTS)
        expect(_config(machine)).to_equal(
            "# mine\nmedia:\n    volume: 0.5   # loud\n    font: DejaVu Sans    # every text\n"
            "\ngame:\n  balls_per_game: 3\n"
        )

    def it_adds_the_font_to_a_media_section_without_one(machine):
        path = machine / "config" / "machine.yaml"
        path.write_text(
            "media:   # sound and pictures\n  volume: 0.5\ngame:\n  balls_per_game: 3\n"
        )
        set_font(machine, "Ubuntu", system=FONTS)
        expect(_config(machine)).to_equal(
            "media:   # sound and pictures\n  font: Ubuntu\n  volume: 0.5\n"
            "game:\n  balls_per_game: 3\n"
        )

    def it_takes_a_machines_own_font_and_quotes_what_yaml_needs(machine):
        (machine / "assets" / "fonts" / "Big: Bold.ttf").write_bytes(b"")
        path, _ = set_font(machine, "Big: Bold", system=FONTS)
        expect(path.read_text()).to_contain('  font: "Big: Bold"\n')

    def it_refuses_a_font_it_cant_find_and_suggests_one(machine):
        with pytest.raises(
            ConfigError,
            match="'ubuntu' isn't in assets/fonts/ or on this computer. Did you mean 'Ubuntu'",
        ):
            set_font(machine, "ubuntu", system=FONTS)
        with pytest.raises(ConfigError, match="vuk what fonts lists"):
            set_font(machine, "Comic", system=FONTS)

    def it_needs_a_machine_folder(tmp_path):
        with pytest.raises(ConfigError, match="isn't a machine folder"):
            set_font(tmp_path, "Ubuntu", system=FONTS)

    def it_names_an_environment_that_sets_its_own(machine):
        (machine / "config" / "environments" / "production.yaml").write_text(
            "media:\n  font: Old\n"
        )
        _, overrides = set_font(machine, "Ubuntu", system=FONTS)
        expect(overrides).to_equal([machine / "config" / "environments" / "production.yaml"])

    def it_is_vuk_it_with_font(machine, capsys, monkeypatch):
        monkeypatch.setattr("vukery.media.fonts.system_fonts", lambda folders=None: FONTS)
        expect(main(["-C", str(machine), "it", "--font", "Ubuntu"])).to_equal(0)
        expect(capsys.readouterr().out).to_contain(
            "change  config/media.yaml  (media: font: Ubuntu)"
        )
        expect(main(["-C", str(machine.parent), "it", "fallout", "--font", "Ubuntu"])).to_equal(0)
        expect((machine.parent / "fallout" / "config" / "media.yaml").read_text()).to_contain(
            "font: Ubuntu",
        )
