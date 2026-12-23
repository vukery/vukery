"""State vukery 0.2 named as a question: read by its old name, it says the new one."""

import pytest

from tests.helpers import basic_machine
from vukery.testing import GameRig


@pytest.fixture
def game(tmp_path):
    rig = GameRig(basic_machine(tmp_path))
    yield rig
    rig.stop()


def describe_renamed_state():
    def it_names_a_modes_new_one(game):
        with pytest.raises(AttributeError, match="Attract.active is is_active since vukery 0.2"):
            _ = game.mode("attract").active

    def it_names_the_games_own_too(game):
        game.start_game()
        with pytest.raises(AttributeError, match="Game.tilted is is_tilted"):
            _ = game.game.tilted
        with pytest.raises(AttributeError, match="Game.stopping is is_stopping"):
            _ = game.game.stopping

    def it_names_a_devices_new_one(game):
        flipper = next(iter(game.machine.flippers.values()))
        with pytest.raises(AttributeError, match="Flipper.enabled is is_enabled"):
            _ = flipper.enabled

    def it_says_nothing_more_for_what_was_never_there(game):
        with pytest.raises(AttributeError, match="has no attribute 'colour'"):
            _ = game.mode("attract").colour
