"""Logging: MPF's format, one file per environment, and on/off switches for every component."""

import gzip
import logging
import re
import subprocess
from pathlib import Path

import pytest
import yaml

from vukery import __version__
from vukery.core.errors import ConfigError
from vukery.core.log import (
    LoggingConfig,
    Logs,
    describe_game,
    game_name,
    get_logger,
    setup_logging,
)
from vukery.testing import expect

MPF_LINE = re.compile(
    r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} : (DEBUG|INFO|WARNING|ERROR) : [\w.]+ : .+$"
)


def config(text: str = "") -> LoggingConfig:
    return LoggingConfig.from_yaml(yaml.safe_load(text) or {})


# how the other specs find the logging: info, as it was before these
QUIET = LoggingConfig(level=logging.INFO)
IDENTITY = ("-c", "user.name=vukery", "-c", "user.email=vukery@example.com")


def _console() -> logging.Handler:
    (console,) = [
        handler
        for handler in logging.getLogger("vukery").handlers
        if type(handler) is logging.StreamHandler
    ]
    return console


def _git(folder: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(folder), *IDENTITY, *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


@pytest.fixture
def game_dir(tmp_path):
    folder = tmp_path / "grand-prix"
    folder.mkdir()
    (folder / "game.py").write_text("")
    _git(folder, "init", "--quiet")
    _git(folder, "add", "game.py")
    _git(folder, "commit", "--quiet", "-m", "start")
    yield folder
    setup_logging(QUIET, "test", log_dir=None, console=False)


@pytest.fixture
def log_file(tmp_path):
    def read() -> str:
        for handler in logging.getLogger("vukery").handlers:
            handler.flush()
        return (tmp_path / "development.log").read_text()

    read.dir = tmp_path
    yield read
    setup_logging(QUIET, "test", log_dir=None, console=False)


def describe_logging():
    def describe_the_log_file():
        def it_uses_mpfs_line_format(log_file):
            setup_logging(config(), "development", log_file.dir, console=False)
            get_logger("fast.net").info("Connected to FP-CPU-002-2 with firmware v01.05")
            lines = [line for line in log_file().splitlines() if " : " in line]
            expect(lines and all(MPF_LINE.match(line) for line in lines)).to_be_true()
            expect(lines[-1]).to_contain(" : INFO : fast.net : Connected to FP-CPU-002-2")

        def it_appends_every_run_to_one_file_per_environment(log_file):
            setup_logging(config(), "development", log_file.dir, console=False)
            get_logger("game").info("first run")
            setup_logging(config(), "development", log_file.dir, console=False)
            get_logger("game").info("second run")
            text = log_file()
            expect(text.count(f"===== vukery {__version__} started")).to_equal(2)
            expect(text).to_contain("first run")
            expect(text).to_contain("second run")
            expect([p.name for p in log_file.dir.iterdir()]).to_equal(["development.log"])

        def it_names_vukery_and_the_game_on_each_runs_first_line(log_file):
            game = "grand-prix v0.3.35 (ce1861a)"
            setup_logging(config(), "production", log_file.dir, console=False, game=game)

            started = (log_file.dir / "production.log").read_text().strip()
            expect(started).to_start_with(f"===== vukery {__version__} started ")
            expect(started).to_end_with(" (production): grand-prix v0.3.35 (ce1861a) =====")

        def it_gzips_the_files_it_rotates(log_file):
            setup_logging(
                LoggingConfig(max_file_mb=1, backups=2),
                "development",
                log_file.dir,
                console=False,
            )
            line = "x" * 1000

            for number in range(1200):
                get_logger("game").info("%d %s", number, line)
            logging.getLogger("vukery").handlers[0].flush()

            rotated = log_file.dir / "development.log.1.gz"
            expect(rotated.exists()).to_be_true()
            expect(gzip.decompress(rotated.read_bytes()).decode()).to_contain(f"0 {line}")
            expect((log_file.dir / "development.log.1").exists()).to_be_false()

    def describe_its_defaults():
        def it_logs_everything_to_the_file(log_file):
            setup_logging(config(), "development", log_file.dir, console=False)
            get_logger("devices.light.l_ball1").debug("now ffffff (was 000000)")
            expect(log_file()).to_contain(" : DEBUG : devices.light.l_ball1 : now ffffff")

        def it_keeps_a_gigabyte():
            cfg = config()
            expect((cfg.max_file_mb, cfg.backups)).to_equal((50, 20))

        # log_file sets the logging back afterwards
        def it_shows_info_on_the_console(log_file):
            setup_logging(config(), "development")
            expect(_console().level).to_equal(logging.INFO)

        def it_shows_only_warnings_and_errors_on_the_console_in_production(log_file):
            setup_logging(config(), "production")
            expect(_console().level).to_equal(logging.WARNING)

        def it_shows_what_the_config_says_in_production_too(log_file):
            setup_logging(config("console: info"), "production")
            expect(_console().level).to_equal(logging.INFO)

    def describe_the_game_on_the_first_line():
        def it_names_a_release(game_dir):
            _git(game_dir, "tag", "v0.3.35")
            commit = _git(game_dir, "rev-parse", "--short", "HEAD")
            expect(describe_game(game_dir)).to_equal(f"grand-prix v0.3.35 ({commit})")

        def it_names_commits_after_a_release_and_changes_not_committed(game_dir):
            _git(game_dir, "tag", "v0.3.35")
            _git(game_dir, "commit", "--allow-empty", "--quiet", "-m", "fix")
            (game_dir / "game.py").write_text("changed")
            expect(describe_game(game_dir)).to_match(r"^grand-prix v0\.3\.35-1-g[0-9a-f]+-dirty$")

        def it_names_only_the_folder_outside_git(tmp_path):
            folder = tmp_path / "combat"
            folder.mkdir()
            expect(describe_game(folder)).to_equal("combat")

        def it_names_the_repo_in_a_folder_named_otherwise(game_dir, tmp_path):
            # vukery-os keeps the game in game/
            on_the_machine = tmp_path / "game"
            game_dir.rename(on_the_machine)
            address = "https://github.com/deathsave/grand-prix.git"
            _git(on_the_machine, "remote", "add", "origin", address)

            expect(describe_game(on_the_machine)).to_start_with("grand-prix ")

        def it_names_the_repo_of_an_ssh_address(tmp_path):
            folder = tmp_path / "game"
            folder.mkdir()
            _git(folder, "init", "--quiet")
            _git(folder, "remote", "add", "origin", "git@github.com:deathsave/combat.git")

            expect(game_name(folder)).to_equal("combat")

        def it_names_what_the_config_says_first(game_dir):
            expect(describe_game(game_dir, "Grand Prix '86")).to_start_with("Grand Prix '86 ")

    def describe_turning_components_on_and_off():
        def it_turns_on_a_whole_area(log_file):
            setup_logging(
                config("level: info\ncomponents: {fast: debug}"),
                "development",
                log_file.dir,
                console=False,
            )
            get_logger("fast.net").debug("net detail")
            get_logger("fast.switch").debug("switch detail")
            get_logger("game").debug("game detail")
            text = log_file()
            expect(text).to_contain("net detail")
            expect(text).to_contain("switch detail")
            expect(text).not_to_contain("game detail")

        def it_silences_one_component_inside_an_area(log_file):
            setup_logging(
                config("components: {fast: debug, fast.rgb: off}"),
                "development",
                log_file.dir,
                console=False,
            )
            get_logger("fast.rgb").error("rgb error")
            get_logger("fast.net").debug("net detail")
            text = log_file()
            expect(text).not_to_contain("rgb error")
            expect(text).to_contain("net detail")

        def it_accepts_a_bare_yaml_off(log_file):
            # YAML reads `fast: off` as False
            setup_logging(
                config("components:\n  fast: off"),
                "development",
                log_file.dir,
                console=False,
            )
            get_logger("fast.net").error("hidden")
            expect(log_file()).not_to_contain("hidden")

        def it_resets_components_removed_from_config(log_file):
            setup_logging(
                config("components: {fast: off}"),
                "development",
                log_file.dir,
                console=False,
            )
            setup_logging(config(), "development", log_file.dir, console=False)
            get_logger("fast.net").info("back on")
            expect(log_file()).to_contain("back on")

        def it_applies_vuk_log(log_file):
            base = config("level: warning")
            setup_logging(base.with_vuk_log("debug"), "development", log_file.dir, console=False)
            get_logger("events").debug("event detail")
            get_logger("game").debug("game detail")
            text = log_file()
            expect(text).to_contain("event detail")
            expect(text).to_contain("game detail")

        def it_honors_mpfs_debug_true(log_file):
            setup_logging(config("level: info"), "development", log_file.dir, console=False)

            class Component(Logs):
                def __init__(self):
                    self.configure_logging("fast.net", debug=True)

            Component().debug_log("from debug: true")
            expect(log_file()).to_contain("from debug: true")

        def it_keeps_the_file_more_detailed_than_the_console(log_file):
            cfg = config("level: debug\nconsole: warning\nfile: debug")
            expect(cfg.console).to_equal(logging.WARNING)
            expect(cfg.file).to_equal(logging.DEBUG)

    def describe_vuk_log():
        def it_overrides_every_setting_with_one_level():
            cfg = config(
                "level: warning\nconsole: error\nfile: info\ncomponents: {fast: off, events: debug}"
            )
            cfg = cfg.with_vuk_log("debug")
            expect((cfg.level, cfg.console, cfg.file)).to_equal((logging.DEBUG,) * 3)
            expect(cfg.components).to_equal({})

        def it_accepts_only_four_levels():
            for name in ("debug", "INFO", "warning", "error"):
                config().with_vuk_log(name)
            for bad in ("fatal", "off", "fast=debug"):
                with pytest.raises(ConfigError, match="VUK_LOG must be one of"):
                    config().with_vuk_log(bad)

        def it_ignores_an_empty_value():
            cfg = config()
            expect(cfg.with_vuk_log("")).to_equal(cfg)
            expect(cfg.with_vuk_log(None)).to_equal(cfg)

    def describe_config_errors():
        def it_rejects_unknown_levels():
            with pytest.raises(ConfigError, match="level must be one of"):
                config("components: {fast: loud}")

        def it_rejects_unknown_settings():
            with pytest.raises(ConfigError, match="unknown setting"):
                config("debug: true")
