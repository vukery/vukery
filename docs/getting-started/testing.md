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


## How specs are written

These are the conventions vukery's own specs, [COMBAT](https://github.com/deathsave/combat)'s
and [Grand Prix](https://github.com/deathsave/grand-prix)'s follow.

- **Every rule has a spec**: what a player would see the game do, as you'd tell them.
  A rule that's written down (a mode's docstring, the game's rules) and has no spec
  isn't done.
- **A file for each feature**, `tests/test_<feature>.py`, with a docstring that says
  what it covers: `test_multiballs.py`, `test_bonus.py`, `test_shaker.py`.
- **`describe_` names what's being specced, `context_` the situation, `it_` what
  happens**, so the tree reads as sentences: *The jackpot, in multiball: it pays
  double.* Name a spec for what a player notices (`it_pays_double`), never for how
  the code does it (`it_sets_the_multiplier_var`).
- **Each spec gets there, does one thing, and checks what happened,** with a blank
  line between the three. It starts its own game (`game` is a new one each time) and
  never counts on another spec having run.
- **Check what a player would notice**: the score, the lights, the sounds and
  callouts, the screen, the coils, the next mode. Reach into `game.machine` only for
  what has no matcher, and add the matcher to `vukery.testing` when it's needed twice.
- **`expect(...)` only,** never a bare `assert`.
- **Fix what chance picks** with `game.random(...)`, or `game.random(seed=...)` for a
  spec that plays many picks.
- **Where a spec starts is a step of its own**, shared in `tests/playing.py`
  (`plunged(game)`, `in_multiball(game)`), with a docstring that says where the game
  is once it's done. Fixtures in `conftest.py` are for what every spec in a folder
  needs.
- **Timing is checked on both sides of its edge**: not yet at 0.9 seconds, done at
  1.1, so a spec fails if the time changes either way.
- **Name the numbers** a spec checks when the game names them too: import the
  constant (`from modes.bonus.mode import PER_LANE`), or write it as the rule says
  (`50_000`).

### In isolation, and whole games

Most specs are about one thing: a mode, a shot, a device, each started where its
rule starts (by its [cue](../modes/index.md#cues), or a step in `playing.py`). They
should cover everything a mode does on its own: each shot, each light and sound,
what it does as it starts and as it ends, and what ends it (a drain, a tilt, its
time running out).

A few specs play **whole games**, from start to game over, with switches only, the
way a player would. They catch what the others can't: a mode that leaves something
behind for the next one, a ball that goes missing between modes, a second game that
won't start. Put them in `tests/test_a_whole_game.py`, seed chance, and keep them
few: one through the main multiball, one with two players, one through the game's
deepest mode is plenty.

### Finding what isn't specced

Coverage (`vuk you` prints it) says what code the specs ran, not what they checked.
To find a rule with no spec, break it: **`vuk what survives`** puts a `return` at the
top of each function in `modes/`, in turn, and runs the specs that run it. If none
fails, nothing checks what that function does. Either it needs a spec, or the
function does nothing a player could notice and can go.

```text
$ vuk what survives modes/bombs_dropped
Running the specs once, to see which run what...
modes/bombs_dropped/mode.py:45 mode_start: caught
modes/bombs_dropped/mode.py:67 lock_no_more: survived
...
8 of 9 functions broken, and a spec noticed.

Broken, and every spec still passed: spec what they do, or take them out.
  modes/bombs_dropped/mode.py:67 lock_no_more
```

It works in a copy of the game, so your files never change, and it takes a while:
about a minute for every 20 functions. A path (`modes/bombs_dropped`, or one file)
breaks only what's under it. Like `vuk you --entirely`, it's for before a release.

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
| `game.wait_for(lambda: ...)` | Let time go by until it's true (`most=60` seconds, or the spec fails) |
| `game.play_out()` | The rest of the game: each ball plunged and lost for good, each high score signed (start, a letter at a time), until the game is over |
| `game.at_power_on("s_hole", empty=["s_trough3"])` | Where the balls were when the machine was turned on (and drop targets that were down): first thing in a spec, as the machine sends them on a moment after it starts |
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
| `game.mode("base")` | A mode (`.is_running()`, for a step that waits on one) |
| `game.switches("s_target")` | A switch |
| `game.lights("l_lane_a")` | A light |
| `game.segment_displays("display1")` | A segment display |
| `game.coils("c_knocker")` | A coil (`.hw_driver.pulses`: each pulse's `power` and `duration`, in ms) |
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


## Examples

Each starts the way a spec in a real game does. `plunged(game)` and the like are
steps from the game's own `tests/playing.py` (Grand Prix's has `plunged`, `racing`, `lap`).

### A shot, and what it shows and plays

```python
def describe_the_scoop():
    def it_pays_and_calls_it_out(game):
        plunged(game)
        before = game.player.score

        game.switch("s_scoop")

        expect(game.player.score - before).to_equal(5_000)
        expect(game).to_have_played("scoop_callout", times=1)
        expect(game.scene()).to_equal("scoop_award")
        expect(game.screen()).to_contain("5,000")
```

### Lights

```python
def describe_the_lanes():
    def it_lights_a_lane_as_its_rolled_over(game):
        plunged(game)

        game.switch("s_lane_a")

        expect(game.lights("l_lane_a")).to_have_color("white")

    def it_flashes_them_all_once_theyre_all_lit(game):
        plunged(game)

        game.switch("s_lane_a", "s_lane_b", "s_lane_c")

        expect(game).to_be_flashing("l_lane_a")
```

### A mode, from its cue to its end

```python
def describe_frenzy():
    def it_starts_on_its_cue(game):
        game.cue("frenzy")

        expect(game.mode("frenzy")).to_be_running()

    def it_ends_after_30_seconds(game):
        game.cue("frenzy")

        game.advance(29.9)
        expect(game.mode("frenzy")).to_be_running()
        game.advance(0.2)
        expect(game.mode("frenzy")).to_be_stopped()

    def it_ends_with_the_ball(game):
        game.cue("frenzy")

        game.drain(is_saved=False)

        expect(game.mode("frenzy")).to_be_stopped()

    def context_in_multiball():
        def it_pays_double(game):
            game.cue("multiball")
            game.cue("frenzy")
            before = game.player.score

            game.switch("s_spinner")

            expect(game.player.score - before).to_equal(2 * 100)
```

### Coils, and how hard they fire

`to_have_pulsed` counts pulses. A coil's `hw_driver.pulses` has each one's power
and milliseconds, for a game that fires a coil harder as it goes:

```python
def describe_the_kickback():
    def it_kicks_the_ball_back_after_a_second(game):
        plunged(game)

        game.switch("s_kickback", state="active")

        game.advance(0.9)
        expect(game.coils("c_kickback")).not_to_have_pulsed()
        game.advance(0.2)
        expect(game.coils("c_kickback")).to_have_pulsed(times=1)

def describe_the_shaker():
    def it_shakes_harder_as_they_climb(game):
        game.cue("pops_frenzy")

        game.switch("s_pop", times=10, every=1)

        durations = [pulse.duration for pulse in game.coils("c_shaker").hw_driver.pulses]
        expect(durations).to_equal([80] * 3 + [160] * 4 + [255] * 3)
```

### Events

```python
def describe_the_jackpot():
    def it_tells_the_other_modes(game):
        game.cue("multiball")

        game.switch("s_ramp")

        expect(game).to_have_posted("jackpot", times=1)
        expect(game.last_posted("jackpot")["points"]).to_equal(1_000_000)
```

### Segment displays

```python
def describe_the_score_displays():
    def it_shows_each_players_score(game):
        game.start_game(players=2)

        expect(game.segment_displays("display1")).to_show("0")
        expect(game.segment_displays("display3")).to_show("")
```

### A ball left in a hole

```python
def describe_power_on():
    def it_kicks_out_a_ball_left_in_the_scoop(game):
        game.at_power_on("s_scoop", empty=["s_trough3"])

        game.advance(3)

        expect(game.coils("c_scoop")).to_have_pulsed(times=1)
```

### A whole game

```python
# tests/test_a_whole_game.py
"""Whole games, start to game over, played only with switches, the way a player would."""

from vukery.testing import expect

SEED = 1986


def describe_a_whole_game():
    def it_goes_from_start_to_game_over_through_multiball(game):
        game.random(seed=SEED)
        game.switch("s_start")
        game.wait_for(lambda: game.switches("s_plunger_lane").state == 1)
        game.plunge()

        game.switch("s_lock", times=3)                    # three locks: multiball
        expect(game.mode("multiball")).to_be_running()
        game.drain(is_saved=False)
        game.wait_for(lambda: not game.mode("multiball").is_running())
        expect(game.game.balls_in_play).to_equal(1)

        game.drain(is_saved=False)
        expect(game.mode("bonus")).to_be_running()
        game.play_out()

        expect(game.mode("attract")).to_be_running()
        game.switch("s_start")                            # and another one starts
        expect(game.game).not_to_be_none()
```

[COMBAT](https://github.com/deathsave/combat)'s and
[Grand Prix](https://github.com/deathsave/grand-prix)'s `tests/test_a_whole_game.py` are whole
games played this way.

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
