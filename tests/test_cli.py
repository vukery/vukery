"""The vuk command."""

import socket
import subprocess
import sys

import pytest

from tests.helpers import basic_machine, needs_a_screen
from vukery.cli import handoff, is_vukery_pinned, main
from vukery.over import Asked
from vukery.testing import expect


@pytest.fixture(autouse=True)
def development(monkeypatch):
    """These specs run vuk us and vuk me as you would: on the development platform.

    (vuk you runs specs with VUK_ENV=test, and on the test platform a game runs
    until it's stopped.)
    """
    monkeypatch.setenv("VUK_ENV", "development")


@pytest.fixture(autouse=True)
def free_media_port(monkeypatch):
    """Games started here listen on a free port, so a vuk me left open (port 5051) doesn't get in
    the way."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    monkeypatch.setattr("vukery.media.protocol.DEFAULT_PORT", port)


def describe_vuk():
    def it_prints_help_without_a_command(capsys):
        expect(main([])).to_equal(0)
        expect(capsys.readouterr().out).to_contain("usage: vuk")

    def it_has_no_env_flag():  # the environment comes from VUK_ENV
        with pytest.raises(SystemExit):
            main(["--env", "production", "us"])

    def it_has_no_log_flag():  # log levels come from VUK_LOG
        with pytest.raises(SystemExit):
            main(["--log", "fast=debug", "us"])

    def it_reports_the_version_from_pyproject(capsys):
        import tomllib
        from pathlib import Path

        import vukery

        project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())[
            "project"
        ]
        expect(vukery.__version__).to_equal(project["version"])
        with pytest.raises(SystemExit):
            main(["--version"])
        expect(capsys.readouterr().out.strip()).to_equal(f"vukery {project['version']}")

    def it_reports_an_installed_vukerys_version_from_its_metadata(tmp_path):
        import vukery

        (tmp_path / "vukery").mkdir()
        info = tmp_path / "vukery-9.8.7.dist-info"
        info.mkdir()
        (info / "METADATA").write_text("Metadata-Version: 2.4\nName: vukery\nVersion: 9.8.7\n\n")

        expect(vukery._version(tmp_path / "vukery")).to_equal("9.8.7")

    def it_says_when_it_cant_tell_its_version(tmp_path):
        import vukery

        (tmp_path / "vukery").mkdir()

        expect(vukery._version(tmp_path / "vukery")).to_equal("0.0.0+unknown")

    def it_doesnt_run_on_windows(monkeypatch, capsys):
        monkeypatch.setattr("vukery.cli.sys.platform", "win32")
        expect(main(["what"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("Windows isn't supported")

    def it_runs_what(capsys):   # what's wrong? the setup check
        expect(main(["what"])).to_equal(0)
        expect(capsys.readouterr().out).to_contain("Python")

    @pytest.mark.parametrize(
        ("direct_url", "says"),
        [
            (
                (
                    '{"url": "https://github.com/vukery/vukery", '
                    '"vcs_info": {"vcs": "git", "commit_id": "62a2e29abc"}}'
                ),
                "git https://github.com/vukery/vukery at 62a2e29",
            ),
            (
                '{"url": "file:///src/vukery", "dir_info": {"editable": true}}',
                "/src/vukery (editable",
            ),
            ('{"url": "file:///src/vukery", "dir_info": {}}', "/src/vukery"),
            (None, "a package index"),
        ],
    )
    def it_says_where_vukery_was_installed_from(monkeypatch, direct_url, says):
        import importlib.metadata

        from vukery.cli import installed_from

        class Installed:
            def read_text(self, name):
                return direct_url

        monkeypatch.setattr(importlib.metadata, "distribution", lambda name: Installed())
        expect(installed_from()).to_contain(says)

    def it_explains_a_folder_that_isnt_a_game(capsys, tmp_path):
        expect(main(["-C", str(tmp_path), "us"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("has no config/ folder")

    def it_runs_a_game_with_vuk_us_not_run():
        with pytest.raises(SystemExit):
            main(["run"])

    def it_says_when_a_command_isnt_built_yet(capsys):
        expect(main(["around", "scan"])).to_equal(2)
        expect(capsys.readouterr().err).to_contain("isn't built yet")


def describe_vuk_it_media_controllers():
    """vuk us starts exactly the media controllers the config asks for."""

    def _started(monkeypatch, capsys, tmp_path, example, order=None):
        import os
        from pathlib import Path

        from vukery import cli

        started = []

        def start(game_dir, displays, audio):
            started.extend(displays)
            if order is not None:
                order.append("the windows open")
            return []

        monkeypatch.setattr(cli, "_start_media_controllers", start)
        read_end, write_end = os.pipe()  # vuk us reads switch names from stdin; send "quit"
        os.write(write_end, b"quit\n")
        os.close(write_end)
        with os.fdopen(read_end) as stdin:
            monkeypatch.setattr("sys.stdin", stdin)
            game = Path(__file__).parents[1] / "examples" / example
            expect(cli.main(["-C", str(game), "us", "--log-dir", str(tmp_path)])).to_equal(0)
        capsys.readouterr()
        return started

    def it_starts_none_for_a_game_without_displays(monkeypatch, capsys, tmp_path):
        expect(_started(monkeypatch, capsys, tmp_path, "basic")).to_equal([])

    def it_starts_one_per_display(monkeypatch, capsys, tmp_path):
        expect(_started(monkeypatch, capsys, tmp_path, "display")).to_equal(["main"])

    def it_starts_one_for_each_of_two_displays(monkeypatch, capsys, tmp_path):
        expect(_started(monkeypatch, capsys, tmp_path, "dual_display")).to_equal(["main", "apron"])

    def it_opens_the_windows_before_the_game_loads(monkeypatch, capsys, tmp_path):
        from vukery.core.machine import Machine

        order = []
        start = Machine.start

        async def loading(machine, **options):
            order.append("the game loads")
            await start(machine, **options)

        monkeypatch.setattr(Machine, "start", loading)

        _started(monkeypatch, capsys, tmp_path, "display", order)

        # "brace for vukery…" from the start, not a black screen
        expect(order).to_equal(["the windows open", "the game loads"])


def describe_vuk_us_failing_to_start():
    def it_logs_why(monkeypatch, capsys, tmp_path):
        from tests.helpers import basic_machine
        from vukery import cli

        def missing_board(config):
            config["serial_ports"] = {"score_displays": {"port": "/dev/vukery-nothing-here"}}

        game = basic_machine(tmp_path, edit=missing_board)
        monkeypatch.setenv("VUK_ENV", "development")
        monkeypatch.setattr(cli, "_start_media_controllers", lambda *_: [])
        log_dir = tmp_path / "log"

        code = cli.main(["-C", str(game), "us", "--hardware", "--log-dir", str(log_dir)])

        expect(code).to_equal(1)
        # as a service, the log is all there is to read
        log = (log_dir / "development.log").read_text()
        expect(log).to_contain("vuk us: serial_ports: score_displays: can't open")
        capsys.readouterr()


def describe_vuk_me():
    """vuk me runs the game with the dashboard instead of display windows."""

    def _run(monkeypatch, capsys, tmp_path, example):
        from pathlib import Path

        from vukery import cli

        started = {"dashboard": [], "media_controllers": []}

        class ClosedDashboard:  # stands in for the dashboard process; "closed" right away
            def __init__(self, command):
                started["dashboard"].append(command)

            def poll(self):
                return 0

            def wait(self, timeout=None):
                return 0

        monkeypatch.setattr(cli.subprocess, "Popen", ClosedDashboard)
        # git would start a process too: the game's name alone
        monkeypatch.setattr("vukery.core.log.describe_game", lambda game_dir, name: game_dir.name)
        monkeypatch.setattr(
            cli,
            "_start_media_controllers",
            lambda game_dir, displays, audio: started["media_controllers"].extend(displays) or [],
        )
        game = Path(__file__).parents[1] / "examples" / example
        expect(cli.main(["-C", str(game), "me", "--log-dir", str(tmp_path)])).to_equal(0)
        capsys.readouterr()
        return started

    def it_starts_the_dashboard_and_no_display_windows(monkeypatch, capsys, tmp_path):
        started = _run(monkeypatch, capsys, tmp_path, "dual_display")
        expect(len(started["dashboard"])).to_equal(1)
        expect(started["dashboard"][0][1:3]).to_equal(["-m", "vukery.dashboard"])
        expect(started["media_controllers"]).to_equal([])  # the dashboard draws the displays itself

    def it_works_for_a_game_without_displays(monkeypatch, capsys, tmp_path):
        expect(len(_run(monkeypatch, capsys, tmp_path, "basic")["dashboard"])).to_equal(1)

    def it_has_no_vuk_view():
        with pytest.raises(SystemExit):
            main(["view"])


def describe_vuk_you():
    """vuk you runs a machine folder's specs, always in the test environment."""

    def _machine(tmp_path):
        from vukery.generator import create_machine

        folder = tmp_path / "pinbot"
        create_machine(folder)
        return folder

    def it_runs_the_specs_and_passes(tmp_path, capsys):
        expect(main(["-C", str(_machine(tmp_path)), "you"])).to_equal(0)

    def it_fails_when_a_spec_fails(tmp_path, capsys):
        folder = _machine(tmp_path)
        spec = folder / "tests" / "test_pinbot.py"
        spec.write_text(spec.read_text().replace("to_equal(1000)", "to_equal(999)"))
        expect(main(["-C", str(folder), "you"])).not_to_equal(0)

    def it_passes_arguments_to_pytest(tmp_path, capfd):
        expect(main(["-C", str(_machine(tmp_path)), "you", "-k", "scores_1000", "-q"])).to_equal(0)
        expect(capfd.readouterr().out).to_contain("1 passed")

    def it_always_uses_the_test_environment(tmp_path, capfd, monkeypatch):
        folder = _machine(tmp_path)
        (folder / "tests" / "test_env.py").write_text(
            "import os\n\ndef test_env():\n    assert os.environ['VUK_ENV'] == 'test'\n"
        )
        monkeypatch.setenv("VUK_ENV", "production")
        expect(main(["-C", str(folder), "you", "-k", "test_env"])).to_equal(0)

    def it_has_no_vuk_test_alias(capsys):   # every command reads "vuk ___"
        with pytest.raises(SystemExit):
            main(["test"])
        capsys.readouterr()

    def it_measures_the_machines_own_code(tmp_path, capfd):
        expect(main(["-C", str(_machine(tmp_path)), "you", "-q"])).to_equal(0)
        out = capfd.readouterr().out
        expect(out).to_contain("coverage")
        expect(out).to_contain("TOTAL")

    def it_still_measures_the_code_when_given_a_test_path(tmp_path, capfd):
        folder = tmp_path / "project"
        folder.mkdir()
        (folder / "pyproject.toml").write_text("[tool.coverage.run]\nsource = ['lib']\n")
        (folder / "lib.py").write_text("def answer():\n    return 42\n")
        (folder / "tests").mkdir()
        (folder / "tests" / "test_lib.py").write_text(
            "from lib import answer\n\ndef test_it():\n    assert answer() == 42\n"
        )
        expect(
            main(["-C", str(folder), "you", "tests/test_lib.py", "-q", "-p", "no:spec"])
        ).to_equal(0)
        # the coverage report, after the results
        table = capfd.readouterr().out.split("coverage:")[-1]
        expect(table).to_contain("lib.py")
        expect(table).not_to_contain("tests/test_lib.py")

    def it_runs_without_coverage_when_asked(tmp_path, capfd):
        expect(main(["-C", str(_machine(tmp_path)), "you", "-q", "--no-cov"])).to_equal(0)
        expect(capfd.readouterr().out).not_to_contain("TOTAL")

    def it_runs_a_python_projects_specs_too(tmp_path, capfd):  # like vukery's own
        (tmp_path / "pyproject.toml").write_text(
            "[tool.pytest.ini_options]\ntestpaths = ['tests']\n"
        )
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "test_it.py").write_text("def test_it():\n    assert True\n")
        expect(main(["-C", str(tmp_path), "you", "-q", "-p", "no:spec"])).to_equal(0)
        expect(capfd.readouterr().out).to_contain("1 passed")

    @pytest.mark.parametrize(("arguments", "parallel"), [
        ([], True),
        (["-q", "--no-cov"], True),
        (["--cov-report=json:coverage.json"], True),
        (["-k", "scoring"], False),
        (["-kscoring"], False),
        (["-n", "0"], False),
        (["-n0"], False),
        (["--pdb"], False),
        (["tests/test_pinbot.py::it_starts"], False),
    ])
    def it_runs_the_whole_suite_on_every_core(tmp_path, monkeypatch, arguments, parallel):
        ran = []

        def run(command, **_):
            ran.extend(command)
            return subprocess.CompletedProcess(command, 0)

        folder = _machine(tmp_path)
        monkeypatch.setattr(subprocess, "run", run)
        main(["-C", str(folder), "you", *arguments])
        expect(" ".join(ran[:5]).endswith("-n auto")).to_equal(parallel)

    @pytest.mark.parametrize(("arguments", "floor"), [
        ([], True),
        (["-n", "0"], True),
        (["-s"], True),
        (["-k", "scoring"], False),
        (["-x"], False),
        (["--lf"], False),
        (["tests/test_pinbot.py"], False),
    ])
    def it_holds_only_the_whole_suite_to_the_coverage_floor(
        tmp_path,
        monkeypatch,
        arguments,
        floor,
    ):
        ran = []

        def run(command, **_):
            ran.extend(command)
            return subprocess.CompletedProcess(command, 0)

        folder = _machine(tmp_path)
        (folder / "tests").mkdir(exist_ok=True)
        (folder / "tests" / "test_pinbot.py").touch()
        monkeypatch.setattr(subprocess, "run", run)
        main(["-C", str(folder), "you", *arguments])
        expect("--cov-fail-under=0" in ran).to_equal(not floor)

    def it_explains_a_folder_that_isnt_a_machine(tmp_path, capsys):
        expect(main(["-C", str(tmp_path), "you"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain(
            "isn't a machine folder (no config/) or a Python project"
        )


def describe_the_media_controller():
    """Display windows run as python -m vukery.mc, started by vuk us; there's no vuk mc."""

    def it_has_no_vuk_mc():
        with pytest.raises(SystemExit):
            main(["mc"])

    def it_is_started_per_display_by_vuk_us(monkeypatch):
        from pathlib import Path

        from vukery import cli

        commands = []
        monkeypatch.setattr(cli.subprocess, "Popen", lambda command: commands.append(command))
        cli._start_media_controllers(Path("game"), ["main", "apron"], audio=False)
        expect([c[1:] for c in commands]).to_equal(
            [
                ["-m", "vukery.mc", "game", "--display", "main"],
                ["-m", "vukery.mc", "game", "--display", "apron"],
            ]
        )

    def it_has_the_first_display_play_the_sounds(monkeypatch):
        from pathlib import Path

        from vukery import cli

        commands = cli.media_controller_commands(Path("game"), ["main", "apron"], audio=True)
        expect([c[3:] for c in commands]).to_equal(
            [["game", "--display", "main", "--audio"], ["game", "--display", "apron"]]
        )

    def it_starts_one_just_for_sound_without_displays(monkeypatch):
        from pathlib import Path

        from vukery import cli

        expect(
            [c[3:] for c in cli.media_controller_commands(Path("game"), [], audio=True)]
        ).to_equal([["game", "--audio"]])
        expect(cli.media_controller_commands(Path("game"), [], audio=False)).to_equal([])

    def it_explains_a_machine_without_displays(capsys):
        from pathlib import Path

        from vukery.mc.__main__ import main as mc

        expect(mc([str(Path(__file__).parents[1] / "examples" / "basic")])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("no displays: section")

    def it_explains_an_unknown_display(capsys):
        from pathlib import Path

        from vukery.mc.__main__ import main as mc

        expect(
            mc([str(Path(__file__).parents[1] / "examples" / "display"), "--display", "apron"])
        ).to_equal(1)
        expect(capsys.readouterr().err).to_contain("no display named 'apron'")


# vuk us in production, on boards that stop the machine once it's up
ON_BOARDS = """
import sys

from vukery import cli
from vukery.core import machine
from vukery.platforms.simulated import SimulatedPlatform


class Boards:
    def __init__(self, machine):
        self.inside = SimulatedPlatform(machine, simulate_balls=False)
        machine.clock.call_later(0.5, machine.stop, "a board rebooted")

    def __getattr__(self, name):
        return getattr(self.inside, name)


machine.create_platform = lambda machine, hardware: Boards(machine)
cli.hardware_lock_or_explain = lambda name: None
sys.exit(cli.main(["-C", sys.argv[1], "us"]))
"""


def describe_vuk_us_unattended():
    """vuk us stops cleanly however it's stopped, and only one runs the hardware at a time."""

    def _started(log_dir, **popen):
        """vuk us on examples/basic (the development platform), once it says it's running."""
        import os
        import subprocess
        import sys
        import time
        from pathlib import Path

        game = Path(__file__).parents[1] / "examples" / "basic"
        process = subprocess.Popen(
            [
                sys.executable,
                "-c",
                "from vukery.cli import main; raise SystemExit(main())",
                "-C",
                str(game),
                "us",
                "--log-dir",
                log_dir,
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env={**os.environ, "PYTHONUNBUFFERED": "1", "VUK_ENV": "development"},
            **popen,
        )
        deadline = time.monotonic() + 30
        assert process.stdout is not None
        while time.monotonic() < deadline:
            if "is running" in process.stdout.readline():
                return process
        process.kill()
        raise AssertionError("vuk us didn't start")

    def _stopped(process):
        import subprocess

        try:
            out = process.communicate(timeout=15)[0]
        except subprocess.TimeoutExpired:
            process.kill()
            raise AssertionError("vuk us didn't stop") from None
        return process.returncode, out

    def it_stops_cleanly_on_sigterm(tmp_path):   # how systemd and kill stop it
        import signal

        process = _started(str(tmp_path))
        process.send_signal(signal.SIGTERM)
        expect(_stopped(process)[0]).to_equal(0)

    def it_stops_on_ctrl_c_even_when_a_script_started_it_in_the_background(tmp_path):
        import signal

        # as `cmd &` does
        process = _started(
            str(tmp_path),
            preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_IGN),
        )
        process.send_signal(signal.SIGINT)
        expect(_stopped(process)[0]).to_equal(0)

    def it_stops_when_the_machine_stops_itself(tmp_path):   # a board that rebooted, a RESTART
        import os
        import sys

        hardware = "hardware:\n  platform: fast\nfast:\n  net:\n    controller: nano\n"
        folder = basic_machine(
            tmp_path,
            files={"config/environments/production.yaml": hardware},
        )
        script = tmp_path / "run.py"
        script.write_text(ON_BOARDS)
        ran = subprocess.run(
            [sys.executable, str(script), str(folder)],
            env={**os.environ, "VUK_ENV": "production"},
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        expect(ran.stdout + ran.stderr).to_contain("is running")
        expect(ran.returncode).to_equal(0)

    def it_lets_only_one_vuk_run_the_hardware(tmp_path):
        from vukery.cli import hardware_lock_or_explain
        from vukery.core.errors import HardwareError

        first = hardware_lock_or_explain("lock", str(tmp_path))
        try:
            with pytest.raises(
                HardwareError,
                match=r"another vuk \(process \d+\) is already running",
            ):
                hardware_lock_or_explain("lock", str(tmp_path))
        finally:
            first.close()
        hardware_lock_or_explain("lock", str(tmp_path)).close()   # free again once it's gone


def describe_the_handoff():  # plain vuk, in a machine folder, runs the machine's vuk
    def _machine(folder, dependency='"vukery @ git+https://github.com/vukery/vukery@v0.0.57"'):
        pyproject = f'[project]\nname = "pinball"\ndependencies = [\n    {dependency},\n]\n'
        (folder / "pyproject.toml").write_text(pyproject)

        return folder

    @pytest.fixture
    def uv(tmp_path, monkeypatch):
        command = tmp_path / "bin" / "uv"
        command.parent.mkdir()
        command.write_text("")
        monkeypatch.setattr("vukery.cli.shutil.which", lambda _name: str(command))

        return str(command)

    def it_runs_the_machines_own_vuk_through_uv(tmp_path, uv):
        folder = _machine(tmp_path)

        expect(handoff(folder, {}, "/elsewhere")).to_equal([uv, "run", "vuk"])

    def it_runs_here_once_it_is_the_machines_own(tmp_path, uv):
        folder = _machine(tmp_path)

        expect(handoff(folder, {}, str(folder / ".venv"))).to_be_none()
        expect(handoff(folder, {"VIRTUAL_ENV": "/somewhere"}, "/elsewhere")).to_be_none()

    def it_runs_here_outside_a_machine_folder(tmp_path, uv):
        expect(handoff(tmp_path, {}, "/elsewhere")).to_be_none()
        _machine(tmp_path, '"vukery-extras>=1"')
        expect(handoff(tmp_path, {}, "/elsewhere")).to_be_none()

    def it_knows_vukery_however_it_is_pinned(tmp_path):
        for dependency in ('"vukery"', '"vukery>=0.0.57"', '"vukery[mc]"', '"vukery @ ../vukery"'):
            expect(is_vukery_pinned(_machine(tmp_path, dependency))).to_be_true()

    def it_runs_here_without_uv(tmp_path, monkeypatch):
        folder = _machine(tmp_path)
        monkeypatch.setattr("vukery.cli.shutil.which", lambda _name: None)
        monkeypatch.setattr("vukery.cli.Path.home", lambda: tmp_path / "nobody")

        expect(handoff(folder, {}, "/elsewhere")).to_be_none()


def describe_vuk_update():
    def it_says_a_game_copied_over_cant_update(tmp_path, capsys):
        expect(main(["-C", str(tmp_path), "update"])).to_equal(1)
        expect(capsys.readouterr().out).to_contain("NOT FROM GIT")

    def it_says_to_restart_after_updating_the_game_and_the_os(monkeypatch, capsys, tmp_path):
        from vukery.core import update

        async def updated(game_dir, progress):
            progress("FETCHING")
            return update.Update("UPDATED TO 0.3.53", changed=True)

        async def os_updated(progress):
            return update.Update("OS UPDATED", changed=True)

        monkeypatch.setattr(update, "update", updated)
        monkeypatch.setattr(update, "update_os", os_updated)

        expect(main(["-C", str(tmp_path), "update"])).to_equal(0)
        said = capsys.readouterr().out
        expect(said).to_contain("fetching\nUPDATED TO 0.3.53\nOS UPDATED")
        expect(said).to_contain("Restart the game to run it")
        expect(said).to_contain("The next power-on runs the new vukery-os")


def describe_the_commands():
    @pytest.mark.parametrize(
        ("argv", "module", "function", "given"),
        [
            (["on", "--status"], "vukery.service", "on", {"status": True}),
            (["up", "--print"], "vukery.service", "up", {"show": True}),
            (["with", "poke.py"], "vukery.prompt", "main", ("poke.py",)),
            (["over", "--list"], "vukery.over", "main", (Asked(is_listing=True),)),
            (["in", "4821-7730-a3f9"], "vukery.pairing", "main", ("4821-7730-a3f9", None)),
            (["me", "--from", "gp.local"], "vukery.watching", "main", ("gp.local",)),
        ],
    )
    def it_runs_each_with_what_it_was_given(monkeypatch, tmp_path, argv, module, function, given):
        import importlib

        calls = []

        def called(game_dir, *args, **kwargs):
            calls.append(args or kwargs)
            return 0

        monkeypatch.setattr(importlib.import_module(module), function, called)

        expect(main(["-C", str(tmp_path), *argv])).to_equal(0)
        expect(calls).to_equal([given])

    def it_refuses_arguments_a_command_doesnt_take(capsys):
        with pytest.raises(SystemExit):
            main(["what", "fonts", "--nope"])
        expect(capsys.readouterr().err).to_contain("unrecognized arguments: --nope")


def describe_vuk_it_refusing():
    def it_asks_for_a_name_and_stops_without_one(monkeypatch, capsys, tmp_path):
        def no_name(prompt):
            raise EOFError

        monkeypatch.setattr("builtins.input", no_name)

        expect(main(["-C", str(tmp_path), "it"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("no name given")

    def it_wont_make_a_machine_of_a_machine(capsys, tmp_path):
        expect(main(["-C", str(tmp_path), "it", "combat"])).to_equal(0)

        expect(main(["-C", str(tmp_path), "it", "combat"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("a vukery machine already")

    def it_makes_a_machine_and_says_its_font_isnt_there(capsys, tmp_path):
        expect(main(["-C", str(tmp_path), "it", "combat", "--font", "No Such Font"])).to_equal(1)
        expect((tmp_path / "combat" / "config").is_dir()).to_be_true()
        expect(capsys.readouterr().err).to_contain("vuk what fonts")

    def it_explains_a_font_it_cant_find(capsys, tmp_path):
        folder = basic_machine(tmp_path)

        expect(main(["-C", str(folder), "it", "--font", "No Such Font 12"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("isn't in assets/fonts/")

    def it_organizes_only_a_machine_folder(capsys, tmp_path):
        expect(main(["-C", str(tmp_path), "it", "--organize"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("isn't a machine folder")


def describe_vuk_what_screens():
    def it_lists_the_screens(capsys):
        needs_a_screen()
        expect(main(["what", "screens"])).to_equal(0)
        expect(capsys.readouterr().out).to_contain("screen: 0")

    def it_explains_no_screen(monkeypatch, capsys):
        from types import SimpleNamespace

        def no_display():
            raise RuntimeError("no display")

        # a pretend pyglet: the real one's display is a proxy, imported as it's first used
        pyglet = SimpleNamespace(options={}, display=SimpleNamespace(get_display=no_display))
        monkeypatch.setitem(sys.modules, "pyglet", pyglet)

        expect(main(["what", "screens"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("no screens here")

    def it_explains_pyglet_is_missing(monkeypatch, capsys):
        monkeypatch.setitem(sys.modules, "pyglet", None)

        expect(main(["what", "screens"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("pyglet is missing")


def describe_vuk_you_without_its_tools():
    def _without(monkeypatch, *missing):
        import importlib.util

        find_spec = importlib.util.find_spec

        def find(name, *args):
            return None if name in missing else find_spec(name, *args)

        monkeypatch.setattr(importlib.util, "find_spec", find)

    def it_needs_pytest(monkeypatch, capsys, tmp_path):
        _without(monkeypatch, "pytest")

        expect(main(["-C", str(basic_machine(tmp_path)), "you"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("the specs need pytest")

    def it_runs_without_coverage_without_pytest_cov(monkeypatch, capfd, tmp_path):
        _without(monkeypatch, "pytest_cov", "xdist")
        folder = basic_machine(tmp_path)
        (folder / "tests" / "test_nothing.py").write_text("def test_nothing():\n    pass\n")

        expect(main(["-C", str(folder), "you", "-q", "-p", "no:cov"])).to_equal(0)
        expect(capfd.readouterr().err).to_contain("running without coverage")


def describe_vuk_me_without_pyglet():
    def it_explains_pyglet_is_missing(monkeypatch, capsys, tmp_path):
        import importlib.util

        find_spec = importlib.util.find_spec
        monkeypatch.setattr(
            importlib.util,
            "find_spec",
            lambda name, *args: None if name == "pyglet" else find_spec(name, *args),
        )

        expect(main(["-C", str(basic_machine(tmp_path)), "me"])).to_equal(1)
        expect(capsys.readouterr().err).to_contain("pyglet is missing")


def describe_vuk_you_entirely():
    def it_hunts_the_outcome_a_spec_fails_on_once_for_the_code(capfd, tmp_path):
        from tests.test_flaky import LUCKY, LUCKY_SPEC

        files = {"modes/lucky/mode.py": LUCKY, "tests/test_luck.py": LUCKY_SPEC}
        folder = basic_machine(tmp_path, files=files)
        run = ["-C", str(folder), "you", "--entirely", "--no-cov", "-q", "tests/test_luck.py"]

        main(run)
        first = capfd.readouterr().out
        main(run)
        again = capfd.readouterr().out

        expect(first).to_contain("once for each outcome of their picks")
        expect(first).to_contain('the pick at modes/lucky/mode.py:11 (choice of 2) gives "bad"')
        expect(again).not_to_contain("once for each outcome")
        expect(again).to_contain('gives "bad"')
