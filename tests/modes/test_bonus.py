"""Bonus (an optional built-in mode, MPF's bonus): entries, the multiplier, hurry up. MPF's
test_Bonus.py."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.testing import GameRig, expect

# MPF's tests/machine_files/bonus: ramps reset, modes kept, a variable nobody set, a static entry
BONUS = """
    from vukery.modes import Bonus, Entry


    class TestBonus(Bonus):
        will_keep_multiplier = {keep}
        entries = (
            Entry(
                "bonus_ramps",
                1000,
                player_variable="ramps",
                label="RAMPS",
                will_reset=True,
                is_skipped_if_zero=False,
            ),
            Entry("bonus_modes", 5000, player_variable="modes"),
            Entry(
                "bonus_undefined_var",
                5000,
                player_variable="undefined_var",
                is_skipped_if_zero=False,
            ),
            Entry("bonus_static", 2000),{more}
        ){settings}
"""


def _rig(tmp_path, keep="True", more="", settings=""):
    def with_bonus(config):
        config["modes"] = [*config["modes"], "bonus"]
        config["player_vars"] = {"ramps": 0, "modes": 0, "caps": 0}

    files = {"modes/bonus/mode.py": BONUS.format(keep=keep, more=more, settings=settings)}
    return GameRig(basic_machine(tmp_path, edit=with_bonus, files=files, example="display"))


@pytest.fixture
def game(tmp_path):
    rig = _rig(tmp_path)
    yield rig
    rig.stop()


def _scored(game, ramps=3, modes=2, multiplier=5):
    game.start_game()
    game.player.ramps, game.player.modes, game.player.bonus_multiplier = ramps, modes, multiplier


def _bonus(game, seconds=30):
    game.drain()
    game.advance(seconds)


def describe_its_steps():
    STEPS = """

        def begin(self):
            super().begin()
            self.post("lights_up")

        def count(self, entry, score, hits):
            super().count(entry, score, hits)
            self.post("ping", running=self.running_total)

        def worth(self, entry):
            score, hits = super().worth(entry)
            return score * 2, hits"""

    def it_lets_a_game_add_to_them_and_decide_differently(tmp_path):
        game = _rig(tmp_path, settings=STEPS)
        try:
            _scored(game, ramps=3, modes=2, multiplier=1)
            _bonus(game)
            expect(game).to_have_posted("lights_up", times=1)
            expect(game).to_have_posted("ping", times=4)         # one for each entry counted
            expect(game.last_posted("ping")).to_equal({"running": 2 * (3000 + 10000 + 0 + 2000)})
        finally:
            game.stop()


def describe_the_bonus():
    def it_counts_each_entry_times_its_player_variable(game):
        _scored(game)
        _bonus(game)
        expect(
            (game.last_posted("bonus_ramps")["score"], game.last_posted("bonus_ramps")["hits"])
        ).to_equal((3000, 3))
        expect(
            (game.last_posted("bonus_modes")["score"], game.last_posted("bonus_modes")["hits"])
        ).to_equal((10000, 2))
        # shown anyway: skip_if_zero=False
        expect(game.last_posted("bonus_undefined_var")["score"]).to_equal(0)
        expect(
            (game.last_posted("bonus_static")["score"], game.last_posted("bonus_static")["hits"])
        ).to_equal((2000, 1))

    def it_multiplies_the_subtotal_and_adds_the_total_to_the_score(game):
        _scored(game)
        _bonus(game)
        expect(game.last_posted("bonus_subtotal")["score"]).to_equal(15000)
        expect(game.last_posted("bonus_multiplier")["multiplier"]).to_equal(5)
        expect(game.last_posted("bonus_total")["score"]).to_equal(75000)
        expect(game.player.score).to_equal(75000)

    def it_resets_only_the_entries_that_say_so(game):
        _scored(game)
        _bonus(game)
        expect((game.player.ramps, game.player.modes)).to_equal((0, 2))

    def it_keeps_the_multiplier_with_keep_multiplier(game):
        _scored(game)
        _bonus(game)
        expect(game.player.bonus_multiplier).to_equal(5)

    def it_holds_the_balls_end_until_its_done(game):
        _scored(game)
        game.drain()
        expect(game.mode("bonus")).to_be_running()
        expect(game.player.ball).to_equal(1)
        game.advance(30)
        expect(game.mode("bonus")).to_be_stopped()
        expect(game.player.ball).to_equal(2)

    def it_shows_each_entry_two_seconds_apart(game):
        _scored(game)
        game.drain()                                   # bonus_start
        expect(game.times_posted("bonus_ramps")).to_equal(0)
        game.advance(2)
        expect(game.times_posted("bonus_ramps")).to_equal(1)
        expect(game.times_posted("bonus_modes")).to_equal(0)
        game.advance(2)
        expect(game.times_posted("bonus_modes")).to_equal(1)

    def it_shows_each_entry_on_its_scene(game):
        _scored(game)
        game.drain()
        game.advance(2)
        expect(game.scene()).to_equal("bonus")
        expect(game.screen()).to_contain("RAMPS")
        expect(game.screen()).to_contain("3,000")

    def it_skips_the_multiplier_when_its_1(game):
        _scored(game, multiplier=1)
        _bonus(game)
        expect(game).not_to_have_posted("bonus_subtotal")
        expect(game).not_to_have_posted("bonus_multiplier")
        expect(game.last_posted("bonus_total")["score"]).to_equal(15000)

    def it_skips_an_entry_worth_nothing(game):
        _scored(game, modes=0)
        _bonus(game)
        expect(game).not_to_have_posted("bonus_modes")

    def it_hurries_up_on_flipper_cancel(game):
        _scored(game)
        game.drain()
        game.post("flipper_cancel")                   # at once, then half a second apart
        expect(game.times_posted("bonus_ramps")).to_equal(1)
        game.advance(0.5)
        expect(game.times_posted("bonus_modes")).to_equal(1)

    def it_hurries_up_with_both_flippers(game):
        _scored(game)
        game.drain()
        game.switch("s_left_flipper", state="active")
        expect(game).not_to_have_posted("flipper_cancel")
        game.switch("s_right_flipper", state="active")
        expect(game.times_posted("flipper_cancel")).to_equal(1)
        expect(game.times_posted("bonus_ramps")).to_equal(1)

    def it_gives_nothing_after_a_tilt_but_still_resets(game):   # MPF: testBonusTilted
        _scored(game)
        game.game.is_tilted = True
        game.drain()
        game.advance(1)
        expect(game.player.score).to_equal(0)
        expect(game).not_to_have_posted("bonus_start")
        expect(game.player.ramps).to_equal(0)


def describe_customizing_it():
    def it_skips_a_bonus_worth_nothing(tmp_path):
        game = _rig(tmp_path, settings="""
        is_skipped_if_zero = True
        entries = (Entry("bonus_ramps", 1000, player_variable="ramps", will_reset=True),)""")
        _scored(game, ramps=0)
        game.drain()
        expect(game).not_to_have_posted("bonus_start")
        expect(game.game.player.ball).to_equal(2)      # straight to the next ball
        game.player.ramps = 1
        game.drain()
        expect(game).to_have_posted("bonus_start")
        game.stop()

    # MPF: testBonusNoKeepMultiplier
    def it_puts_the_multiplier_back_to_1_without_keep_multiplier(tmp_path):
        rig = _rig(tmp_path, keep="False")
        try:
            _scored(rig)
            _bonus(rig)
            expect(rig.player.bonus_multiplier).to_equal(1)
        finally:
            rig.stop()

    # MPF: testBonusDynamicKeepMultiplier
    def it_decides_keep_multiplier_with_a_function(tmp_path):
        rig = _rig(tmp_path, keep="lambda mode: mode.player.ramps > 5")   # 3 ramps: no
        try:
            _scored(rig)
            _bonus(rig)
            expect(rig.player.bonus_multiplier).to_equal(1)
        finally:
            rig.stop()

    def it_computes_an_entry_with_a_function(tmp_path):   # Fallout's: (slurm_caps_total * 25 ...)
        more = '\n            Entry("bonus_caps", lambda mode: mode.player.caps * 25),'
        rig = _rig(tmp_path, more=more)
        try:
            _scored(rig)
            rig.player.caps = 4
            _bonus(rig)
            expect(rig.last_posted("bonus_caps")["score"]).to_equal(100)
        finally:
            rig.stop()

    def it_rounds_with_rounding_value(tmp_path):
        rig = _rig(
            tmp_path,
            settings='\n        rounding_value = 5000\n        rounding_direction = "down"',
        )
        try:
            _scored(rig, ramps=7)                       # 7,000: down to 5,000
            _bonus(rig)
            expect(rig.last_posted("bonus_ramps")["score"]).to_equal(5000)
        finally:
            rig.stop()

    # MPF: testBonusStopEvent (Grand Prix uses it)
    def it_waits_for_end_bonus_event_to_end(tmp_path):
        rig = _rig(tmp_path, settings='\n        end_event = "bonus_show_ended"')
        try:
            _scored(rig)
            _bonus(rig, seconds=60)
            expect(rig.mode("bonus")).to_be_running()
            rig.post("bonus_show_ended")
            expect(rig.mode("bonus")).to_be_stopped()
        finally:
            rig.stop()

    @pytest.mark.parametrize(
        ("source", "message"),
        [
            (
                "from vukery.modes import Bonus\n\n\nclass NoEntries(Bonus):\n    pass\n",
                "needs its entries",
            ),
            (
                (
                    "from vukery.modes import Bonus, Entry\n\n\nclass Sideways(Bonus):\n"
                    '    entries = (Entry("b", 1),)\n    rounding_direction = "sideways"\n'
                ),
                "up or down",
            ),
        ],
    )
    def it_explains_a_mistake(tmp_path, source, message):
        def with_bonus(config):
            config["modes"] = [*config["modes"], "bonus"]

        with pytest.raises(ConfigError, match=message):
            GameRig(
                basic_machine(
                    tmp_path,
                    edit=with_bonus,
                    files={"modes/bonus/mode.py": source},
                    example="display",
                )
            )
