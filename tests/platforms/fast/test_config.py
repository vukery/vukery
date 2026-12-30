"""The fast: net: section, as in MPF."""

import pytest

from vukery.core.errors import ConfigError
from vukery.platforms.fast.config import FastConfig, NetConfig, RgbConfig
from vukery.testing import expect

BOARDS = {
    "pf3208": {"model": "FP-I/O-3208", "order": 1},
    "pf0804": {"model": "FP-I/O-0804", "order": 2},
}


def describe_net_config():
    def it_lists_the_io_loop_boards_in_loop_order():
        config = NetConfig.from_yaml({"controller": "nano", "io_loop": BOARDS})
        expect(config.board_names_in_order()).to_equal(["pf3208", "pf0804"])

    def it_needs_the_board_order_to_have_no_gaps():
        with pytest.raises(ConfigError, match="sequential, starting at 1"):
            NetConfig.from_yaml(
                {"controller": "nano", "io_loop": {"pf3208": {"model": "FP-I/O-3208", "order": 2}}}
            )


def describe_unknown_settings():
    def it_names_them_in_fast():
        with pytest.raises(ConfigError, match="fast: unknown setting\\(s\\): colour"):
            FastConfig.from_yaml({"colour": "red"})

    def it_names_them_in_net():
        with pytest.raises(ConfigError, match="fast: net: unknown setting\\(s\\): colour"):
            NetConfig.from_yaml({"controller": "nano", "colour": "red"})

    def it_names_them_in_an_io_board():
        with pytest.raises(ConfigError, match="io_loop: pf3208: unknown setting\\(s\\): colour"):
            NetConfig.from_yaml(
                {
                    "controller": "nano",
                    "io_loop": {"pf3208": {"model": "FP-I/O-3208", "order": 1, "colour": "red"}},
                }
            )

    def it_names_them_in_rgb():
        with pytest.raises(ConfigError, match="fast: rgb: unknown setting\\(s\\): colour"):
            RgbConfig.from_yaml({"colour": "red"})

    def it_still_names_the_ports_vukery_doesnt_support():
        with pytest.raises(ConfigError, match="aren't supported by vukery yet: dmd"):
            FastConfig.from_yaml({"dmd": {}})


def describe_retro_and_rate_settings():
    @pytest.mark.parametrize("controller", ["sys11", "nano", "neuron"])
    def it_accepts_the_fast_controllers_without_needing_io_boards(controller):
        cfg = NetConfig.from_yaml({"controller": controller})
        expect(cfg.controller).to_equal(controller)
        expect(cfg.gi_hz).to_equal(30)
        expect(cfg.lamp_hz).to_equal(30)

    def it_reads_gi_hz_and_lamp_hz():
        cfg = NetConfig.from_yaml({"controller": "sys11", "gi_hz": 60, "lamp_hz": 25})
        expect((cfg.gi_hz, cfg.lamp_hz)).to_equal((60, 25))

    def it_names_the_valid_controllers_when_one_is_unknown():
        with pytest.raises(ConfigError, match="nano, neuron, sys11"):
            NetConfig.from_yaml({"controller": "retro"})

    @pytest.mark.parametrize("controller", ["wpc89", "wpc95"])
    def it_refuses_wpc_until_a_game_has_one(controller):
        with pytest.raises(ConfigError, match="first vukery game on a WPC machine"):
            NetConfig.from_yaml({"controller": controller})

    @pytest.mark.parametrize("key", ["gi_hz", "lamp_hz"])
    @pytest.mark.parametrize("bad", [0, -1, True, "fast"])
    def it_refuses_non_positive_or_non_integer_rates(key, bad):
        with pytest.raises(ConfigError, match=f"{key} must be a whole number above 0"):
            NetConfig.from_yaml({"controller": "sys11", key: bad})
