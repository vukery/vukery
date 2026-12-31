"""High score (an optional built-in mode, MPF's high_score): initials, the tables, and
customizing it."""

import pytest
import yaml

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.modes.high_score import BACK, END, NO_NAME, HighScore, Initials
from vukery.testing import GameRig, expect


def _with_high_score(config):
    config["modes"] = [*config["modes"], "high_score"]


def _rig(tmp_path, files=None):
    return GameRig(basic_machine(tmp_path, edit=_with_high_score, files=files, example="display"))


@pytest.fixture
def game(tmp_path):
    rig = _rig(tmp_path)
    yield rig
    rig.stop()


def _play(game, points_in_thousands, players=1):
    """Each player scores, then every ball drains: the game ends (and high score starts)."""
    game.start_game(players=players)
    for number in range(players):
        game.switch("s_target", times=points_in_thousands[number])
        game.drain()
    for _ in range(2 * players):   # balls 2 and 3
        game.drain()


def _enter(game, initials):
    """Pick each letter with the right flipper (it stays where the last one was taken), take it
    with start; then END, where the third letter leaves it."""
    at = "A"
    for letter in initials:
        if steps := (ord(letter) - ord(at)) % 29:
            game.switch("s_right_flipper", times=steps)
        game.switch("s_start")
        at = letter
    game.switch("s_start")


def describe_high_score():
    def it_has_each_tables_places_best_first_for_mid_game(game):
        entries = game.mode("high_score").entries("score")

        expect(len(entries)).to_equal(5)
        expect(entries[0]).to_equal(HighScore.Entry("GRAND CHAMPION", "VUK", 50_000))
        expect(entries[-1].name).to_equal("LZZ")

    def it_only_runs_when_the_game_lists_it(tmp_path):
        rig = GameRig(basic_machine(tmp_path, example="display"))
        try:
            expect("high_score" in rig.machine.modes.modes).to_be_false()
        finally:
            rig.stop()

    def it_lets_the_game_end_when_nobody_beats_the_table(game):
        _play(game, [5])                                    # 5,000: below the lowest, 10,000
        expect(game.game).to_be_none()
        expect(game).not_to_have_posted("high_score_enter_initials")

    def it_holds_the_end_of_the_game_while_initials_are_entered(game):
        _play(game, [11])                                   # 11,000 beats LZZ's 10,000
        expect(game.game).not_to_be_none()
        expect(game.mode("high_score")).to_be_running()
        expect(game).to_have_posted("high_score_enter_initials", times=1)
        expect(game.screen()[:2]).to_equal(["PLAYER 1", "HIGH SCORE 4"])

    def it_takes_initials_with_the_flippers_and_start(game):
        _play(game, [11])
        game.switch("s_right_flipper", times=2)             # A → C
        game.switch("s_left_flipper")                       # back to B
        expect(game.display.values["high_score"]["letter"]).to_equal("B")
        game.switch("s_start")
        expect(game.display.values["high_score"]["initials"]).to_equal("B")

    def it_shows_the_award_then_lets_the_game_end(game):
        _play(game, [11])
        _enter(game, "ZOE")
        expect(game.screen()).to_equal(["ZOE", "HIGH SCORE 4", "11,000"])
        expect(game).to_have_posted("high_score_award_display", times=1)
        game.advance(4)
        expect(game).to_have_posted("high_score_complete", times=1)
        expect(game.game).to_be_none()

    def it_saves_the_tables_and_reads_them_back(game, tmp_path):
        _play(game, [45])                                   # between ERY (40,000) and VUK (50,000)
        _enter(game, "ZOE")
        game.advance(4)
        saved = yaml.safe_load((game.machine.data_dir / "high_scores.yaml").read_text())
        expect([name for name, _ in saved["score"]]).to_equal(["VUK", "ZOE", "ERY", "PIN", "BAL"])
        # specs never write into the machine
        expect((tmp_path / "machine" / "data").exists()).to_be_false()
        again = GameRig(tmp_path / "machine", data_dir=game.machine.data_dir)
        try:
            expect(again.display.values["high_score"]["score2_name"]).to_equal("ZOE")
        finally:
            again.stop()

    def it_starts_from_the_defaults_when_a_power_cut_spoiled_the_file(tmp_path):
        _rig(tmp_path).stop()                               # the machine's folder
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        # cut off mid-write, as an old version could leave it
        (data_dir / "high_scores.yaml").write_text("score:\n- [VUK, 50000]\n- [ZO")
        again = GameRig(tmp_path / "machine", data_dir=data_dir)
        try:
            expect(again.display.values["high_score"]["score1_name"]).to_equal("VUK")
            expect(again.display.values["high_score"]["score2_name"]).to_equal("ERY")
        finally:
            again.stop()

    def it_counts_down_the_time_left_for_the_scene(game):
        _play(game, [11])
        before = int(game.display.values["high_score"]["seconds_left"])
        game.advance(5)
        left = int(game.display.values["high_score"]["seconds_left"])
        expect(before).to_be_greater_than(15)                      # of 20
        expect(left).to_equal(before - 5)

    def it_gives_up_waiting_for_initials(game):
        _play(game, [11])
        game.advance(20)
        expect(game.display.values["high_score"]["name"]).to_equal(NO_NAME)

    def it_asks_each_player_in_turn(game):
        _play(game, [35, 25], players=2)                    # both make the five-entry table
        expect(game.display.values["high_score"]["player"]).to_equal(1)
        _enter(game, "AAA")
        expect(game.display.values["high_score"]["player"]).to_equal(2)

    def it_doesnt_count_a_tie_as_a_new_high_score(game):
        _play(game, [10])                                   # exactly LZZ's 10,000
        expect(game.game).to_be_none()

    def it_publishes_the_tables_for_scenes(game):
        values = game.display.values["high_score"]
        expect((values["score1_name"], values["score1_value"], values["score1_label"])).to_equal(
            ("VUK", 50_000, "GRAND CHAMPION")
        )


def describe_passing_one_mid_game():
    def _score(game, points, player=0):
        game.game.players[player].score = points
        game.advance(0.1)

    def it_posts_the_place_passed(game):
        game.start_game()
        _score(game, 15_000)
        expect(game.last_posted("high_score_passed")).to_equal({
            "category": "score",
            "place": 5,
            "label": "HIGH SCORE 4",
            "name": "LZZ",
            "value": 10_000,
            "player_num": 1,
        })

    def it_posts_each_place_once(game):
        game.start_game()
        _score(game, 15_000)
        _score(game, 16_000)
        expect(game).to_have_posted("high_score_passed", times=1)
        _score(game, 25_000)
        expect(game).to_have_posted("high_score_passed", times=2)
        expect(game.last_posted("high_score_passed")["place"]).to_equal(4)

    def it_posts_the_best_of_several_at_once(game):
        game.start_game()
        _score(game, 45_000)
        expect(game).to_have_posted("high_score_passed", times=1)
        expect(game.last_posted("high_score_passed")["name"]).to_equal("ERY")

    def it_doesnt_pass_on_a_tie(game):
        game.start_game()
        _score(game, 10_000)
        expect(game).not_to_have_posted("high_score_passed")

    def it_is_each_players_own(game):
        game.start_game(players=2)
        _score(game, 15_000, player=0)
        _score(game, 15_000, player=1)
        expect(game).to_have_posted("high_score_passed", times=2)
        expect(game.last_posted("high_score_passed")["player_num"]).to_equal(2)

    def it_goes_the_right_way_where_the_lowest_wins(tmp_path):
        rig = _rig(tmp_path, files={"modes/high_score/mode.py": LOWEST_WINS})
        try:
            rig.start_game()
            _score(rig, 6_000)
            expect(rig).not_to_have_posted("high_score_passed")
            _score(rig, 2_000)
            expect(rig.last_posted("high_score_passed")["name"]).to_equal("ZAC")
        finally:
            rig.stop()


def describe_initials():
    def it_wraps_around_the_letters():
        initials = Initials()
        initials.left()
        expect(initials.letter).to_equal(END)
        initials.right()
        initials.right()
        expect(initials.letter).to_equal("B")

    def it_offers_back_and_end_after_the_letters():
        initials = Initials()
        initials.left()
        expect(initials.letter).to_equal(END)
        initials.left()
        expect(initials.letter).to_equal(BACK)
        initials.left()
        expect(initials.letter).to_equal(" ")

    def it_takes_the_last_letter_back_and_chooses_it_again():
        initials = Initials()
        initials.right()
        initials.select()                              # B
        initials.left()
        initials.left()
        initials.left()                                # A, END, BACK
        initials.select()
        expect((initials.taken, initials.letter)).to_equal(("", "B"))

    def it_does_nothing_back_with_nothing_taken():
        initials = Initials()
        initials.left()
        initials.left()
        initials.select()
        expect((initials.taken, initials.is_done)).to_equal(("", False))

    def it_waits_on_end_once_every_letter_is_taken():
        initials = Initials()
        for _ in range(3):
            initials.select()
        expect((initials.taken, initials.letter, initials.is_done)).to_equal(("AAA", END, False))

    def it_can_undo_the_third_letter():
        initials = Initials()
        for _ in range(3):
            initials.select()
        initials.left()                                # BACK
        initials.select()
        expect((initials.taken, initials.letter)).to_equal(("AA", "A"))

    def it_ends_with_what_was_taken():
        initials = Initials()
        initials.select()
        initials.left()
        initials.select()                              # END, after one letter
        expect((initials.name(), initials.is_done)).to_equal(("A", True))

    def it_takes_three_letters_then_end_stops_it():
        initials = Initials()
        for _ in range(5):
            initials.select()
        initials.select()
        expect((initials.taken, initials.is_done)).to_equal(("AAA", True))

    def it_names_nobody_when_nothing_was_taken():
        expect(Initials().name()).to_equal(NO_NAME)


def describe_customizing_it():
    def it_takes_a_games_categories_labels_timing_and_look(tmp_path):
        rig = _rig(
            tmp_path,
            files={
                "modes/high_score/mode.py": """
            from vukery.media.scenes import Scene, Text, scene
            from vukery.modes import HighScore


            @scene
            def initials_please():
                return Scene(Text("MARINAIO {high_score.player}"))


            class CombatHighScore(HighScore):
                categories = {"score": ["AMMIRAGLIO", "PUNTEGGIO ELEVATO 1"]}
                defaults = {"score": [("ZAC", 3_000), ("CAR", 2_000)]}
                enter_initials_seconds = 45
                look = HighScore.Look(enter_initials=initials_please)
        """
            },
        )
        try:
            _play(rig, [4])
            expect(rig.screen()).to_equal(["MARINAIO 1"])
            expect(rig.display.values["high_score"]["award"]).to_equal("AMMIRAGLIO")
        finally:
            rig.stop()

    def it_refuses_to_override_whats_private_to_it(tmp_path):
        with pytest.raises(ConfigError, match="_save is private to it"):
            _rig(
                tmp_path,
                files={
                    "modes/high_score/mode.py": """
                from vukery.modes import HighScore


                class Mine(HighScore):
                    def _save(self):
                        pass
            """
                },
            )

    def it_runs_a_games_own_high_score_instead(tmp_path):
        rig = _rig(
            tmp_path,
            files={
                "modes/high_score/mode.py": """
            from vukery import Mode


            class HighScore(Mode):   # not vukery's: replaces it
                is_game = False
        """
            },
        )
        try:
            expect(type(rig.mode("high_score")).__module__).to_contain("vukery_modes_")
        finally:
            rig.stop()

    def it_checks_the_tables_it_is_given(tmp_path):
        with pytest.raises(ConfigError, match="more entries than labels"):
            _rig(
                tmp_path,
                files={
                    "modes/high_score/mode.py": """
                from vukery.modes import HighScore


                class Mine(HighScore):
                    categories = {"score": ["BEST"]}
                    defaults = {"score": [("A", 2), ("B", 1)]}
            """
                },
            )

    def it_checks_the_categories_it_reverses_and_formats(tmp_path):
        with pytest.raises(ConfigError, match="reverse_sort: lap isn't one of the categories"):
            _rig(
                tmp_path,
                files={
                    "modes/high_score/mode.py": """
                from vukery.modes import HighScore


                class Mine(HighScore):
                    reverse_sort = {"lap"}
            """
                },
            )


LOWEST_WINS = """
from vukery.modes import HighScore


class Fastest(HighScore):
    categories = {"score": ["QUICKEST", "NEXT"]}
    defaults = {"score": [("ZAC", 3_000), ("CAR", 5_000)]}
    reverse_sort = {"score"}                       # the lowest wins, as a lap time does
    formats = {"score": lambda value: f"{value / 1000:.1f} s"}
"""


def describe_where_the_lowest_wins():
    @pytest.fixture
    def fastest(tmp_path):
        rig = _rig(tmp_path, files={"modes/high_score/mode.py": LOWEST_WINS})
        yield rig
        rig.stop()

    def it_awards_a_lower_value(fastest):
        _play(fastest, [2])
        expect(fastest.display.values["high_score"]["award"]).to_equal("QUICKEST")

    def it_passes_over_a_higher_one(fastest):
        _play(fastest, [6])
        expect(fastest.game).to_be_none()

    def it_keeps_the_lowest_first(fastest):
        _play(fastest, [4])
        _enter(fastest, "RIX")
        fastest.advance(5)
        table = fastest.machine.modes["high_score"].tables["score"]
        expect(table).to_equal([("ZAC", 3_000), ("RIX", 4_000)])

    def it_reads_as_its_format_says(fastest):
        values = fastest.display.values["high_score"]
        expect(values["score1_formatted"]).to_equal("3.0 s")

        _play(fastest, [2])
        _enter(fastest, "RIX")
        expect(fastest.display.values["high_score"]["formatted"]).to_equal("2.0 s")


def describe_its_formatted_values():
    def it_reads_with_thousands_commas_by_default(game):
        expect(game.display.values["high_score"]["score1_formatted"]).to_equal("50,000")
