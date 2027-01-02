"""Config: shared files, environments, and what's refused."""

import pytest

from tests.helpers import basic_machine
from vukery.core.config import environment, load_game_config
from vukery.core.errors import ConfigError
from vukery.testing import expect


def describe_config():
    def describe_environments():
        def it_reads_vuk_env(monkeypatch):
            monkeypatch.setenv("VUK_ENV", "production")
            expect(environment()).to_equal("production")

        def it_refuses_an_environment_it_doesnt_know(monkeypatch):
            monkeypatch.setenv("VUK_ENV", "staging")
            with pytest.raises(ConfigError, match="VUK_ENV must be one of"):
                environment()

        def it_merges_a_folder_of_environment_files(tmp_path):
            folder = basic_machine(
                tmp_path,
                files={
                    "config/environments/test/game.yaml": "game: {balls_per_game: 5}\n",
                    "config/environments/test/more.yaml": "game: {max_players: 2}\n",
                },
            )
            game = load_game_config(folder, "test").section("game")
            expect((game["balls_per_game"], game["max_players"])).to_equal((5, 2))

        def it_refuses_a_file_and_a_folder_for_the_same_environment(tmp_path):
            folder = basic_machine(
                tmp_path,
                files={
                    "config/environments/test.yaml": "game: {}\n",
                    "config/environments/test/game.yaml": "game: {}\n",
                },
            )
            with pytest.raises(ConfigError, match="not both"):
                load_game_config(folder, "test")

        def it_needs_a_hardware_platform_in_production(tmp_path):
            with pytest.raises(ConfigError, match="production needs hardware: platform:"):
                # read when used
                _ = load_game_config(basic_machine(tmp_path), "production").platform

    def describe_what_it_refuses():
        def it_explains_broken_yaml(tmp_path):
            folder = basic_machine(tmp_path, files={"config/broken.yaml": "switches: [\n"})
            with pytest.raises(ConfigError, match="broken.yaml"):
                load_game_config(folder, "test")

        def it_points_game_logic_to_modes(tmp_path):
            folder = basic_machine(tmp_path, files={"config/logic.yaml": "variable_player: {}\n"})
            with pytest.raises(ConfigError, match="that's game logic"):
                load_game_config(folder, "test")

        def it_names_sections_it_doesnt_support(tmp_path):
            folder = basic_machine(tmp_path, files={"config/later.yaml": "shots: {}\n"})
            with pytest.raises(ConfigError, match="doesn't support \\(yet\\): shots"):
                load_game_config(folder, "test")

        def it_says_where_each_mpf_section_goes(tmp_path):
            folder = basic_machine(tmp_path, files={"config/later.yaml": "shakers: {}\n"})
            with pytest.raises(ConfigError, match="#every-mpf-section"):
                load_game_config(folder, "test")

        @pytest.mark.parametrize("section", ["hardware", "game", "media"])
        def it_names_settings_a_section_doesnt_know(tmp_path, section):
            folder = basic_machine(
                tmp_path,
                files={"config/extra.yaml": f"{section}:\n  colour: red\n"},
            )
            with pytest.raises(ConfigError, match=f"{section}: unknown setting\\(s\\): colour"):
                load_game_config(folder, "test")

        def it_names_settings_a_player_variable_doesnt_know(tmp_path):
            folder = basic_machine(
                tmp_path,
                files={
                    "config/extra.yaml": (
                        "player_vars:\n  lanes:\n    initial_value: 0\n    colour: red\n"
                    ),
                },
            )
            with pytest.raises(
                ConfigError,
                match="player_vars: lanes: unknown setting\\(s\\): colour",
            ):
                load_game_config(folder, "test")

        def it_needs_a_platform_name(tmp_path):
            folder = basic_machine(
                tmp_path,
                files={"config/hardware.yaml": "hardware: {platform: [fast]}\n"},
            )
            with pytest.raises(ConfigError, match="expected a name"):
                _ = load_game_config(folder, "test").platform


def describe_the_games_name():
    def it_is_machine_name(tmp_path):
        named = {"name": "grand-prix"}
        folder = basic_machine(tmp_path, lambda config: config.update(machine=named))

        expect(load_game_config(folder, "test").name).to_equal("grand-prix")

    def it_is_none_without_one(tmp_path):
        expect(load_game_config(basic_machine(tmp_path), "test").name).to_be_none()

    def it_refuses_anything_but_a_name(tmp_path):
        folder = basic_machine(tmp_path, lambda config: config.update(machine={"name": 86}))

        with pytest.raises(ConfigError, match="machine: name: must be a name"):
            _ = load_game_config(folder, "test").name


def describe_yaml_values():
    from vukery.core import yaml_values as values

    @pytest.mark.parametrize(
        ("read", "says"),
        [
            (lambda: values.names(3, "lanes"), "lanes: expected a name or a list of names"),
            (lambda: values.mapping([1], "fast"), "fast: expected a mapping"),
            (lambda: values.yes_or_no("yes", "debug"), "debug: expected true or false"),
            (lambda: values.ms_time(True, "delay"), "delay: expected a time"),
            (lambda: values.ms_time("soon", "delay"), "'soon' isn't a time"),
            (lambda: values.ms_time([1], "delay"), "delay: expected a time"),
        ],
    )
    def it_explains_a_value_of_the_wrong_kind(read, says):
        with pytest.raises(ConfigError, match=says):
            read()

    def it_reads_names_from_a_list_or_a_line():
        expect(values.names(["a", 2])).to_equal(("a", "2"))
        expect(values.names("a, b,")).to_equal(("a", "b"))
        expect(values.names(None)).to_equal(())

    def it_reads_times_in_ms_or_seconds():
        expect(values.ms_time("1.5s")).to_equal(1.5)
        expect(values.ms_time("250")).to_equal(0.25)
        expect(values.ms_times(["1s", 500])).to_equal((1.0, 0.5))
        expect(values.ms_times(None)).to_equal(())

    def it_lets_an_unwired_device_go_by_its_name():
        expect(values.number_of("s_later", {"is_wired": False})).to_equal("s_later")
        expect(values.number_of("s_x", {})).to_equal("")
