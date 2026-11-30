"""machine.random: the machine's source of chance, and game.random, which fixes what it picks in
a spec."""

import pytest

from tests.helpers import basic_machine
from vukery.core.chance import ForcedPickError, MachineRandom
from vukery.testing import GameRig, expect


@pytest.fixture
def game(tmp_path):
    rig = GameRig(basic_machine(tmp_path))
    yield rig
    rig.stop()


def describe_machine_random():
    def it_picks_by_chance():
        chance = MachineRandom(seed=1)
        picks = [chance.chance(50) for _ in range(200)]
        expect(picks.count(True)).to_be_greater_than(70)
        expect(picks.count(True)).to_be_less_than(130)

    def it_never_comes_up_at_0_and_always_at_100():
        chance = MachineRandom(seed=1)
        expect(any(chance.chance(0) for _ in range(100))).to_be_false()
        expect(all(chance.chance(100) for _ in range(100))).to_be_true()

    def it_is_the_same_from_the_same_seed():
        expect([MachineRandom(seed=7).randint(1, 100) for _ in range(3)]).to_equal(
            [MachineRandom(seed=7).randint(1, 100) for _ in range(3)]
        )


def describe_game_random():
    def it_fixes_the_next_picks_in_order(game):
        game.random(True, "b", 3, 0.5)
        chance = game.machine.random
        expect(chance.chance(1)).to_be_true()
        expect(chance.choice(["a", "b", "c"])).to_equal("b")
        expect(chance.randint(1, 6)).to_equal(3)
        expect(chance.random()).to_equal(0.5)
        expect(chance.forced).to_equal([])

    def it_picks_by_chance_again_once_the_fixed_picks_are_used(game):
        game.random("a")
        game.machine.random.choice(["a", "b"])
        expect(game.machine.random.choice(["x"])).to_equal("x")

    def it_fails_on_a_pick_the_call_cant_return(game):
        game.random("z")
        with pytest.raises(ForcedPickError, match="choice"):
            game.machine.random.choice(["a", "b"])

    def it_fails_on_a_number_out_of_range(game):
        game.random(7)
        with pytest.raises(ForcedPickError, match="randint"):
            game.machine.random.randint(1, 6)

    def it_starts_over_from_a_seed(game):
        game.random(seed=3)
        first = [game.machine.random.randint(1, 100) for _ in range(3)]
        game.random(seed=3)
        expect([game.machine.random.randint(1, 100) for _ in range(3)]).to_equal(first)
