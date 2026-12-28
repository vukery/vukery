"""examples/display: what the display shows through a game."""

from vukery.testing import expect

# `game` comes from vukery. It includes a media controller in the same process, so specs can
# check what's on screen (game.scene(), game.screen()) without opening a window.


def describe_display():
    def describe_media_controller():
        def it_loads_one_for_its_display(game):  # displays: main in the config
            # vuk us starts one media controller per display in the config
            expect(game.machine.media_controllers()).to_equal(["main"])

    def describe_between_games():
        def it_shows_press_start(game):
            expect(game.scene()).to_equal("start_screen")
            expect(game.screen()).to_equal(["vukery", "PRESS START"])
            expect(game.images()).to_equal(["stars"])   # the pictures on screen, by name

    def describe_during_a_game():
        def it_shows_the_score_and_ball(game):
            game.start_game()
            expect(game.scene()).to_equal("score")
            expect(game.screen()).to_equal(["0", "PLAYER 1   BALL 1"])  # the text, as drawn

        def it_beeps_when_the_target_is_hit(game):
            game.start_game()
            game.switch("s_target")
            expect(game).to_have_played("target_hit")   # assets/sounds/target_hit.wav

        def it_updates_the_score_as_it_changes(game):
            game.start_game()
            game.switch("s_target")
            game.switch("s_target")
            expect(game.screen()[0]).to_equal("2,000")

        def it_shows_the_next_ball(game):
            game.start_game()
            game.drain()
            expect(game.screen()[1]).to_equal("PLAYER 1   BALL 2")

        def it_follows_whose_turn_it_is(game):
            game.start_game(players=2)
            game.switch("s_target")
            game.drain()
            expect(game.screen()).to_equal(["0", "PLAYER 2   BALL 1"])

        def it_scores_either_slingshot(game):  # the slingshots group, in base's scoring
            game.start_game()
            game.switch("s_right_sling")
            expect(game.player.score).to_equal(10)

    def describe_the_hurry_up():
        def it_counts_down_on_the_display(game):
            game.start_game()
            game.switch("s_left_sling")
            expect(game.screen()).to_equal(["HURRY UP", "20,000"])

            game.advance(5)

            expect(game.screen()).to_equal(["HURRY UP", "11,000"])   # halfway down

        def it_turns_rays_behind_it(game):
            game.cue("hurry_up")

            expect(game.shaders()).to_equal(["rays"])             # the shaders, by name

        def it_pays_what_its_worth_when_the_target_is_hit(game):
            game.start_game()
            game.switch("s_left_sling")
            game.advance(5)

            game.switch("s_target")

            # the sling, the hurry-up, the target
            expect(game.player.score).to_equal(10 + 11_000 + 1000)
            expect(game.scene()).to_equal("score")

        def it_runs_out(game):
            game.cue("hurry_up")         # the mode's cue: a game, and the left sling

            game.advance(11)

            expect(game.mode("hurry_up")).to_be_stopped()

    def describe_the_storm():
        def it_strikes_lightning_over_the_score(game):
            game.cue("storm")              # a game, and the right sling

            expect(game.overlays()).to_equal(["lightning"])
            expect(game.shapes()).to_contain("line")           # the shapes, by kind
            expect(game.screen()).to_contain("10")             # the score, under it

        def it_clears_after_a_second(game):
            game.cue("storm")

            game.advance(1)

            expect(game.overlays()).to_equal([])

    def describe_after_the_game():
        def it_goes_back_to_press_start(game):
            game.start_game()
            game.drain()
            game.drain()
            game.drain()
            expect(game.scene()).to_equal("start_screen")
