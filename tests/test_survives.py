"""vuk what survives: each function in a game's modes broken in turn, and whether a spec notices."""

import textwrap

import pytest

from tests.helpers import basic_machine
from vukery.cli import main
from vukery.survives import functions, report, survives
from vukery.testing import expect

MODE = '''
    """Scores the target. Counts the slings, which nothing checks."""

    from vukery import Mode, on


    class Base(Mode):
        start_on = "ball_started"

        @on.switch("s_target")
        def score_target(self):
            """A docstring isn't where it's broken."""
            self.player.score += 1000

        @on.switch("s_left_sling")
        def count_sling(self):
            self.slings = getattr(self, "slings", 0) + 1

        def nothing(self):
            pass

        def numbers(self):
            yield 1
'''

SPEC = '''
    from vukery.testing import expect


    def describe_the_target():
        def it_scores(game):
            game.start_game()

            game.switch("s_target")
            game.switch("s_left_sling")

            expect(game.player.score).to_equal(1000)
'''


@pytest.fixture
def folder(tmp_path):
    return basic_machine(
        tmp_path,
        files={"modes/base/mode.py": MODE, "tests/test_basic.py": SPEC},
    )


def describe_the_functions_it_breaks():
    def it_finds_each_that_does_something(folder):
        names = [f.name for f in functions(folder, "modes/base")]

        expect(names).to_equal(["score_target", "count_sling", "numbers"])

    def it_breaks_one_after_its_docstring(folder):
        target = functions(folder, "modes/base")[0]
        source = (folder / target.path).read_text()

        broken = target.broken(source)

        expect(broken).to_contain('"""A docstring isn\'t where it\'s broken."""\n        return\n')

    def it_keeps_a_generator_a_generator(folder):
        numbers = functions(folder, "modes/base")[-1]
        source = (folder / numbers.path).read_text()

        expect(numbers.broken(source)).to_contain("return\n        yield\n")

    def it_takes_a_folder_as_a_whole(folder):
        (folder / "modes" / "base_two").mkdir()
        (folder / "modes" / "base_two" / "mode.py").write_text(textwrap.dedent(MODE))

        paths = {f.path for f in functions(folder, "modes/base/")}

        expect(paths).to_equal({"modes/base/mode.py"})


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """One run, for the specs below: each runs the game's specs several times."""
    folder = basic_machine(
        tmp_path_factory.mktemp("run"),
        files={"modes/base/mode.py": MODE, "tests/test_basic.py": SPEC},
    )
    before = (folder / "modes" / "base" / "mode.py").read_text()
    results = survives(folder, "modes/base", say=str)
    return folder, before, results


def describe_a_run():
    def it_says_which_no_spec_notices(run):
        _, _, results = run

        outcomes = {r.function.name: r.outcome for r in results}

        expect(outcomes).to_equal(
            {"score_target": "caught", "count_sling": "survived", "numbers": "unrun"},
        )

    def it_leaves_the_games_files_alone(run):
        folder, before, _ = run

        expect((folder / "modes" / "base" / "mode.py").read_text()).to_equal(before)

    def it_reports_them(run):
        _, _, results = run

        text = report(results)

        expect(text).to_start_with("1 of 3 functions broken, and a spec noticed.")
        expect(text).to_contain("every spec still passed")
        expect(text).to_contain("  modes/base/mode.py:16 count_sling")
        expect(text).to_contain("No spec runs these:\n  modes/base/mode.py:22 numbers")


def describe_vuk_what_survives():
    def it_says_so_without_modes(tmp_path):
        expect(main(["-C", str(tmp_path), "what", "survives"])).to_equal(1)
