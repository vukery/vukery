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

## The rig

`game` is a `GameRig`: it runs the game in the `test` environment. Nothing
happens until the test does something. A spec that needs the machine another
way makes its own, with `GameRig(game_folder, ...)`, and stops it
(`rig.stop()`).

| Option | Default | |
|---|---|---|
| `will_fill_troughs` | `True` | Every trough switch starts active (all balls home); other ball devices start empty |
| `will_simulate_balls` | `True` | An ejected ball leaves the trough by itself, and lands in its eject target (a plunger lane, say) |
| `data_dir` | a temporary folder | Where the machine keeps its data (high scores…). Specs never write into the machine folder; pass another rig's `machine.data_dir` to read what it saved |

### Actions

| | |
|---|---|
| `game.switch("s_target")` | Tap a switch (active, then inactive) |
| `game.switch("s_a", "s_b")` | Several switches at the same moment |
| `game.switch("s_hole", state="active")` | Set a switch and leave it |
| `game.switch("s_hole", hold=2)` | Tap, holding it for 2 seconds |
| `game.switch("s_spinner", times=5, every=0.05)` | Repeated taps |
| `game.advance(3)` | Let 3 seconds pass |
| `game.start_game(players=2)` | Press start (a switch tagged `start`) once per player |
| `game.drain()` | Return a ball to the trough, then let a second pass once it's counted (a ball waiting in a plunger lane is shot first; one on its way to the playfield gets there first) |
| `game.drain(is_saved=False)` | The same, with the ball saves over: it's lost for good |
| `game.plunge()` | Shoot the ball waiting in the plunger lane |
| `game.settle()` | Let every ball device count the balls it holds (a switch must be still for 500ms first) |
| `game.post("event_name", **args)` | Post an event |
| `game.cue("frenzy")` | Get to where a mode starts, by its [cue](../modes/index.md#cues), as `vuk me`'s mode list does |
| `game.finish_sound("jackpot")` | A sound with [events](../media/sound.md#when-a-sound-starts-and-ends) gets to its end |
| `game.random(True, "l_lane_b")` | Fix what chance picks next ([below](#fixing-what-chance-picks)) |

There's one method per action. "Hold a switch, then wait" is two calls:

```python
game.switch("s_hole", state="active")
game.advance(2)
```

### Fixing what chance picks

Game code picks with `self.machine.random`, the machine's one source of
chance, never Python's `random` module. It's a `random.Random`, with one
more method, `chance(percent)`:

```python
award = self.machine.random.choice(["points", "extra_ball", "light_lock"])
if self.machine.random.chance(25):      # a 25% chance
    ...
```

`game.random(...)` fixes the next picks, in order. Each value goes to one
`chance` (`True` or `False`), `choice` (one of what it's offered), `randint`
(an int in its range) or `random` (a float) call. Once they're used, picks are
by chance again. A value the call can't return fails the spec at that call,
saying which call it was:

```python
def it_awards_the_mystery(game):
    game.random("extra_ball")
    game.switch("s_mystery_hole")
    expect(game.player.extra_balls).to_equal(1)
```

`game.random(seed=3)` starts the picks over from a seed instead, for specs that
play many picks and only need the same ones on every run.

### Flaky specs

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

### What you can check

| | |
|---|---|
| `game.player` | The current player (`.score`, `.ball`, `.number`, your variables) |
| `game.game` | The running game, or `None` |
| `game.mode("base")` | A mode |
| `game.switches("s_target")` | A switch |
| `game.lights("l_lane_a")` | A light |
| `game.segment_displays("display1")` | A segment display |
| `game.coils("c_knocker")` | A coil |
| `game.scene()`, `game.overlays()`, `game.screen()`, `game.images()` | The scene on a display, the overlays over it, its texts and its images ([Displays and scenes](../media/scenes.md#testing-whats-on-screen)) |
| `game.sounds()` | The sounds played, in order ([Sound](../media/sound.md)) |
| `game.last_posted("event")`, `game.times_posted("event")` | An event's last arguments, and how many times it was posted |
| `game.times_played("sound")` | How many times a sound (or any sound of a pool) was played |
| `game.machine` | Everything else |

### Expectations

| | |
|---|---|
| `expect(value).to_equal(x)` / `.not_to_equal(x)` | |
| `expect(value).to_be(x)` / `.not_to_be(x)` | the very same object (`is`), or not |
| `expect(value).to_be_true()` / `.to_be_false()` | |
| `expect(value).to_be_none()` / `.not_to_be_none()` | |
| `expect(value).to_contain(x)` / `.not_to_contain(x)` | `in` a list, a string, a dict |
| `expect(text).to_start_with(x)` / `.to_end_with(x)` | |
| `expect(text).to_match(r"^\d{6}$")` | a regular expression (`re.search`) |
| `expect(value).to_be_greater_than(x)` / `.to_be_less_than(x)` | |
| `expect(value).to_be_close_to(x, within=0.01)` | for floats (`within` defaults to 0.000001) |
| `expect(game.mode("base")).to_be_running()` / `.to_be_stopped()` | |
| `expect(game.switches("s_hole")).to_be_active()` / `.to_be_inactive()` | |
| `expect(game.lights("l_lane_a")).to_be_on()` / `.to_be_off()` | any color but black, once its fade is done |
| `expect(game.lights("l_lane_a")).to_have_color("orange")` | a name, hex or `(r, g, b)` |
| `expect(game.segment_displays("display1")).to_show("1986")` | its text as given (`""`: blank); `is_flashing=True` or `False` checks that too |
| `expect(game).to_be_flashing("l_lane_a")` / `.not_to_be_flashing(...)` | it changes over the next 2 seconds (`within=`), which pass |
| `expect(game.coils("c_knocker")).to_have_pulsed()` / `.not_to_have_pulsed()` | `times=` for exactly that many |
| `expect(game).to_have_posted("ball_started")` | posted at least once |
| `expect(game).to_have_posted("ball_started", times=2)` | exactly twice |
| `expect(game).not_to_have_posted("game_ended")` | |
| `expect(game).to_have_played("ping")` / `.not_to_have_played("ping")` | a sound or a pool; `times=` as for events |
| `expect(game).to_be_playing("theme")` / `.not_to_be_playing("theme")` | played, and nothing has stopped it. Specs don't know how long a file is, so one that doesn't loop counts until its mode stops |

A matcher that's missing is added to `vukery.testing`, never written as a
bare `assert`.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](coming-from-mpf.md).

| MPF test case | vukery |
|---|---|
| `hit_and_release_switch("s")` | `game.switch("s")` |
| `hit_switch_and_run("s", t)` | `game.switch("s", state="active")` then `game.advance(t)` |
| `release_switch_and_run("s", t)` | `game.switch("s", state="inactive")` then `game.advance(t)` |
| `hit_and_release_switches_simultaneously(["a", "b"])` | `game.switch("a", "b")` |
| `advance_time_and_run(t)` | `game.advance(t)` |
| `start_game()` | `game.start_game()` |
| `drain_one_ball()` | `game.drain()` |
| `assertModeRunning("base")` | `expect(game.mode("base")).to_be_running()` |
| `assertLightOn("l")`, `assertLightOff("l")`, `assertLightColor("l", c)` | `expect(game.lights("l")).to_be_on()`, `.to_be_off()`, `.to_have_color(c)` |
| `assertLightFlashing("l")` | `expect(game).to_be_flashing("l")` |
| `assertPlayerVarEqual(1000, "score")` | `expect(game.player.score).to_equal(1000)` |
| `assertEventCalled("x")` (with `mock_event`) | `expect(game).to_have_posted("x")` |
| `patch("...random.randint")` | `game.random(...)` |
| a feature turned off while specs run, so its chance can't get in the way | its picks fixed in the specs that need them; `vuk you` [finds the ones that don't](#flaky-specs) |
