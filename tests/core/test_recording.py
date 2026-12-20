"""Recording each game a machine plays: what went into it, for vuk over."""

import json

import pytest

from tests.helpers import basic_machine
from vukery.core import recording
from vukery.core.recording import Recorder
from vukery.testing import GameRig, expect

LUCKY = """
    from vukery import Mode, on


    class Lucky(Mode):
        start_on = "ball_started"

        @on.switch("s_target")
        def hit(self):
            self.score(self.machine.random.choice([100, 1000, 10000]))
"""


@pytest.fixture
def game(tmp_path):
    rig = GameRig(basic_machine(tmp_path, files={"modes/lucky/mode.py": LUCKY}))
    recorder = Recorder(rig.machine, tmp_path / "recordings")   # the test environment records none
    recorder.start()
    rig.recorder = recorder
    yield rig
    rig.stop()


def _play(game, hits=2):
    """A game of three balls: ``hits`` on the target on the first."""
    game.start_game()
    game.switch("s_target", times=hits, every=0.5)
    for _ in range(3):
        game.drain(is_saved=False)
        game.advance(2)


def _lines(tmp_path):
    (path,) = sorted((tmp_path / "recordings").glob("*.jsonl"))
    return [json.loads(line) for line in path.read_text().splitlines()]


def describe_a_recording():
    def it_starts_with_the_versions_the_data_and_the_switches(game, tmp_path):
        _play(game)
        header, data, switches, *_ = _lines(tmp_path)

        expect(header["recording"]).to_equal(1)
        expect(header["game"]).to_start_with("machine")
        expect(isinstance(header["seed"], int)).to_be_true()
        expect(data).to_contain("data")
        expect(switches["switches"]["s_trough1"]).to_equal(1)    # the balls were home

    def it_has_each_switch_change_with_its_time(game, tmp_path):
        _play(game)
        lines = _lines(tmp_path)

        hits = [line for line in lines if line.get("switch") == "s_target"]
        expect([hit["state"] for hit in hits]).to_equal([1, 0, 1, 0])
        expect(hits[2]["t"] - hits[0]["t"]).to_be_close_to(0.5, within=0.01)

    def it_has_each_pick_and_where_it_was_made(game, tmp_path):
        _play(game)
        picks = [line for line in _lines(tmp_path) if "pick" in line]

        expect(len(picks)).to_equal(2)
        expect(picks[0]["where"]).to_equal("modes/lucky/mode.py:10")
        expect(picks[0]["got"]).to_equal([100, 1000, 10000][picks[0]["index"]])

    def it_ends_with_the_scores(game, tmp_path):
        _play(game)
        end = _lines(tmp_path)[-1]

        expect(end["end"]).to_equal("game_ended")
        expect(len(end["scores"])).to_equal(1)
        expect(end["scores"][0]).to_be_greater_than(0)

    def it_records_nothing_between_games(game, tmp_path):
        game.switch("s_target")
        expect(list((tmp_path / "recordings").glob("*.jsonl"))).to_equal([])

    def it_keeps_the_newest(game, tmp_path, monkeypatch):
        monkeypatch.setattr(recording, "KEEP", 2)
        for _ in range(3):
            _play(game, hits=0)

        expect(len(list((tmp_path / "recordings").glob("*.jsonl")))).to_equal(2)
