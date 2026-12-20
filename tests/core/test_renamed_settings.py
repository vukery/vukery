"""Config keys vukery 0.1 named again are refused with their new names."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.testing import GameRig


def describe_a_renamed_config_key():
    def it_names_the_new_one(tmp_path):
        def edit(config):
            config["switches"]["s_tilt"] = {"number": "9", "wired": False}

        with pytest.raises(ConfigError, match="renamed in vukery 0.1: wired is is_wired"):
            GameRig(basic_machine(tmp_path, edit=edit))

    def it_still_lists_what_was_never_a_setting(tmp_path):
        def edit(config):
            config["coils"] = {"c_x": {"number": "1", "allow_enable": True, "colour": "red"}}

        message = "colour; renamed in vukery 0.1: allow_enable is can_enable"
        with pytest.raises(ConfigError, match=message):
            GameRig(basic_machine(tmp_path, edit=edit))
