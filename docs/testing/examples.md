# Examples of specs

Each starts the way a spec in a real game does. `plunged(game)` and the like are
steps from the game's own `tests/playing.py` (Grand Prix's has `plunged`, `racing`, `lap`).

## A shot, and what it shows and plays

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

## Lights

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

## A mode, from its cue to its end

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

## Coils, and how hard they fire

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

## Events

```python
def describe_the_jackpot():
    def it_tells_the_other_modes(game):
        game.cue("multiball")

        game.switch("s_ramp")

        expect(game).to_have_posted("jackpot", times=1)
        expect(game.last_posted("jackpot")["points"]).to_equal(1_000_000)
```

## Segment displays

```python
def describe_the_score_displays():
    def it_shows_each_players_score(game):
        game.start_game(players=2)

        expect(game.segment_displays("display1")).to_show("0")
        expect(game.segment_displays("display3")).to_show("")
```

## A ball left in a hole

```python
def describe_power_on():
    def it_kicks_out_a_ball_left_in_the_scoop(game):
        game.at_power_on("s_scoop", empty=["s_trough3"])

        game.advance(3)

        expect(game.coils("c_scoop")).to_have_pulsed(times=1)
```

## A whole game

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
