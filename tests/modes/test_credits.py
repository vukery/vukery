"""Credits (an optional built-in mode): coins, pricing, what a game costs, awards and earnings.
MPF's test_CreditsMode.py lists most of these."""

import pytest

from tests.helpers import basic_machine
from vukery.cli import main
from vukery.core.errors import ConfigError
from vukery.testing import GameRig, expect

MODE = """
    from vukery.modes import Coin, Credits


    class TestCredits(Credits):
        coins = (Coin("s_quarter", 0.25, "Quarters"), Coin("s_dollar", 1))
        pricing = {pricing}
        max_credits = {most}
"""
DEALS = '{"50c a game, 3 for $1": ((0.50, 1), (1, 3))}'
SEVERAL = '{"50c a game": ((0.50, 1),), "75c, 2 for $1": ((0.75, 1), (1, 2))}'
MPF_TIERS = '{"MPF": ((0.50, 1), (2, 5))}'


def _config(config):
    config["modes"] = ["credits", "match", "replay", "tilt"]
    config["switches"] |= {
        "s_quarter": {"number": 50},
        "s_dollar": {"number": 51},
        "s_slam": {"number": 52, "tags": "slam_tilt"},
    }


def _files(pricing=DEALS, most=0):
    code = MODE.replace("{pricing}", pricing).replace("{most}", str(most))
    return {"modes/credits/mode.py": code}


@pytest.fixture
def play(tmp_path):
    """A machine with credits, on credit play unless it says otherwise."""
    rigs = []

    def start(pricing=DEALS, most=0, free_play=False):
        folder = tmp_path / str(len(rigs))
        folder.mkdir()
        files = _files(pricing, most)
        game = GameRig(basic_machine(folder, edit=_config, files=files, example="display"))
        rigs.append(game)
        if not free_play:
            game.post("enable_credit_play")
        return game

    yield start
    for game in rigs:
        game.stop()


@pytest.fixture
def game(play):
    return play()


def _credits(game):
    return game.machine.variables.get("credits_string")


def _earnings(game):
    return game.mode("credits").earnings


def describe_free_play():
    def it_is_how_a_machine_starts(play):
        game = play(free_play=True)
        expect(_credits(game)).to_equal("FREE PLAY")
        game.switch("s_start")
        expect(game.game).not_to_be_none()
        expect(_earnings(game)["free_games"]).to_equal(1)

    def it_counts_money_but_sells_nothing(play):
        game = play(free_play=True)
        game.switch("s_quarter")
        expect(_earnings(game)["cents"]).to_equal(25)
        game.post("enable_credit_play")
        expect(_credits(game)).to_equal("CREDITS 0")

    def it_is_turned_on_and_off_by_mpfs_events(game):
        game.post("toggle_credit_play")
        expect(_credits(game)).to_equal("FREE PLAY")
        expect(game).to_have_posted("enabling_free_play", times=1)

        game.post("enable_free_play")                    # it is already
        expect(game).to_have_posted("enabling_free_play", times=1)

        game.post("toggle_credit_play")
        expect(_credits(game)).to_equal("CREDITS 0")
        expect(game).to_have_posted("enabling_credit_play", times=2)

    def it_is_the_operators_setting(game):
        game.machine.settings.set("free_play", 1)
        game.advance()
        expect(_credits(game)).to_equal("FREE PLAY")


def describe_a_game():
    def it_needs_a_credit(game):
        game.switch("s_start")
        expect(game.game).to_be_none()
        expect(game).to_have_posted("not_enough_credits")
        expect(game.screen()).to_contain("INSERT COINS")
        game.advance(3.1)
        expect(game.screen()).not_to_contain("INSERT COINS")

        game.switch("s_quarter")                         # half of one
        expect(_credits(game)).to_equal("CREDITS 1/2")
        game.switch("s_start")
        expect(game.game).to_be_none()

        game.switch("s_quarter")
        expect(_credits(game)).to_equal("CREDITS 1")
        game.switch("s_start")
        expect(game.game).not_to_be_none()
        expect(_credits(game)).to_equal("CREDITS 0")

    def it_takes_one_for_each_player(game):
        game.switch("s_quarter", times=2)
        game.switch("s_start")
        game.switch("s_start")
        expect(game.game.players).to_equal([game.player])
        expect(game).to_have_posted("not_enough_credits")

        game.switch("s_dollar")
        game.switch("s_start")
        expect(len(game.game.players)).to_equal(2)
        expect(_credits(game)).to_equal("CREDITS 2")
        expect(_earnings(game)["paid_games"]).to_equal(2)

    def it_asks_for_coins_only_when_nothing_else_is_in_the_way(game):
        game.machine.events.add_handler("request_to_start_game", lambda: False)
        game.switch("s_start")
        expect(game).not_to_have_posted("not_enough_credits")


def describe_pricing():
    def it_gives_the_deal_as_its_paid_for(game):
        game.switch("s_quarter", times=3)
        expect(_credits(game)).to_equal("CREDITS 1 1/2")
        game.switch("s_quarter")
        expect(_credits(game)).to_equal("CREDITS 3")
        game.switch("s_dollar")
        expect(_credits(game)).to_equal("CREDITS 6")

    def it_gives_it_to_an_uneven_dollar_too(play):      # MPF's testPricingTiersImprecise
        game = play(MPF_TIERS)
        game.switch("s_dollar")
        game.switch("s_quarter", times=4)
        expect(_credits(game)).to_equal("CREDITS 5")
        game.switch("s_quarter")
        game.switch("s_dollar")
        expect(_credits(game)).to_equal("CREDITS 7 1/2")
        game.switch("s_dollar")
        expect(_credits(game)).to_equal("CREDITS 10 1/2")

    def it_starts_the_deal_over_with_a_game(game):
        game.switch("s_quarter", times=2)
        game.switch("s_start")
        game.switch("s_quarter", times=2)
        expect(_credits(game)).to_equal("CREDITS 1")     # not 2: the dollar was in two parts

    def it_is_the_operators_pick_of_several(play):
        game = play(SEVERAL)
        game.switch("s_quarter", times=3)
        expect(_credits(game)).to_equal("CREDITS 1 1/2")

        game.machine.settings.set("credits_pricing", "75c, 2 for $1")
        game.advance()
        expect(_credits(game)).to_equal("CREDITS 1 1/3")     # what's there keeps its worth, rounded
        game.switch("s_dollar")
        expect(_credits(game)).to_equal("CREDITS 3 1/3")

    def it_isnt_a_setting_with_only_one(game):
        expect("credits_pricing" in game.machine.settings).to_be_false()

    def it_stops_at_the_most_there_can_be(play):
        game = play(most=4)
        game.switch("s_dollar")
        expect(game).not_to_have_posted("max_credits_reached")
        game.switch("s_dollar")
        expect(_credits(game)).to_equal("CREDITS 4")
        expect(game).to_have_posted("max_credits_reached")
        expect(_earnings(game)["cents"]).to_equal(200)


def describe_awards():
    def it_gives_a_credit_for_each_player_who_matched(game):
        game.post("match_has_match", winners=2)
        expect(_credits(game)).to_equal("CREDITS 2")
        expect(_earnings(game)["awards"]).to_equal({"match": 2})

    def it_gives_one_for_a_replay(game):
        game.switch("s_quarter", times=2)
        game.switch("s_start")
        game.player.score = 1_000_000
        game.advance()
        expect(_credits(game)).to_equal("CREDITS 1")
        expect(game.player.extra_balls).to_equal(0)

    def it_gives_nothing_on_free_play(play):
        game = play(free_play=True)
        game.post("match_has_match", winners=1)
        game.post("enable_credit_play")
        expect(_credits(game)).to_equal("CREDITS 0")
        expect(_earnings(game)).to_equal({})

    def it_gives_what_a_mode_awards(game):
        game.mode("credits").award(1, "mystery")
        expect(_credits(game)).to_equal("CREDITS 1")


def describe_the_screen():
    def it_shows_a_coin_until_5_seconds_after_the_last(game):
        game.switch("s_quarter")
        expect(game.screen()).to_equal(["CREDITS", "1/2", "50c a game, 3 for $1"])
        game.advance(4)
        game.switch("s_quarter")
        game.advance(4)
        expect(game.scene()).to_equal("credits_added")
        game.advance(1.1)
        expect(game.scene()).not_to_equal("credits_added")

    def it_goes_as_a_player_joins(game):
        game.switch("s_dollar")
        game.switch("s_start")
        expect(game.scene()).not_to_equal("credits_added")

    def it_stays_out_of_a_matchs_way(game):
        game.post("match_has_match", winners=1)
        expect(game.scene()).not_to_equal("credits_added")


def describe_what_is_kept():
    def it_keeps_credits_and_earnings_through_a_restart(tmp_path):
        folder = basic_machine(tmp_path, edit=_config, files=_files(), example="display")
        data = tmp_path / "kept"
        first = GameRig(folder, data_dir=data)
        first.post("enable_credit_play")
        first.switch("s_quarter", times=3)
        first.stop()

        again = GameRig(folder, data_dir=data)
        expect(_credits(again)).to_equal("CREDITS 1 1/2")
        expect(_earnings(again)["coins"]).to_equal({"Quarters": 3})
        again.stop()

    def it_takes_the_credits_on_a_slam_tilt(game):
        game.switch("s_dollar")
        game.switch("s_slam")
        expect(_credits(game)).to_equal("CREDITS 0")
        expect(_earnings(game)["cents"]).to_equal(100)

    def it_starts_over_on_mpfs_events(game):
        game.switch("s_dollar")
        game.post("earnings_reset")
        expect(_earnings(game)).to_equal({})
        expect(_credits(game)).to_equal("CREDITS 3")
        game.post("credits_reset")
        expect(_credits(game)).to_equal("CREDITS 0")


def describe_reading_the_earnings():
    def it_is_in_maintenances_audits(game):
        game.switch("s_quarter", times=3)
        lines = dict(game.mode("maintenance")._entries("audits"))
        expect(lines["EARNINGS"]).to_equal("$0.75")
        expect(lines["COINS QUARTERS"]).to_equal("3")
        expect("RESET EARNINGS" in lines).to_be_true()

    def it_is_in_vuk_what_audits(tmp_path, capsys):
        folder = basic_machine(tmp_path, edit=_config, files=_files(), example="display")
        game = GameRig(folder, data_dir=folder / "data")
        game.switch("s_dollar")
        game.start_game()
        game.stop()

        expect(main(["-C", str(folder), "what", "audits"])).to_equal(0)
        printed = capsys.readouterr().out
        expect(printed).to_contain("$1.00  earnings")
        expect(printed).to_contain("1  coins s_dollar")


def describe_mistakes():
    @pytest.mark.parametrize(("change", "message"), [
        (("s_quarter", "s_nickel"), "no switch named 's_nickel'"),
        (('"s_quarter", 0.25', '"s_quarter", 0'), "has to be worth something"),
        (("(0.50, 1), (1, 3)", "(0.50, 2), (1, 3)"), "starts with the price of 1 credit"),
        (("(0.50, 1), (1, 3)", "(0.50, 1), (1, 2)"), "be a better deal"),
        (("max_credits = 0", "max_credits = -1"), "max_credits is 0"),
    ])
    def it_says_whats_wrong(tmp_path, change, message):
        files = {name: code.replace(*change) for name, code in _files().items()}
        with pytest.raises(ConfigError, match=message):
            GameRig(basic_machine(tmp_path, edit=_config, files=files, example="display"))

    def it_needs_to_know_its_coins(tmp_path):
        with pytest.raises(ConfigError, match="list the coin switches"):
            GameRig(basic_machine(tmp_path, edit=_config, example="display"))
