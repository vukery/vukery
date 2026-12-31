# Writing specs

How a game's specs are written, and what they can do and check. Running them is
[Testing a game](index.md), and [Examples](examples.md) shows each kind.

## The conventions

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
  is once it's done. Specs import it as `from playing import plunged`: `tests/` isn't a
  package, so `from .playing` fails. Fixtures in `conftest.py` are for what every spec in a folder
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

**Setting a player variable posts its event for later:** `game.player.ramps = 3` posts
`player_ramps`, and its handlers run at the next `game.advance()`, as on the machine, where they
run once the handler that set it is done. `game.post(...)` runs its handlers before it returns.

**What the rig leaves to the spec:**

- a drop target whose switch is set active stays down: its reset coil's pulse doesn't raise it,
  so the spec sets it `"inactive"` again;
- slingshots and pop bumpers fire on the board, as hardware rules: `coil.pulses` counts only
  what the engine pulsed, so check what the hit scored;
- [ball search](../devices/ball-search.md) runs once the playfield is quiet for its timeout
  (15 seconds): a long `game.advance` with a ball out pulses coils, and a spec that waits that
  long hits a switch first, or expects it.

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

`game.random(...)` fixes the next picks, in order, whichever code makes them: a mode's, a
mystery's, a built-in's. (A sound pool's picks and `play_sound([...])`'s aren't the rules':
they're the media's, and leave these alone.) Each value goes to one
`chance` (`True` or `False`), `choice` (one of what it's offered), `randint`
(an int in its range) or `random` (a float) call. `sample(lanes, 2)` and `shuffle(lanes)` are a
`choice` for each item, so `game.random("c", "a")` fixes a sample of two. Once they're used, picks are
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

### What you can check

| | |
|---|---|
| `game.player` | The current player (`.score`, `.ball`, `.number`, your variables) |
| `game.game` | The running game, or `None` |
| `game.mode("base")` | A mode (`.is_running()`, for a step that waits on one) |
| `game.switches("s_target")` | A switch |
| `game.lights("l_lane_a")` | A light |
| `game.is_playing("theme")` | Whether a sound is playing: for a step that waits on one |
| `game.serial_port("score_displays")` | One of the game's [own boards](../hardware/serial-ports.md#testing-it) (`.written`) |
| `game.is_flashing("l_lane_a")` | Whether a light changes over the next 2 seconds (`within=`), which pass: for a step that waits on one |
| `game.segment_displays("display1")` | A segment display |
| `game.coils("c_knocker")` | A coil (`.hw_driver.pulses`: each pulse's `power` and `duration`, in ms) |
| `game.scene()`, `game.overlays()`, `game.screen()`, `game.images()`, `game.shaders()`, `game.shapes()` | The scene on a display, the overlays over it, its texts, its images, its shaders and its shapes ([Displays and scenes](../media/scenes.md#testing-whats-on-screen)) |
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
| `expect(port).to_have_written(b"10\n")` / `.not_to_have_written(...)` | a [serial port](../hardware/serial-ports.md#testing-it) was sent that in one write; `times=` as for events |
| `expect(game).to_be_playing("theme")` / `.not_to_be_playing("theme")` | played, and nothing has stopped it. Specs don't know how long a file is, so one that doesn't loop counts until its mode stops |

A matcher that's missing is added to `vukery.testing`, never written as a
bare `assert`.

## Coming from MPF

Names vukery changed from MPF's are all in [one table](../getting-started/coming-from-mpf.md).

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
| a feature turned off while specs run, so its chance can't get in the way | its picks fixed in the specs that need them; `vuk you` [finds the ones that don't](index.md#flaky-specs) |
