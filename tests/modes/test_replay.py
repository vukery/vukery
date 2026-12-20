"""Replay (an optional built-in mode): earning a replay by score, what it awards, and
auto-adjusting."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.modes.replay import two_figures
from vukery.testing import GameRig, expect


def _with_replay(config):
    config["modes"] = [*config["modes"], "replay"]


def _rig(tmp_path, files=None, data_dir=None):
    return GameRig(
        basic_machine(tmp_path, edit=_with_replay, files=files, example="display"),
        data_dir=data_dir,
    )


@pytest.fixture
def game(tmp_path):
    rig = _rig(tmp_path)
    yield rig
    rig.stop()


def _play(game, *scores):
    """A game with a player for each score: each reaches it, then every ball drains."""
    game.start_game(players=len(scores))
    for player, score in enumerate(scores):
        game.game.players[player].score = score
    while game.game is not None:
        game.drain()


def _score(game, value, player=1):
    game.game.players[player - 1].score = value
    game.advance()


LEVELS = """
    from vukery.modes import Replay

    class TwoLevels(Replay):
        starting_score = 500_000
        levels = 2
"""


def describe_replay():
    def it_only_runs_when_the_game_lists_it(tmp_path):
        rig = GameRig(basic_machine(tmp_path, example="display"))
        try:
            expect("replay" in rig.machine.modes.modes).to_be_false()
        finally:
            rig.stop()

    def it_runs_during_games(game):
        expect(game.mode("replay")).to_be_stopped()
        game.start_game()
        expect(game.mode("replay")).to_be_running()

    def it_awards_a_replay_when_a_score_passes_the_replay_score(game):
        game.start_game()
        _score(game, 999_990)
        expect(game).not_to_have_posted("replay_awarded")
        _score(game, 1_000_000)
        expect(game.last_posted("replay_awarded")).to_equal(
            {"player_num": 1, "level": 1, "score": 1_000_000, "award": "extra_ball"}
        )

    def it_awards_each_level_once_a_game(game):
        game.start_game()
        _score(game, 1_500_000)
        _score(game, 2_500_000)
        expect(game).to_have_posted("replay_awarded", times=1)

    def it_awards_each_player_their_own(game):
        game.start_game(players=2)
        _score(game, 1_000_000, player=1)
        _score(game, 1_200_000, player=2)
        expect(game).to_have_posted("replay_awarded", times=2)
        expect(game.last_posted("replay_awarded")["player_num"]).to_equal(2)

    def it_awards_an_extra_ball_on_free_play(game):
        game.start_game()
        _score(game, 1_000_000)
        expect(game.player.extra_balls).to_equal(1)

    def it_awards_a_credit_in_credit_play(game):
        game.machine.settings.set("free_play", 0)
        game.start_game()
        _score(game, 1_000_000)
        expect(game.last_posted("replay_awarded")["award"]).to_equal("credit")
        expect(game.player.extra_balls).to_equal(0)

    def it_shows_replay_as_it_is_earned(game):
        game.start_game()
        _score(game, 1_000_000)
        expect(game.screen()).to_contain("REPLAY")
        expect(game.screen()).to_contain("PLAYER 1")
        game.advance(2)
        expect(game.screen()).not_to_contain("REPLAY")

    def it_gives_the_screen_back_as_the_game_ends(game):
        game.start_game()
        _score(game, 1_000_000)
        expect(game.scene()).to_equal("replay")
        game.game.end()
        game.advance(0.1)
        expect(game.screen()).not_to_contain("REPLAY")

    def it_publishes_the_replay_score_for_attract(game):
        expect(game.display.values["replay"]["score"]).to_equal(1_000_000)

    def describe_levels():
        def it_awards_one_at_each_multiple(tmp_path):
            rig = _rig(tmp_path, files={"modes/replay/mode.py": LEVELS})
            try:
                rig.start_game()
                _score(rig, 600_000)
                expect(rig.last_posted("replay_awarded")["level"]).to_equal(1)
                _score(rig, 1_000_000)
                expect(rig.last_posted("replay_awarded")).to_equal(
                    {"player_num": 1, "level": 2, "score": 1_000_000, "award": "extra_ball"}
                )
                _score(rig, 1_600_000)
                expect(rig).to_have_posted("replay_awarded", times=2)
            finally:
                rig.stop()

        def it_awards_every_level_passed_at_once(tmp_path):
            rig = _rig(tmp_path, files={"modes/replay/mode.py": LEVELS})
            try:
                rig.start_game()
                _score(rig, 1_100_000)
                expect(rig).to_have_posted("replay_awarded", times=2)
                expect(rig.player.extra_balls).to_equal(2)
            finally:
                rig.stop()

    def describe_auto_adjusting():
        QUICK = """
            from vukery.modes import Replay

            class QuickReplay(Replay):
                adjust = Replay.Percentage(every=2)
        """

        def it_raises_the_score_when_too_many_players_earn_one(tmp_path):
            rig = _rig(tmp_path, files={"modes/replay/mode.py": QUICK})
            try:
                _play(rig, 1_000_000, 10)                   # one replay in 2 players: 50%, over 10%
                expect(rig.last_posted("replay_score_adjusted")).to_equal(
                    {"score": 1_100_000, "prev_score": 1_000_000}
                )
                expect(rig.mode("replay").current_score).to_equal(1_100_000)
                expect(rig.display.values["replay"]["score"]).to_equal(1_100_000)
            finally:
                rig.stop()

        def it_lowers_the_score_when_too_few_do(tmp_path):
            rig = _rig(tmp_path, files={"modes/replay/mode.py": QUICK})
            try:
                _play(rig, 10)
                expect(rig).not_to_have_posted("replay_score_adjusted")   # 1 player game: not yet
                _play(rig, 10)
                expect(rig.mode("replay").current_score).to_equal(900_000)
            finally:
                rig.stop()

        def it_keeps_the_score_across_a_restart(tmp_path):
            data = tmp_path / "data"
            rig = _rig(tmp_path, files={"modes/replay/mode.py": QUICK}, data_dir=data)
            _play(rig, 10, 10)
            rig.stop()
            again = GameRig(tmp_path / "machine", data_dir=data)
            try:
                expect(again.mode("replay").current_score).to_equal(900_000)
            finally:
                again.stop()

        def it_stays_fixed_when_it_is_off(tmp_path):
            rig = _rig(tmp_path, files={"modes/replay/mode.py": QUICK})
            try:
                rig.machine.settings.set("replay_auto", 0)
                _play(rig, 10, 10)
                expect(rig).not_to_have_posted("replay_score_adjusted")
                expect(rig.mode("replay").current_score).to_equal(1_000_000)
            finally:
                rig.stop()

        def it_is_an_operator_setting_the_mode_adds(game):
            expect(game.machine.settings.label("replay_auto")).to_equal("10%")

        def it_rounds_to_two_figures():
            expect(two_figures(1_234_567)).to_equal(1_200_000)
            expect(two_figures(990_000 * 1.1)).to_equal(1_100_000)
            expect(two_figures(45)).to_equal(45)

    def describe_growing():
        GROWING = """
            from vukery.modes import Replay

            class GrowingReplay(Replay):
                starting_score = 500_000
                adjust = Replay.Growth(by=1.5, halved_after=3)
                never_below = 150_000
                rounded_to = 10_000
        """

        @pytest.fixture
        def growing(tmp_path):
            rig = _rig(tmp_path, files={"modes/replay/mode.py": GROWING})
            yield rig
            rig.stop()

        def it_grows_to_a_share_over_the_best_score_that_earned_one(growing):
            _play(growing, 613_000, 700_000, 10)             # 700,000 x 1.5, to 10,000s
            expect(growing.mode("replay").current_score).to_equal(1_050_000)
            expect(growing.last_posted("replay_score_adjusted")).to_equal(
                {"score": 1_050_000, "prev_score": 500_000}
            )

        def it_halves_after_games_in_a_row_without_one(growing):
            _play(growing, 10)
            _play(growing, 10)
            expect(growing.mode("replay").current_score).to_equal(500_000)
            _play(growing, 10)
            expect(growing.mode("replay").current_score).to_equal(250_000)

        def it_counts_again_after_a_game_with_one(growing):
            _play(growing, 10)
            _play(growing, 10)
            _play(growing, 500_000)                           # 750,000 now, and the count's 0
            _play(growing, 10)
            _play(growing, 10)
            expect(growing.mode("replay").current_score).to_equal(750_000)

        def it_never_goes_below_its_floor(growing):
            for _ in range(6):
                _play(growing, 10)
            expect(growing.mode("replay").current_score).to_equal(150_000)

        def it_has_no_operator_setting(growing):
            expect("replay_auto" in growing.machine.settings).to_be_false()

    def describe_fixed():
        def it_never_changes(tmp_path):
            fixed = """
                from vukery.modes import Replay

                class FixedReplay(Replay):
                    adjust = None
            """
            rig = _rig(tmp_path, files={"modes/replay/mode.py": fixed})
            try:
                for _ in range(3):
                    _play(rig, 2_000_000)
                expect(rig).not_to_have_posted("replay_score_adjusted")
                expect(rig.mode("replay").current_score).to_equal(1_000_000)
            finally:
                rig.stop()

    def describe_its_look():
        def it_publishes_the_words_for_the_award(tmp_path):
            worded = """
                from vukery.modes import Replay

                class WordedReplay(Replay):
                    look = Replay.Look(extra_ball="Extra ball", credit="Free game")
            """
            rig = _rig(tmp_path, files={"modes/replay/mode.py": worded})
            try:
                rig.start_game()
                _score(rig, 1_000_000)
                expect(rig.display.values["replay"]["award"]).to_equal("Extra ball")
            finally:
                rig.stop()

    def describe_customizing():
        @pytest.mark.parametrize(
            "setting",
            [
                "adjust = Replay.Percentage(every=0)",
                "adjust = Replay.Growth(by=0)",
                "adjust = Replay.Growth(halved_after=0)",
                "adjust = 50",
                "never_below = -1",
                "rounded_to = 0",
            ],
        )
        def it_refuses_an_adjust_that_cant_work(tmp_path, setting):
            mode = f"""
from vukery.modes import Replay

class Broken(Replay):
    {setting}
"""
            with pytest.raises(ConfigError, match="Broken"):
                _rig(tmp_path, files={"modes/replay/mode.py": mode})

        def it_refuses_a_starting_score_of_0(tmp_path):
            with pytest.raises(ConfigError, match="starting_score"):
                _rig(
                    tmp_path,
                    files={
                        "modes/replay/mode.py": """
                    from vukery.modes import Replay

                    class NoReplay(Replay):
                        starting_score = 0
                """
                    },
                )
