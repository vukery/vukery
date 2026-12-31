"""Config keys vukery 0.1 named again are refused with their new names."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.testing import GameRig


def describe_a_renamed_config_key():
    def it_names_the_new_one(tmp_path):
        def edit(config):
            config["switches"]["s_tilt"] = {"number": "9", "wired": False}

        with pytest.raises(ConfigError, match="renamed in vukery: wired is is_wired"):
            GameRig(basic_machine(tmp_path, edit=edit))

    def it_still_lists_what_was_never_a_setting(tmp_path):
        def edit(config):
            config["coils"] = {"c_x": {"number": "1", "allow_enable": True, "colour": "red"}}

        message = "colour; renamed in vukery: allow_enable is can_enable"
        with pytest.raises(ConfigError, match=message):
            GameRig(basic_machine(tmp_path, edit=edit))


def describe_a_setting_vukery_leaves_out():
    def it_says_what_to_do_instead(tmp_path):
        def edit(config):
            sling = config["autofire_coils"]["left_sling"]
            sling["timeout_watch_time"] = "1s"
            sling["timeout_max_switch_hits"] = 20

        with pytest.raises(ConfigError, match=r"timeout_max_switch_hits, timeout_watch_time \("):
            GameRig(basic_machine(tmp_path, edit=edit))

    def it_says_so_for_a_ball_device(tmp_path):
        def edit(config):
            config["ball_devices"]["bd_trough"]["eject_coil_enable_time"] = "100ms"

        with pytest.raises(ConfigError, match="a longer default_pulse_ms"):
            GameRig(basic_machine(tmp_path, edit=edit))

    def it_says_so_with_an_unknown_setting(tmp_path):
        def edit(config):
            config["coils"]["c_trough_eject"]["timeout_disable_time"] = "1s"

        with pytest.raises(ConfigError, match="unknown setting.*bumper whose switch is stuck"):
            GameRig(basic_machine(tmp_path, edit=edit))
