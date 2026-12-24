# Testing a game

vukery games are tested with RSpec-style specs (pytest with
[pytest-describe](https://pypi.org/project/pytest-describe/)), on virtual
time: a test of a whole 3-ball game runs in a fraction of a second.

```python
from vukery.testing import expect


def describe_base_mode():
    def it_scores_the_target(game):
        game.start_game()
        game.switch("s_target")
        expect(game.player.score).to_equal(1000)

    def describe_after_a_drain():
        def it_starts_ball_two(game):
            game.start_game()
            game.drain()
            expect(game.player.ball).to_equal(2)
```

**`game` is your game, running.** vukery gives it to every spec that
names it, a new one each time. If your specs all start somewhere else, define
your own in `tests/conftest.py`; it can build on that one:

```python
@pytest.fixture
def game(game):
    game.start_game()
    return game
```

Writing them is [the next page](writing-specs.md), and there are
[examples](examples.md) of each kind.

## Running them

Run them with `vuk you` from the machine folder. It:
- always uses the test environment;
- measures how much of the machine's code (`modes/`) the specs run, and
  prints the coverage after the results (`--no-cov` turns that off);
- passes any other arguments to pytest, e.g. `vuk you -k scoring`.

Coverage needs pytest-cov, which machines made with `vuk it` have. In an
older machine, add it with `uv add --dev pytest-cov`.

### A coverage floor

To keep coverage from slipping, give it a floor in the machine's
`pyproject.toml`:

```toml
[tool.coverage.report]
fail_under = 90        # vuk you fails the whole suite under 90%
```

A run of the whole suite under the floor fails, even when every spec passes:
CI catches it. A run of some of the specs (a path, `-k`, `-x`, `--lf`…) never
does, since it leaves the rest of the code unrun. vukery holds its own
specs to 95%.

### Every core

`vuk you` runs the whole suite on all of the computer's cores at once, with
pytest-xdist: Grand Prix's 256 specs take 25 seconds instead of two and a half
minutes. Specs finish in any order, so each starts its own game (the `game`
fixture does) and none counts on another.

Some of the specs (`vuk you tests/test_bonus.py`, `-k scoring`) run one after
the other, as do ones you're debugging (`-s`, `--pdb`, `-x`). `vuk you -n 0` runs
them all that way. Machines made with `vuk it` have pytest-xdist; in an older
one, add it with `uv add --dev pytest-xdist`.

The specs print as a tree:

```text
Base mode:
  ✓ It scores the target

  After a drain:
    ✓ It starts ball two
```

## Flaky specs

A pick a spec doesn't fix is made by chance, differently on every run. A spec
that only passes with some outcomes passes most of the time and fails now and
then: it's flaky. `vuk you` keeps track, and finds out why.

- **It keeps each spec's history** in `tests/log/specs.json` (git-ignored, with
  `log/`): its last 20 results, the code they ran against, and the picks it left
  to chance, by where the game made them (`modes/racing_gods/mode.py:55`).
- **A spec that has passed and failed with the same code is flaky.** A spec that
  fails after a change and passes once it's fixed isn't.
- **For a flaky spec, `vuk you` hunts for the outcome it fails on.** It runs the
  spec once for each outcome of each pick it leaves to chance: every option of a
  `choice`, both answers of a `chance`, the ends and middle of a `randint` or
  `random`. An outcome the spec fails on is run again on its own, to make sure it
  wasn't another pick's doing. Then it says how to fix the spec:

```text
tests/test_green_flag.py::describe_the_multiplier::it_doesnt_for_good_laps_apart is flaky: it passed 34 and failed 1 of 35 runs with this code.
    It fails when the pick at modes/racing_gods/mode.py:55 (choice of 11) gives "racing_gods_slipstream".
    Fix it in the spec, before that pick: game.random("green_flag_smooth_sailing")
```

What it finds is kept with the code, so the same code isn't hunted twice. A
failed spec that left picks to chance is named at the end of the run, so you know
it may have been chance.

**`vuk you --entirely`** hunts every spec that leaves picks to chance, flaky or
not yet, to find the ones that can fail before they do. It takes longer (all the
specs that pick at one place run together, once per outcome): a few minutes for
a whole game, so it's for before a release, not every run.

## Finding what isn't specced

Coverage says what code the specs ran, not what they checked. **`vuk what
survives`** finds the rules with no spec: it breaks each function in `modes/` in
turn and runs the specs, and lists the ones that still pass. See
[What survives](../tools/survives.md).
