"""Match (an optional built-in mode, MPF's match): the number drawn at the end of a game, and its
events."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.testing import GameRig, expect


def _with(*modes):
    def edit(config):
        config["modes"] = [*config["modes"], *modes]

    return edit


def _rig(tmp_path, *modes, files=None):
    return GameRig(basic_machine(tmp_path, edit=_with(*modes), files=files, example="display"))


@pytest.fixture
def game(tmp_path):
    rig = _rig(tmp_path, "match")
    yield rig
    rig.stop()


def _end_game(game, *scores):
    """A game with a player for each score: each scores it, then every ball drains."""
    game.start_game(players=len(scores))
    for player, score in enumerate(scores):
        game.game.players[player].score = score
    for _ in range(3 * len(scores)):
        game.drain()


def describe_match():
    def it_only_runs_when_the_game_lists_it(tmp_path):
        rig = GameRig(basic_machine(tmp_path, example="display"))
        try:
            expect("match" in rig.machine.modes.modes).to_be_false()
        finally:
            rig.stop()

    def it_draws_a_players_number_as_a_match(game):
        game.random(True, 37)                               # a match, on 37
        _end_game(game, 1337)
        expect(game).to_have_posted("match_has_match", times=1)
        expect(game.last_posted("match_has_match")).to_equal(
            {
                "winner_number": 37,
                "winners": 1,
                "match_number0": 37,
                "match_number1": "",
                "match_number2": "",
                "match_number3": "",
            }
        )
        expect(game.machine.variables.get("match_number")).to_equal(37)

    def it_draws_a_number_nobody_has_when_there_is_no_match(game):
        game.random(False, 60)
        _end_game(game, 1337, 2450)
        expect(game).not_to_have_posted("match_has_match")
        expect(game.last_posted("match_no_match")["winner_number"]).to_equal(60)
        expect(game.last_posted("match_no_match")["winners"]).to_equal(0)

    def it_never_offers_a_players_number_as_no_match(game):
        game.random(False, 50)                              # 50 is player 2's number
        with pytest.raises(Exception, match="can't return it"):
            _end_game(game, 1337, 2450)

    def it_counts_every_player_with_the_number(game):
        game.random(True, 50)
        _end_game(game, 1050, 2050, 980)
        expect(game.last_posted("match_has_match")["winners"]).to_equal(2)

    def it_shows_the_number_then_lets_the_game_end(game):
        game.random(True, 37)
        _end_game(game, 1337, 2450)
        expect(game.game).not_to_be_none()
        expect(game.screen()).to_equal(["MATCH", "37", "37  50"])
        game.advance(3)
        expect(game.game).to_be_none()
        expect(game.mode("match")).to_be_stopped()

    def it_waits_for_a_show_holding_its_event(tmp_path):
        rig = _rig(
            tmp_path,
            "match",
            files={
                "modes/match_show/mode.py": """
            from vukery.core.modes import Mode, on

            class MatchShow(Mode):
                is_game = False
                start_on = "init_done"
                will_stop_on_ball_end = False

                @on.event("match_no_match")
                def hold(self, queue, **_):
                    queue.wait()
                    self.delay("show", 5, queue.clear)
        """
            },
        )
        try:
            rig.random(False, 0)
            _end_game(rig, 1337)
            rig.advance(3)
            expect(rig.game).not_to_be_none()
            rig.advance(2)
            expect(rig.game).to_be_none()
        finally:
            rig.stop()

    def it_shows_a_scene_of_a_subclasss_own(tmp_path):
        # a built-in mode's scenes are its look's, and its subclass's scenes too
        rig = _rig(
            tmp_path,
            "match",
            files={
                "modes/match/mode.py": """
            from vukery.media.scenes import Scene, Text, scene
            from vukery.modes import Match

            @scene
            def drawing():
                return Scene(Text("DRAWING"))

            class OwnMatch(Match):
                scenes = (drawing,)

                def show_match(self, number, numbers, winners):
                    super().show_match(number, numbers, winners)
                    self.show_scene(drawing)
        """
            },
        )
        try:
            rig.random(False, 0)
            _end_game(rig, 1337)
            rig.advance(0.5)
            expect(rig.scene()).to_equal("drawing")
        finally:
            rig.stop()

    def it_has_no_match_after_a_slam_tilt(tmp_path):
        rig = _rig(tmp_path, "match")
        try:
            rig.start_game()
            rig.game.is_slam_tilted = True
            rig.game.end()
            rig.advance(1)
            expect(rig.game).to_be_none()
            expect(rig).not_to_have_posted("match_no_match")
            expect(rig).not_to_have_posted("match_has_match")
        finally:
            rig.stop()

    def describe_the_match_percentage_setting():
        def it_is_an_operator_setting_the_mode_adds(game):
            expect(game.machine.settings.get("match_percentage")).to_equal(10)
            expect(game.machine.settings.label("match_percentage")).to_equal("10%")

        def it_never_matches_at_never(game):
            game.machine.settings.set("match_percentage", 0)
            for _ in range(3):
                _end_game(game, 1337)
                game.advance(3)
            expect(game).not_to_have_posted("match_has_match")

        def it_gives_each_different_number_its_chance(game):
            game.machine.settings.set("match_percentage", 50)
            expect(game.machine.random.chance).not_to_be_none()
            mode = game.mode("match")
            game.random(True, 20)
            expect(mode.winner_number([10, 20, 20])).to_equal(20)

    def describe_after_high_score():
        def it_draws_once_the_high_scores_are_entered(tmp_path):
            rig = _rig(tmp_path, "high_score", "match")
            try:
                rig.random(True, 0)
                _end_game(rig, 99_000)                      # beats the table
                expect(rig.mode("high_score")).to_be_running()
                expect(rig.mode("match")).to_be_stopped()
                rig.advance(20)                             # initials time out
                rig.advance(4)                              # the award
                expect(rig.mode("match")).to_be_running()
                expect(rig).to_have_posted("match_has_match", times=1)
            finally:
                rig.stop()

    def describe_customizing():
        def it_takes_its_settings_from_a_subclass(tmp_path):
            rig = _rig(
                tmp_path,
                "match",
                files={
                    "modes/match/mode.py": """
                from vukery.modes import Match

                class QuickMatch(Match):
                    seconds = 1
                    non_match_step = 1
            """
                },
            )
            try:
                rig.random(False, 38)                       # any number but 37
                _end_game(rig, 1337)
                expect(rig.last_posted("match_no_match")["winner_number"]).to_equal(38)
                rig.advance(1)
                expect(rig.game).to_be_none()
            finally:
                rig.stop()

        def it_refuses_a_step_out_of_range(tmp_path):
            with pytest.raises(ConfigError, match="non_match_step"):
                _rig(
                    tmp_path,
                    "match",
                    files={
                        "modes/match/mode.py": """
                    from vukery.modes import Match

                    class BadMatch(Match):
                        non_match_step = 0
                """
                    },
                )
