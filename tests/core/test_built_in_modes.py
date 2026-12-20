"""Built-in modes: a game changes them with a subclass (settings, the look, public steps and
handlers), never what's private to them, and replaces only the optional ones."""

from typing import ClassVar

import pytest

from tests.helpers import basic_machine
from vukery import Mode, on
from vukery.core.errors import ConfigError
from vukery.modes import Attract
from vukery.modes.built_in import BuiltInMode, resolve
from vukery.testing import GameRig, expect


class Lottery(BuiltInMode, built_in=True):   # an optional built-in, for these specs
    is_optional = True
    odds: ClassVar[int] = 10
    look: ClassVar[str] = "plain"

    def pays(self, player):
        return "credit"

    def mode_start(self, **_):
        self.started = True

    def _draw(self):
        return 7


def describe_changing_a_built_in_mode():
    def it_changes_its_settings_and_steps():
        class Lucky(Lottery):
            odds = 2
            look = "gold"

            def pays(self, player):
                return "extra ball"

        expect((Lucky.odds, Lucky.look, Lucky.pays(None, 1))).to_equal((2, "gold", "extra ball"))

    def it_keeps_the_built_in_modes_name():
        class LuckyLottery(Lottery):
            odds = 2

        expect(LuckyLottery.name).to_equal("lottery")

    def it_may_add_helpers_and_handlers_of_its_own():
        class Lucky(Lottery):
            def _odds_tonight(self):
                return 3

            @on.switch("s_target")
            def target(self):
                pass

        expect(Lucky._odds_tonight(None)).to_equal(3)

    def it_may_override_mode_start():
        class Rewired(Lottery):
            def mode_start(self, **_):
                super().mode_start()

        expect(Rewired.mode_start).not_to_be(Lottery.mode_start)

    def it_refuses_to_override_whats_private_to_it():
        with pytest.raises(ConfigError, match="_draw is private to it"):

            class Rigged(Lottery):
                def _draw(self):
                    return 1

    def it_refuses_to_override_whats_private_to_any_mode():
        with pytest.raises(ConfigError, match="_give_back is private to it"):

            class Greedy(Lottery):
                def _give_back(self):
                    pass

    def it_changes_a_core_modes_settings_too():
        class EagerAttract(Attract):
            priority = 50

        expect(EagerAttract.priority).to_equal(50)


def describe_a_step_overridden():
    STEPS = """
        from vukery import Mode, on


        class Base(Mode):
            start_on = "ball_started"

            @on.event("hit")
            def hit(self):
                self.post("base_hit")


        class Harder(Base):
            name = "harder"

            def hit(self):                    # no @on: it keeps Base's
                super().hit()
                self.post("harder_hit")

            @on.event("slam")                 # adds to Base's
            def hit_too(self):
                self.hit()
    """

    def it_still_runs_on_its_events_once(tmp_path):
        rig = GameRig(basic_machine(tmp_path, files={"modes/harder/mode.py": STEPS}))
        try:
            rig.start_game()
            rig.post("hit")
            expect(rig).to_have_posted("harder_hit", times=1)
            expect(rig).to_have_posted("base_hit", times=1)    # through super(), once
        finally:
            rig.stop()

    def it_runs_on_events_of_its_own_too(tmp_path):
        steps = STEPS.replace("""
            @on.event("slam")                 # adds to Base's
            def hit_too(self):
                self.hit()
""", """
            @on.event("slam")                 # adds to Base's
            def hit(self):
                super().hit()
                self.post("harder_hit")
""").replace("""
            def hit(self):                    # no @on: it keeps Base's
                super().hit()
                self.post("harder_hit")
""", "")
        rig = GameRig(basic_machine(tmp_path, files={"modes/harder/mode.py": steps}))
        try:
            rig.start_game()
            rig.post("hit")
            rig.post("slam")
            expect(rig).to_have_posted("harder_hit", times=2)    # on Base's event, and its own
        finally:
            rig.stop()


def describe_replacing_a_built_in_mode():
    def it_runs_a_customized_one():
        class Lucky(Lottery):
            odds = 2

        expect(resolve(Lottery, Lucky)).to_be(Lucky)

    def it_runs_a_games_own_instead_of_an_optional_one():
        class MyLottery(Mode):
            name = "lottery"

        expect(resolve(Lottery, MyLottery)).to_be(MyLottery)

    def it_refuses_to_replace_a_core_one():
        class MyAttract(Mode):
            name = "attract"

        with pytest.raises(
            ConfigError,
            match="which a game can't replace. Change it with a subclass",
        ):
            resolve(Attract, MyAttract)

    def it_loads_a_games_customization_from_its_mode_folder(tmp_path):
        folder = basic_machine(
            tmp_path,
            files={
                "modes/attract/mode.py": """
            from vukery.modes import Attract


            class QuietAttract(Attract):   # changes nothing
                pass
        """
            },
        )
        rig = GameRig(folder)
        try:
            expect(type(rig.mode("attract")).__name__).to_equal("QuietAttract")
            expect(rig.mode("attract")).to_be_running()
        finally:
            rig.stop()

    def it_explains_a_games_attract_that_isnt_a_customization(tmp_path):
        folder = basic_machine(
            tmp_path,
            files={
                "modes/attract/mode.py": """
            from vukery import Mode


            class Attract(Mode):
                pass
        """
            },
        )
        with pytest.raises(
            ConfigError,
            match="modes: attract is vukery's Attract, which a game can't replace",
        ):
            GameRig(folder)
