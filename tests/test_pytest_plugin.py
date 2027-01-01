"""The plugin a machine's specs run with: its `game`, and the specs' history (tests/log/specs.json).

vukery's own specs run without it (`-p no:vukery`), so these run a machine's specs with it, in a
pytest of their own (pytester), in this process."""

import json
import shutil
from pathlib import Path

import pytest

from tests.helpers import NOT_COPIED
from vukery.testing import expect

pytest_plugins = ["pytester"]

BASIC = Path(__file__).parents[1] / "examples" / "basic"

SPECS = '''
from vukery.testing import expect


def describe_the_machine():
    def it_starts_a_game(game):
        game.start_game()
        expect(game.player.ball).to_equal(1)

    def it_leaves_something_to_chance(game):
        game.machine.random.choice(["a", "b"])
        expect(True).to_equal(False)
'''


@pytest.fixture
def machine(pytester):
    shutil.copytree(BASIC / "config", pytester.path / "config")
    shutil.copytree(BASIC / "modes", pytester.path / "modes", ignore=NOT_COPIED)
    pytester.makepyfile(**{"tests/test_machine": SPECS})
    pytester.makeini("[pytest]\ndescribe_prefixes = describe_\n")
    return pytester


def _run(machine, *args):
    return machine.runpytest_inprocess("-p", "no:cacheprovider", *args)


def _history(machine):
    return json.loads((machine.path / "tests" / "log" / "specs.json").read_text())


def describe_the_specs_plugin():
    def it_gives_each_spec_the_game_in_its_folder(machine):
        result = _run(machine, "-k", "starts")
        result.assert_outcomes(passed=1, deselected=1)

    def it_keeps_each_specs_results(machine):
        _run(machine)
        specs = json.dumps(_history(machine))
        expect(specs).to_contain("it_starts_a_game")
        expect(specs).to_contain("it_leaves_something_to_chance")

    def it_says_a_failed_spec_left_something_to_chance(machine):
        result = _run(machine)
        expect(result.stdout.str()).to_contain("left to chance")

    def it_writes_which_specs_passed_when_asked(machine):
        results = machine.path / "results.json"

        _run(machine, f"--vukery-results={results}", "--vukery-no-history")

        passed = json.loads(results.read_text())
        expect(sorted(passed.values())).to_equal([False, True])
        expect((machine.path / "tests" / "log").exists()).to_equal(False)

    def it_fixes_a_picks_outcome_when_told(machine):
        result = _run(machine, "-k", "chance", "--vukery-outcome=nowhere.py:1=0")
        result.assert_outcomes(failed=1, deselected=1)

    def it_finds_no_machine_without_a_config_folder(tmp_path):
        from vukery.pytest_plugin import game_folder

        with pytest.raises(LookupError, match="machine folder"):
            game_folder(tmp_path / "tests" / "test_x.py")
