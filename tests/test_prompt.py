"""vuk with: Python in the running game."""

import asyncio
import os
import shutil
import stat
import tempfile
import threading
import time
from pathlib import Path

import pytest

from vukery import prompt
from vukery.core.clock import RealClock
from vukery.core.machine import Machine
from vukery.testing import GameRig, expect

from .helpers import basic_machine


def _run(source, names=None, prompted=True):
    said = []
    names = {} if names is None else names
    error = asyncio.run(prompt.run(source, names, said.append, prompt=prompted))
    return "".join(said), error


def describe_running_code():
    def it_says_an_expressions_value_at_the_prompt():
        expect(_run("1 + 2")).to_equal(("3\n", None))

    def it_says_nothing_for_none_or_a_statement():
        expect(_run("x = 5")).to_equal(("", None))
        expect(_run("None")).to_equal(("", None))

    def it_says_only_what_a_script_prints():
        expect(_run("print('hi', 2)\n1 + 2", prompted=False)).to_equal(("hi 2\n", None))

    def it_awaits_at_the_top_level():
        said, error = _run("await asyncio.sleep(0)\nprint('after')", {"asyncio": asyncio})
        expect(error).to_be_none()
        expect(said).to_equal("after\n")

    def it_keeps_its_names_from_one_run_to_the_next():
        names = {}
        _run("x = 41", names)
        expect(_run("x + 1", names)).to_equal(("42\n", None))
        expect(_run("_", names)).to_equal(("42\n", None))

    def it_answers_an_error_with_its_traceback():
        said, error = _run("1 / 0")
        expect(said).to_equal("")
        expect(error).to_start_with("Traceback (most recent call last):")
        expect(error).to_contain('File "<vuk with>", line 1')
        expect(error).to_end_with("ZeroDivisionError: division by zero\n")
        expect(error).not_to_contain("prompt.py")

    def it_doesnt_stop_the_game_on_exit():
        _, error = _run("exit()")
        expect(error).to_contain("SystemExit")

    def it_answers_a_syntax_error():
        _, error = _run("1 +")
        expect(error).to_contain("SyntaxError")


# seconds to start or stop: far more than it takes, for a computer busy with every other spec
PATIENCE = 30


class Running:
    """A development machine of ``folder``'s, running on a thread of its own, as vuk me runs."""

    def __init__(self, folder):
        self.loop = asyncio.new_event_loop()
        self.machine = Machine.from_folder(folder, env="development", clock=RealClock(self.loop))
        if self.machine.media is not None:
            self.machine.media.port = 0
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        asyncio.run_coroutine_threadsafe(self.machine.start(), self.loop).result(PATIENCE)
        return self.machine

    def __exit__(self, *_):
        self.loop.call_soon_threadsafe(self.machine.stop)
        asyncio.run_coroutine_threadsafe(asyncio.sleep(0.05), self.loop).result(PATIENCE)
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(PATIENCE)
        self.loop.close()


@pytest.fixture
def short():
    """A folder with a short path: a socket's can't be much over 100 bytes, and pytest's own
    temporary folders are deeper than that on macOS."""
    folder = Path(tempfile.mkdtemp(prefix="vuk-", dir="/tmp"))
    yield folder
    shutil.rmtree(folder)


def _script(tmp_path, source):
    path = tmp_path / "script.py"
    path.write_text(source)
    return str(path)


def describe_vuk_with():
    def it_listens_in_the_games_data_folder_for_whoever_runs_it(short, tmp_path):
        folder = basic_machine(short)
        with Running(folder):
            socket = prompt.socket_path(folder)
            expect(socket.exists()).to_be_true()
            expect(stat.S_IMODE(os.stat(socket).st_mode)).to_equal(0o600)

        expect(socket.exists()).to_be_false()   # gone once the game stops

    def it_takes_the_data_folder_away_again_if_it_made_it(short):
        folder = basic_machine(short)
        with Running(folder):
            expect((folder / "data").is_dir()).to_be_true()

        expect((folder / "data").exists()).to_be_false()

    def it_leaves_the_data_folder_with_the_games_files_in_it(short):
        folder = basic_machine(short)
        with Running(folder):
            (folder / "data" / "high_scores.yaml").write_text("{}\n")

        expect((folder / "data" / "high_scores.yaml").exists()).to_be_true()

    def it_runs_a_script_in_the_running_game(short, tmp_path, capsys):
        folder = basic_machine(short)
        source = "print(machine.game is None)\nawait asyncio.sleep(0.01)\nprint('still here')\n"
        with Running(folder):
            code = prompt.main(folder, _script(tmp_path, source))

        expect(code).to_equal(0)
        expect(capsys.readouterr().out).to_equal("True\nstill here\n")

    def it_says_what_went_wrong_and_fails(short, tmp_path, capsys):
        folder = basic_machine(short)
        with Running(folder) as machine:
            code = prompt.main(folder, _script(tmp_path, "machine.switches['nope']\n"))
            expect(machine.is_shutting_down).to_be_false()   # the game carries on

        expect(code).to_equal(1)
        expect(capsys.readouterr().err).to_contain("There's no switch named 'nope'")

    def it_says_when_no_game_is_running(short, tmp_path, capsys):
        folder = basic_machine(short)
        expect(prompt.main(folder, _script(tmp_path, "1"))).to_equal(1)
        expect(capsys.readouterr().err).to_contain("no game is running")

    def it_takes_over_a_socket_a_stopped_game_left(short, tmp_path, capsys):
        folder = basic_machine(short)
        left = prompt.socket_path(folder)
        left.parent.mkdir(parents=True, exist_ok=True)
        left.write_text("")
        with Running(folder):
            expect(prompt.main(folder, _script(tmp_path, "print(1)"))).to_equal(0)

    def it_leaves_another_running_game_alone(short, tmp_path):
        folder = basic_machine(short)
        with Running(folder) as first, Running(folder):
            expect(first.prompt.path.exists()).to_be_true()

    def it_says_when_the_games_folder_is_too_deep(tmp_path, capsys):
        deep = tmp_path / ("folder" * 20)
        expect(prompt.main(deep, _script(tmp_path, "1"))).to_equal(1)
        expect(capsys.readouterr().err).to_contain("too deep a folder")

    def it_isnt_there_in_specs(short, tmp_path):
        folder = basic_machine(short)
        rig = GameRig(folder)
        try:
            expect(prompt.socket_path(Path(rig.machine.data_dir).parent).exists()).to_be_false()
            expect(any(Path(rig.machine.data_dir).glob(prompt.SOCKET))).to_be_false()
        finally:
            rig.stop()

    def it_gives_a_prompt_that_runs_each_statement_in_the_game(short, monkeypatch, capsys):
        folder = basic_machine(short)
        typed = iter(["1 + 1", "for n in range(2):", "    print(n)", "", "1 +", "nope", "x = ("])

        def type_a_line(prompt_text=""):
            try:
                return next(typed)
            except StopIteration:
                raise EOFError from None

        monkeypatch.setattr("builtins.input", type_a_line)
        with Running(folder):
            code = prompt.main(folder)

        said = capsys.readouterr()
        expect(code).to_equal(0)
        expect(said.out).to_contain("2\n0\n1\n")
        expect(said.err).to_contain("SyntaxError")
        expect(said.err).to_contain("NameError")

    def it_prints_to_a_file_when_asked(short, tmp_path, capsys):
        folder = basic_machine(short)
        source = "import sys\nprint('to the games own stderr', file=sys.stderr)\n"
        with Running(folder):
            prompt.main(folder, _script(tmp_path, source))

        expect(capsys.readouterr().err).to_contain("to the games own stderr")

    def it_explains_a_script_that_isnt_there(short, tmp_path, capsys):
        folder = basic_machine(short)
        with Running(folder):
            code = prompt.main(folder, str(tmp_path / "missing.py"))

        expect(code).to_equal(1)
        expect(capsys.readouterr().err).to_contain("No such file")

    def it_ignores_what_it_doesnt_understand(short):
        import socket as sockets

        folder = basic_machine(short)
        with Running(folder) as machine:
            with sockets.socket(sockets.AF_UNIX, sockets.SOCK_STREAM) as connection:
                connection.connect(os.fspath(prompt.socket_path(folder)))
                connection.sendall(b'{"type": "hello"}\nnot json\n')
                time.sleep(0.2)

            expect(machine.is_shutting_down).to_be_false()


def describe_sending():
    class _Stream:
        def __init__(self, *answers):
            self.answers = [line.encode() + b"\n" for line in answers]
            self.written = b""

        def write(self, data):
            self.written += data

        def flush(self):
            pass

        def readline(self):
            return self.answers.pop(0) if self.answers else b""

    def it_skips_what_it_doesnt_understand(capsys):
        stream = _Stream('{"type": "news"}', '{"type": "done", "error": null}')
        expect(prompt.send(stream, "1", prompt=False)).to_be_true()

    def it_says_when_the_game_stopped(capsys):
        expect(prompt.send(_Stream(), "1", prompt=False)).to_be_false()
        expect(capsys.readouterr().err).to_contain("the game stopped")


def describe_its_history():
    @pytest.fixture
    def readline():
        readline = pytest.importorskip("readline")
        readline.clear_history()
        yield readline
        readline.clear_history()

    def _typed(readline):
        count = readline.get_current_history_length()
        return [readline.get_history_item(i) for i in range(1, count + 1)]

    def it_keeps_what_was_typed_for_next_time(readline, tmp_path):
        history = prompt.history_path(tmp_path)
        readline.add_history("machine.game.player.score")
        prompt.Console(None, history).keep()

        readline.clear_history()
        prompt.Console(None, history).remember()
        expect(_typed(readline)).to_equal(["machine.game.player.score"])

    def it_starts_without_one(readline, tmp_path):
        prompt.Console(None, prompt.history_path(tmp_path)).remember()
        expect(readline.get_current_history_length()).to_equal(0)

    def it_keeps_the_last_of_it(readline, tmp_path):
        history = prompt.history_path(tmp_path)
        for line in range(prompt.HISTORY_LENGTH + 5):
            readline.add_history(f"x = {line}")
        console = prompt.Console(None, history)
        console.remember()
        console.keep()

        readline.clear_history()
        console.remember()
        expect(readline.get_current_history_length()).to_be_less_than(prompt.HISTORY_LENGTH + 1)

    def it_is_the_games_own():
        expect(prompt.history_path(Path("/games/combat"))).to_equal(
            Path("/games/combat/data/vuk-with-history"),
        )
