"""vuk over: a recorded game, pulled from the machine and played again."""

import gzip
import shutil
import textwrap
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pytest

from tests.helpers import basic_machine
from vukery import over
from vukery.core.chance import ReplayedPicks
from vukery.core.recording import Recorder
from vukery.over import OverError, Recording, lines_between, pull, pull_logs, recordings_on, replay
from vukery.testing import GameRig, expect

LUCKY = """
    from vukery import Mode, on


    class Lucky(Mode):
        start_on = "ball_started"

        @on.switch("s_target")
        def hit(self):
            self.score(self.machine.random.choice([100, 1000, 10000]))
"""
# a fix that moved the pick down, with a new pick before it: what the seed gives changes
MOVED = LUCKY.replace(
    "def hit(self):\n",
    "def hit(self):\n            self.machine.random.chance(50)\n\n",
)
DOUBLED = LUCKY.replace("self.score(", "self.score(2 * ")


def _target_on_the_playfield(config):
    # as on a real machine: a hit confirms the ball got there (the rig's drain() can't be recorded)
    config["switches"]["s_target"]["tags"] = "playfield_active"


@pytest.fixture
def game_dir(tmp_path):
    return basic_machine(
        tmp_path,
        _target_on_the_playfield,
        files={"modes/lucky/mode.py": LUCKY},
    )


def _record(game_dir, folder, hits=3):
    """A game played on the "machine", recorded into ``folder``: its file."""
    rig = GameRig(game_dir)
    try:
        Recorder(rig.machine, folder).start()
        rig.start_game()
        for ball in range(3):
            # every ball hits the target before it drains
            rig.switch("s_target", times=hits if ball == 0 else 1, every=0.7)
            rig.drain(is_saved=False)
            rig.advance(2)
    finally:
        rig.stop()
    (path,) = folder.glob("*.jsonl")
    return path


def describe_replaying_a_game():
    def it_ends_as_it_did_on_the_machine(game_dir, tmp_path):
        recorded = Recording.read(_record(game_dir, tmp_path / "recordings"))

        replayed = replay(game_dir, recorded, tmp_path / "replay.log")

        expect(replayed.is_same_as(recorded)).to_be_true()
        expect(replayed.scores).to_equal(recorded.scores)
        expect(replayed.left).to_equal([])

    def it_logs_everything_the_game_did(game_dir, tmp_path):
        recorded = Recording.read(_record(game_dir, tmp_path / "recordings"))

        replay(game_dir, recorded, tmp_path / "replay.log")

        log = (tmp_path / "replay.log").read_text()
        expect(log).to_contain(" : INFO : switches : <<<<<<< s_target active >>>>>>>")
        expect(log).to_contain("Game ")

    def it_picks_again_where_a_fix_moved_the_pick(game_dir, tmp_path):
        recorded = Recording.read(_record(game_dir, tmp_path / "recordings"))
        (game_dir / "modes/lucky/mode.py").write_text(textwrap.dedent(MOVED))

        replayed = replay(game_dir, recorded, tmp_path / "replay.log")

        expect(replayed.is_same_as(recorded)).to_be_true()
        expect(set(replayed.unrecorded)).to_equal({"modes/lucky/mode.py:10"})   # the new one

    def it_says_when_a_change_ends_it_differently(game_dir, tmp_path):
        recorded = Recording.read(_record(game_dir, tmp_path / "recordings"))
        (game_dir / "modes/lucky/mode.py").write_text(textwrap.dedent(DOUBLED))

        replayed = replay(game_dir, recorded, tmp_path / "replay.log")

        expect(replayed.is_same_as(recorded)).to_be_false()

    def it_replays_a_game_still_going_up_to_where_it_got(game_dir, tmp_path):
        path = _record(game_dir, tmp_path / "recordings")
        lines = path.read_text().splitlines()
        # pulled mid-game: no end, and the last line half written
        path.write_text("\n".join(lines[:-3]) + "\n" + lines[-3][:10])

        recorded = Recording.read(path)
        replayed = replay(game_dir, recorded, tmp_path / "replay.log")

        expect(recorded.end).to_be_none()
        expect(replayed.is_same_as(recorded)).to_be_none()


def describe_replayed_picks():
    def it_makes_a_choice_by_its_place_among_whats_offered():
        picks = ReplayedPicks([{"pick": "choice of 3", "where": "modes/a.py:3", "index": 2}])

        expect(picks.take("modes/a.py:3", "choice of 3", ("x", "y", "z"))).to_equal((True, "z"))

    def it_leaves_to_chance_a_pick_it_cant_make_here():
        picks = ReplayedPicks([{"pick": "choice of 3", "where": "modes/a.py:3", "index": 2}])

        expect(picks.take("modes/a.py:3", "choice of 2", ("x", "y"))).to_equal((False, None))
        expect(picks.unrecorded).to_equal(["modes/a.py:3"])

    def it_leaves_to_chance_a_pick_the_recording_hasnt():
        picks = ReplayedPicks([])

        expect(picks.take("modes/b.py:9", "chance(25)", (True, False))).to_equal((False, None))


@dataclass(frozen=True)
class FolderMachine(over.Machine):
    """A machine that's a folder here, laid out as vukery's home on vukery-os."""

    home: Path = Path()

    def run(self, command):
        folder = self.home / over.REMOTE_RECORDINGS
        return "\n".join(path.name for path in folder.glob("*")) if folder.exists() else ""

    def fetch(self, remote, local):
        source = self.home / remote
        if not source.exists():
            raise OverError(f"no {remote}")
        shutil.copy(source, local)


def describe_pulling_from_the_machine():
    @pytest.fixture
    def machine(tmp_path):
        home = tmp_path / "home"
        recordings = home / over.REMOTE_RECORDINGS
        recordings.mkdir(parents=True)
        for name in ("2026-12-18-183345", "2026-12-18-182918", "2026-12-17-201500"):
            (recordings / f"{name}.jsonl").write_text("{}\n")
        return FolderMachine("grand-prix.local", home)

    def it_lists_the_recordings_newest_first(machine):
        expect(recordings_on(machine)).to_equal(
            ["2026-12-18-183345", "2026-12-18-182918", "2026-12-17-201500"],
        )

    def it_pulls_the_newest_by_default(machine, tmp_path):
        path = pull(machine, None, tmp_path / "pulled")

        expect(path.name).to_equal("2026-12-18-183345.jsonl")
        expect(path.exists()).to_be_true()

    def it_pulls_one_by_name(machine, tmp_path):
        path = pull(machine, "2026-12-17-201500", tmp_path / "pulled")

        expect(path.name).to_equal("2026-12-17-201500.jsonl")

    def it_says_when_theres_no_such_recording(machine, tmp_path):
        with pytest.raises(OverError, match="no recording 2026-01-01-000000"):
            pull(machine, "2026-01-01-000000", tmp_path / "pulled")

    def it_says_when_nothing_was_recorded(tmp_path):
        with pytest.raises(OverError, match="hasn't recorded a game yet"):
            pull(FolderMachine("combat.local", tmp_path), None, tmp_path / "pulled")


def describe_the_machines_log():
    LOG = (
        "2026-12-18 18:33:30,000 : INFO : switches : before the game\n"
        "2026-12-18 18:33:44,100 : INFO : modes.game : just before\n"
        "2026-12-18 18:33:46,000 : DEBUG : cobrapin.0 : >>> 23 17 18 00\n"
        "Traceback (most recent call last):\n"
        "2026-12-18 18:34:58,500 : INFO : modes.game : just after\n"
        "2026-12-18 18:36:00,000 : INFO : switches : long after\n"
    )

    def _recording(tmp_path):
        path = tmp_path / "2026-12-18-183345.jsonl"
        path.write_text(
            '{"recording": 1, "game": "g", "vukery": "0", "played": "2026-12-18T18:33:45", '
            '"seed": 1}\n{"data": {}}\n{"switches": {}}\n'
            '{"t": 72.0, "end": "game_ended", "scores": [10]}\n',
        )
        return Recording.read(path)

    def it_keeps_the_lines_from_just_before_the_game_to_just_after(tmp_path):
        start = datetime(2026, 12, 18, 18, 33, 40)
        stop = datetime(2026, 12, 18, 18, 35, 0)

        kept = lines_between(LOG, start, stop)

        expect([line.split(" : ")[-1] for line in kept]).to_equal(
            [
                "just before\n",
                ">>> 23 17 18 00\n",
                "Traceback (most recent call last):\n",    # goes with the line before it
                "just after\n",
            ],
        )

    def it_pulls_the_games_lines(tmp_path):
        home = tmp_path / "home"
        (home / "game/log").mkdir(parents=True)
        (home / over.REMOTE_LOG).write_text(LOG)

        path = pull_logs(FolderMachine("gp", home), _recording(tmp_path), tmp_path)

        expect(path.name).to_equal("2026-12-18-183345.machine.log")
        expect(path.read_text()).to_contain("23 17 18 00")
        expect(path.read_text()).not_to_contain("long after")

    def it_reads_the_older_log_when_the_game_started_in_it(tmp_path):
        home = tmp_path / "home"
        (home / "game/log").mkdir(parents=True)
        older, newer = LOG.split("2026-12-18 18:34:58")
        (home / over.REMOTE_LOG).write_text("2026-12-18 18:34:58" + newer)
        (home / f"{over.REMOTE_LOG}.1.gz").write_bytes(gzip.compress(older.encode()))

        path = pull_logs(FolderMachine("gp", home), _recording(tmp_path), tmp_path)

        expect(path.read_text()).to_contain("just before")
        expect(path.read_text()).to_contain("just after")


def describe_vuk_over():
    def it_replays_a_file_and_says_how_it_went(game_dir, tmp_path, capsys):
        path = _record(game_dir, tmp_path / "recordings")

        code = over.main(game_dir, str(path), None, list_only=False, logs=False)

        said = capsys.readouterr().out
        expect(code).to_equal(0)
        expect(said).to_contain("it ended as it did on the machine")
        expect(said).to_contain(f"the replay's log: {path.with_suffix('.replay.log')}")

    def it_exits_with_1_when_it_ended_differently(game_dir, tmp_path, capsys):
        path = _record(game_dir, tmp_path / "recordings")
        (game_dir / "modes/lucky/mode.py").write_text(textwrap.dedent(DOUBLED))

        code = over.main(game_dir, str(path), None, list_only=False, logs=False)

        expect(code).to_equal(1)
        expect(capsys.readouterr().out).to_contain("it ended differently")

    def it_says_a_file_isnt_a_recording(tmp_path):
        path = tmp_path / "notes.jsonl"
        path.write_text('{"hello": 1}\n')

        with pytest.raises(OverError, match="isn't a recording"):
            Recording.read(path)

    def it_replays_the_events_and_sounds_it_recorded(game_dir, tmp_path):
        path = _record(game_dir, tmp_path / "recordings")
        lines = path.read_text().splitlines()
        extra = [
            '{"t": 0.5, "event": "something_happened", "params": {"how": "well"}}',
            '{"t": 0.6, "sound_finished": "no_such_sound"}',
            '{"t": 0.7, "from_a_newer_vukery": true}',
            '{"t": 0.8, "switch": "s_not_on_this_machine", "state": 1}',
        ]
        path.write_text("\n".join([*lines[:3], *extra, *lines[3:]]) + "\n")
        played = Recording.read(path)

        replayed = replay(game_dir, played, tmp_path / "replay.log")

        expect((tmp_path / "replay.log").read_text()).to_contain("something_happened")
        expect(replayed.is_same_as(played)).to_equal(True)


def describe_vuk_over_from_the_machine():
    @pytest.fixture
    def home(tmp_path, monkeypatch):
        home = tmp_path / "home"
        (home / over.REMOTE_RECORDINGS).mkdir(parents=True)
        monkeypatch.setattr(over, "Machine", lambda address: FolderMachine(address, home))
        return home

    def it_lists_the_machines_recordings(game_dir, home, capsys):
        (home / over.REMOTE_RECORDINGS / "2026-12-18-183345.jsonl").write_text("{}\n")

        expect(over.main(game_dir, None, None, list_only=True, logs=False)).to_equal(0)
        expect(capsys.readouterr().out).to_contain("newest first (vuk over NAME replays one)")

    def it_says_when_the_machine_has_none(game_dir, home, capsys):
        expect(over.main(game_dir, None, "gp.local", list_only=True, logs=False)).to_equal(0)
        expect(capsys.readouterr().out).to_contain("gp.local hasn't recorded a game yet")

    def it_pulls_the_newest_and_replays_it(game_dir, home, tmp_path, capsys):
        path = _record(game_dir, tmp_path / "recordings")
        shutil.copy(path, home / over.REMOTE_RECORDINGS / path.name)

        code = over.main(game_dir, None, None, list_only=False, logs=False)

        said = capsys.readouterr().out
        expect(code).to_equal(0)
        expect(said).to_contain(f"Pulling the newest game from {game_dir.name}.local")
        expect(said).to_contain("it ended as it did on the machine")

    def it_pulls_the_machines_log_too(game_dir, home, tmp_path, capsys):
        path = _record(game_dir, tmp_path / "recordings")
        shutil.copy(path, home / over.REMOTE_RECORDINGS / path.name)
        (home / over.REMOTE_LOG).parent.mkdir(parents=True, exist_ok=True)
        (home / over.REMOTE_LOG).write_text("2099-01-01 00:00:00,000 : INFO : x : later\n")

        over.main(game_dir, None, None, list_only=False, logs=True)

        expect(capsys.readouterr().out).to_contain("the machine's log:")

    def it_says_what_went_wrong(game_dir, home, capsys):
        expect(over.main(game_dir, None, None, list_only=False, logs=False)).to_equal(1)
        expect(capsys.readouterr().err).to_contain("vuk over:")


def describe_reaching_the_machine():
    def _answers(monkeypatch, returncode=0, stdout="", stderr="", error=None):
        import subprocess

        calls = []

        def run(command, **options):
            calls.append(command)
            if error is not None:
                raise error
            return subprocess.CompletedProcess(command, returncode, stdout, stderr)

        monkeypatch.setattr(over.subprocess, "run", run)
        return calls

    def it_runs_commands_as_vukery_over_ssh(monkeypatch):
        calls = _answers(monkeypatch, stdout="a.jsonl\n")

        said = over.Machine("gp.local").run("ls")

        expect(said).to_equal("a.jsonl\n")
        expect(calls[0][0]).to_equal("ssh")
        expect(calls[0][-2:]).to_equal(["vukery@gp.local", "ls"])

    def it_copies_files_with_scp(monkeypatch, tmp_path):
        calls = _answers(monkeypatch)

        over.Machine("gp.local").fetch("game/log/vukery.log", tmp_path / "x.log")

        expect(calls[0][:2]).to_equal(["scp", "-q"])

    def it_says_what_the_machine_said_when_it_fails(monkeypatch):
        _answers(monkeypatch, returncode=1, stderr="Permission denied")

        with pytest.raises(OverError, match="gp.local: Permission denied"):
            over.Machine("gp.local").run("ls")

    def it_says_when_it_cant_reach_it(monkeypatch):
        _answers(monkeypatch, error=OSError("no route"))

        with pytest.raises(OverError, match="Can't reach gp.local: no route"):
            over.Machine("gp.local").run("ls")
