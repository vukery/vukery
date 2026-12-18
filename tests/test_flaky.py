"""Flaky specs: the picks a spec leaves to chance, the specs' history, and the hunt for the
outcome a flaky spec fails on."""

import inspect
import json
import os
import subprocess
import sys

import pytest

from tests.helpers import basic_machine
from vukery.core import chance
from vukery.core.chance import MachineRandom
from vukery.flaky import CONFIRM, RUNS_KEPT, Finding, History, fingerprint, hunt, report
from vukery.testing import expect

LUCKY = """
from vukery import Mode, on


class Lucky(Mode):
    start_on = "ball_started"
    player_vars = {"luck": ""}

    @on.switch("s_target")
    def draw(self):
        self.player.luck = self.machine.random.choice(["good", "good", "bad"])
"""

LUCKY_SPEC = """
from vukery.testing import expect


def describe_luck():
    def it_is_good(game):
        game.start_game()
        game.switch("s_target")
        expect(game.player.luck).to_equal("good")

    def it_is_good_when_fixed(game):
        game.start_game()
        game.random("good")
        game.switch("s_target")
        expect(game.player.luck).to_equal("good")
"""


def _line():
    """The line that called this one."""
    frame = inspect.currentframe()
    return frame.f_back.f_lineno if frame and frame.f_back else 0


@pytest.fixture
def left(monkeypatch):
    """What this spec's picks leave to chance (the plugin's list, kept apart)."""
    picks = []
    monkeypatch.setattr(chance, "LEFT_TO_CHANCE", picks)
    return picks


def describe_picks_left_to_chance():
    def it_records_where_each_was_made_and_its_outcomes(left):
        MachineRandom(seed=1).choice(["a", "b"])
        expect(left[0].where).to_equal(f"{__file__}:{_line() - 1}")
        expect(left[0].outcomes).to_equal(("a", "b"))

    def it_tries_a_ranges_ends_and_middle(left):
        MachineRandom(seed=1).randint(1, 11)
        expect(left[0].outcomes).to_equal((1, 6, 11))

    def it_leaves_out_what_a_spec_fixed_and_a_choice_of_one(left):
        random = MachineRandom(seed=1)
        random.force(True)
        random.chance(50)
        random.choice(["only"])
        expect(left).to_equal([])

    def it_gives_the_outcome_a_hunt_asks_for(monkeypatch):
        random = MachineRandom(seed=1)
        monkeypatch.setattr(chance, "OUTCOMES", {f"{__file__}:{_line() + 1}": "c"})
        picked = [random.choice(["a", "b", "c"]) for _ in range(5)]
        expect(picked).to_equal(["c"] * 5)


def describe_the_history():
    def it_says_a_spec_is_flaky_once_it_has_passed_and_failed_with_the_same_code(tmp_path):
        history = History(tmp_path)
        history.record("spec", "abc", True, [])
        expect(history.flaky("abc")).to_equal([])
        history.record("spec", "abc", False, [])
        expect(history.flaky("abc")).to_equal(["spec"])

    def it_doesnt_count_a_failure_fixed_by_a_change(tmp_path):
        history = History(tmp_path)
        history.record("spec", "before", False, [])
        history.record("spec", "after", True, [])
        expect(history.flaky("after")).to_equal([])

    def it_keeps_the_last_runs_in_tests_log(tmp_path):
        history = History(tmp_path)
        for _ in range(RUNS_KEPT + 5):
            history.record("spec", "abc", True, [])
        history.save()
        expect(len(History(tmp_path).results("spec", "abc"))).to_equal(RUNS_KEPT)
        expect((tmp_path / "tests" / "log" / "specs.json").is_file()).to_be_true()

    def it_fingerprints_the_code(tmp_path):
        (tmp_path / "modes").mkdir()
        (tmp_path / "modes" / "mode.py").write_text("A = 1\n")
        before = fingerprint(tmp_path)
        (tmp_path / "tests" / "log").mkdir(parents=True)
        (tmp_path / "tests" / "log" / "specs.json").write_text("{}")
        expect(fingerprint(tmp_path)).to_equal(before)          # its own history isn't code
        (tmp_path / "modes" / "mode.py").write_text("A = 2\n")
        expect(fingerprint(tmp_path)).not_to_equal(before)


PICK = {"where": "modes/lucky/mode.py:12", "call": "choice of 2", "outcomes": ['"good"', '"bad"']}


def describe_the_hunt():
    def it_finds_the_outcome_a_spec_fails_on():
        def run(where, outcome, specs):
            return dict.fromkeys(specs, outcome == '"good"')

        found = hunt({"spec": [PICK]}, run)
        bad_luck = Finding("modes/lucky/mode.py:12", "choice of 2", "bad", "good")
        expect(found["spec"]).to_equal(bad_luck)

    def it_runs_every_spec_that_picks_there_at_once():
        runs = []

        def run(where, outcome, specs):
            runs.append(specs)
            return dict.fromkeys(specs, True)

        hunt({"one": [PICK], "two": [PICK]}, run)
        expect(runs).to_equal([["one", "two"], ["one", "two"]])

    def it_drops_a_failure_that_doesnt_happen_again():
        calls = {"bad": 0}

        def run(where, outcome, specs):
            if outcome == '"bad"':
                calls["bad"] += 1
                return dict.fromkeys(specs, calls["bad"] != 2)   # it failed by another chance
            return dict.fromkeys(specs, True)

        found = hunt({"spec": [{**PICK}]}, run)
        expect(found["spec"]).to_be_none()
        expect(calls["bad"]).to_be_less_than(2 + CONFIRM)

    def it_says_how_to_fix_it():
        finding = Finding("modes/lucky/mode.py:12", "choice of 2", "bad", "good")
        said = report("spec", ["passed", "failed"], finding, left=True)
        expect(said).to_contain("is flaky: it passed 1 and failed 1 of 2 runs")
        expect(said).to_contain('gives "bad"')
        expect(said).to_contain('game.random("good")')


def describe_vuk_you():
    def it_keeps_each_specs_result_and_picks(tmp_path):
        files = {"modes/lucky/mode.py": LUCKY, "tests/test_luck.py": LUCKY_SPEC}
        folder = basic_machine(tmp_path, files=files)
        subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_luck.py"],
            cwd=folder,
            capture_output=True,
            check=False,
            env={**os.environ, "VUK_ENV": "test"},
        )
        specs = json.loads((folder / "tests" / "log" / "specs.json").read_text())["specs"]
        left_to_chance = specs["tests/test_luck.py::describe_luck::it_is_good"]["picks"]
        expect([pick["where"] for pick in left_to_chance]).to_equal(["modes/lucky/mode.py:11"])
        expect(left_to_chance[0]["outcomes"]).to_equal(['"good"', '"bad"'])
        fixed = specs["tests/test_luck.py::describe_luck::it_is_good_when_fixed"]["picks"]
        expect(fixed).to_equal([])
