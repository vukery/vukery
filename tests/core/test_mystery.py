"""A mystery: one of its prizes, by chance, after it spins."""

import shutil

import pytest

from tests.helpers import basic_machine
from vukery import Mystery
from vukery.core.mystery import PRIZE_SECONDS, SLIDE, SPINS_FOR, TURNS
from vukery.media.sounds import OWN_SOUNDS
from vukery.testing import GameRig, expect

HOLE = """
from vukery import Award, Mode, Mystery, Prize, Score, on
from vukery.shows import sound

from .scenes import big_points, small_points


def no_extra_ball_yet(mode):
    return not mode.player.extra_balls


class Hole(Mode):
    priority = 300
    start_on = "ball_started"

    mystery = Mystery(
        Prize(Award(extra_balls=1), "mystery_extra_ball", can_award=no_extra_ball_yet),
        Prize(Score(50_000), "mystery_big_points", show=sound("target_hit"), scene=big_points),
        Prize(None, "mystery_light_lock", weight=2),
        (5000, "mystery_small_points", sound("target_hit"), small_points),
    )
    quick = Mystery(
        Prize(1000, "quick_points"),
        Prize(2000, "quick_more"),
        spins_for=0,
        is_repeatable=False,
    )

    lone = Mystery(Prize(100, "lone_points"), spins_for=0, is_repeatable=False)
    plain = Mystery(Prize(100, "plain_points"), Prize(200, "plain_more"), slows="evenly")

    @on.event("collect")
    def collect(self):
        self.mystery.spin()

    @on.event("collect_quick")
    def collect_quick(self):
        self.quick.spin()

    @on.event("collect_plain")
    def collect_plain(self):
        self.plain.spin()

    @on.event("collect_lone")
    def collect_lone(self):
        self.lone.spin()
"""

SCENES = """
from vukery.media.scenes import Scene, Text, scene


@scene
def big_points():
    return Scene(Text("BIG POINTS"))


@scene
def small_points():
    return Scene(Text("SMALL POINTS"))
"""

SLID = 0.4                    # a scene's slide in or out is over


@pytest.fixture
def folder(tmp_path):
    files = {"modes/hole/mode.py": HOLE, "modes/hole/scenes.py": SCENES}
    return basic_machine(tmp_path, files=files, example="display")


@pytest.fixture
def game(folder):
    rig = GameRig(folder)
    rig.start_game()
    yield rig
    rig.stop()


def _spun(game, prize):
    """It has spun, and landed on ``prize``, whose scene has slid in."""
    game.random(prize)
    game.post("collect")
    game.advance(SPINS_FOR + SLIDE + 0.1)


def describe_a_mystery():
    def describe_while_it_spins():
        def it_ticks(game):
            game.post("collect")
            game.advance(0.1)
            expect(game).to_have_played("mystery_tick")

        def it_ticks_fast_at_first_then_slows_down(game):
            game.post("collect")
            game.advance(1)
            first = game.times_played("mystery_tick")
            game.advance(SPINS_FOR - 2)
            before_the_last = game.times_played("mystery_tick")
            game.advance(0.9)
            last = game.times_played("mystery_tick") - before_the_last

            expect(first).to_be_greater_than(2 * last)
            expect(last).to_be_greater_than(0)

        def it_ticks_as_each_scene_arrives(game):
            first_turn, _ = TURNS
            game.post("collect")
            game.advance(first_turn / 4)
            expect(game).not_to_have_played("mystery_tick")
            game.advance(first_turn / 2)
            expect(game).to_have_played("mystery_tick", times=1)
            expect(game.scene()).to_equal("mystery_mystery")

        def it_turns_its_prizes_scenes_in_a_reel(game):
            first_turn, _ = TURNS
            game.post("collect")
            game.advance(first_turn / 2 + 0.01)
            expect(game.scene()).to_equal("mystery_mystery")
            game.advance(first_turn)
            expect(game.scene()).to_equal("big_points")
            game.advance(first_turn)
            expect(game.scene()).to_equal("small_points")

        def it_stays_fast_for_a_couple_of_seconds_then_brakes(game):
            reel = game.mode("hole").mystery.reel
            game.post("collect")
            game.advance(2)
            fast = reel.count
            game.advance(SPINS_FOR - 2.1)
            expect(fast).to_be_greater_than(2 * (reel.count - fast))

        def it_slows_as_its_told(game):
            turns = game.mode("hole").plain.reel.turns
            game.post("collect_plain")
            game.advance(SPINS_FOR / 2)
            expect(turns.gap()).to_be_close_to(sum(TURNS) / 2, 0.01)

        def it_turns_slower_and_slower(game):
            reel = game.mode("hole").mystery.reel
            game.post("collect")
            game.advance(SPINS_FOR / 2)
            first_half = reel.count
            game.advance(SPINS_FOR / 2 - 0.1)
            expect(first_half).to_be_greater_than(reel.count - first_half)

        def it_shows_the_word_mystery_when_its_prizes_have_none(game):
            game.post("collect_plain")
            game.advance(SLID)
            expect(game.scene()).to_equal("plain_mystery")
            expect(game.screen()).to_contain("MYSTERY")

        def it_says_its_spinning(game):
            game.post("collect")
            expect(game).to_have_posted("mystery_spinning")

        def it_awards_nothing_yet(game):
            game.post("collect")
            game.advance(SPINS_FOR - 0.1)
            expect(game).not_to_have_posted("mystery_awarded")

        def it_goes_on_as_it_was_when_spun_again(game):
            game.post("collect")
            game.advance(1)
            game.post("collect")
            game.advance(SPINS_FOR - 0.9)
            expect(game).to_have_posted("mystery_awarded", times=1)

    def describe_when_it_lands():
        def it_stops_spinning(game):
            _spun(game, "mystery_light_lock")
            ticked = game.times_played("mystery_tick")
            game.advance(1)
            expect(game.times_played("mystery_tick")).to_equal(ticked)
            expect(game.scene()).not_to_equal("big_points")
            expect(game.scene()).not_to_equal("small_points")

        def it_posts_the_prizes_event_then_says_which(game):
            _spun(game, "mystery_light_lock")
            expect(game).to_have_posted("mystery_light_lock")
            expect(game.last_posted("mystery_awarded")).to_equal({"prize": "mystery_light_lock"})

        def it_scores_its_points(game):
            _spun(game, "mystery_big_points")
            expect(game.player.score).to_equal(50_000)

        def it_adds_to_other_player_variables(game):
            _spun(game, "mystery_extra_ball")
            expect(game.player.extra_balls).to_equal(1)

        def it_plays_and_shows_the_prize(game):
            _spun(game, "mystery_big_points")
            expect(game).to_have_played("target_hit")
            expect(game.scene()).to_equal("big_points")

        def it_plays_the_prizes_sound_as_its_scene_arrives(game):
            game.random("mystery_big_points")
            game.post("collect")
            game.advance(SPINS_FOR + 0.1)
            expect(game).not_to_have_played("target_hit")
            game.advance(SLIDE)
            expect(game).to_have_played("target_hit")

        def it_lands_on_mystery_for_a_prize_with_no_scene(game):
            _spun(game, "mystery_light_lock")
            game.advance(PRIZE_SECONDS - SLIDE - 0.3)
            expect(game.scene()).to_equal("mystery_mystery")
            expect(game.screen()).to_contain("MYSTERY")

        def it_keeps_the_prize_up_a_while(game):
            _spun(game, "mystery_big_points")
            game.advance(PRIZE_SECONDS - SLIDE - 0.3)
            expect(game.scene()).to_equal("big_points")

        def it_shows_the_prize_for_a_moment(game):
            _spun(game, "mystery_big_points")
            game.advance(PRIZE_SECONDS + 0.1)
            expect(game.scene()).not_to_equal("big_points")

        def it_takes_a_plain_tuple_for_a_prize(game):
            _spun(game, "mystery_small_points")
            expect(game.player.score).to_equal(5000)
            expect(game).to_have_played("target_hit")

    def describe_the_draw():
        def it_gives_each_prize_a_ticket_per_weight(game):
            draw = [prize.event for prize in game.mode("hole").mystery.draw()]
            expect(draw.count("mystery_light_lock")).to_equal(2)
            expect(draw.count("mystery_big_points")).to_equal(1)

    def describe_a_prize_it_cant_give():
        def it_gives_the_next_one_instead(game):
            game.player.extra_balls = 1
            _spun(game, "mystery_extra_ball")
            expect(game).not_to_have_posted("mystery_extra_ball")
            expect(game).to_have_posted("mystery_big_points")
            expect(game.player.score).to_equal(50_000)

        def it_goes_round_to_the_first_after_the_last(game):
            game.random("quick_more", "quick_more")
            game.post("collect_quick")
            game.post("collect_quick")
            expect(game).to_have_posted("quick_points", times=1)
            expect(game.player.score).to_equal(3000)

        def it_gives_the_next_after_the_last_prize_when_it_cant_repeat(game):
            game.random("quick_points", "quick_points")
            game.post("collect_quick")
            game.post("collect_quick")
            expect(game).to_have_posted("quick_more", times=1)
            expect(game.player.score).to_equal(3000)

        def it_gives_the_last_again_when_its_all_it_can(game):
            game.post("collect_lone")
            game.post("collect_lone")
            expect(game).to_have_posted("lone_points", times=2)

    def describe_with_no_spin():
        def it_lands_at_once(game):
            game.random("quick_more")
            game.post("collect_quick")
            expect(game).to_have_posted("quick_more")
            expect(game.player.score).to_equal(2000)

        def it_plays_no_spinning_sound(game):
            game.post("collect_quick")
            game.advance(0.1)
            expect(game).not_to_have_played("mystery_tick")

    def it_stops_spinning_with_its_mode(game):
        game.post("collect")
        game.advance(0.5)
        game.mode("hole").stop()
        ticked = game.times_played("mystery_tick")
        game.advance(SPINS_FOR)
        expect(game.times_played("mystery_tick")).to_equal(ticked)
        expect(game).not_to_have_posted("mystery_awarded")

    def it_slows_one_of_its_ways():
        with pytest.raises(ValueError, match="'late', 'evenly', 'early'"):
            Mystery((None, "nothing"), slows="suddenly")

    def it_needs_a_prize():
        with pytest.raises(ValueError, match="at least one prize"):
            Mystery()


def describe_its_tick():
    def it_is_vukerys_own_without_the_games(game):
        file = game.machine.sounds.sounds["mystery_tick"].file
        expect(file).to_equal(str(OWN_SOUNDS / "mystery_tick.wav"))

    def it_is_the_games_when_it_has_one(folder):
        own = folder / "assets" / "sounds" / "mystery_tick.wav"
        shutil.copy(folder / "assets" / "sounds" / "target_hit.wav", own)
        rig = GameRig(folder)

        expect(rig.machine.sounds.sounds["mystery_tick"].file).to_equal(str(own))
        rig.stop()
