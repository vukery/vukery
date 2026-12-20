"""The cobrapin: section: MPF's opp: settings, and opp: true for a chain of legacy boards."""

import pytest

from vukery.core.errors import ConfigError
from vukery.platforms.cobrapin.config import ChainConfig, CobraPinConfig
from vukery.testing import expect


def describe_cobrapin_config():
    def it_takes_one_port_as_chain_0():
        config = CobraPinConfig.from_yaml({"ports": "/dev/ttyACM0"})
        expect(config.chains).to_equal((ChainConfig("0", "/dev/ttyACM0"),))

    def it_takes_mpfs_ports_and_chains():
        config = CobraPinConfig.from_yaml(
            {"ports": "/dev/a, /dev/b", "chains": {0: "/dev/a", 1: "/dev/b"}}
        )
        expect([chain.name for chain in config.chains]).to_equal(["0", "1"])
        expect([chain.opp for chain in config.chains]).to_equal([False, False])

    def it_marks_a_chain_of_legacy_boards():
        config = CobraPinConfig.from_yaml(
            {"chains": {0: {"port": "/dev/a", "is_opp": True}, 1: "/dev/b"}}
        )
        expect([chain.opp for chain in config.chains]).to_equal([True, False])

    def it_finds_one_of_each_kind_with_port_auto():
        chains = {0: {"port": "auto", "is_opp": True}, 1: "auto"}
        expect(len(CobraPinConfig.from_yaml({"chains": chains}).chains)).to_equal(2)
        with pytest.raises(ConfigError, match="one of each"):
            CobraPinConfig.from_yaml({"chains": {0: "auto", 1: "auto"}})

    def it_has_mpfs_defaults():
        config = CobraPinConfig.from_yaml({"ports": "/dev/a"})
        defaults = (config.baud, config.poll_hz, config.incand_update_hz, config.is_debugging)
        expect(defaults).to_equal((115200, 100, 25, False))

    @pytest.mark.parametrize(
        ("data", "message"),
        [
            ({}, "needs chains"),
            ({"ports": "/dev/a, /dev/b"}, "several ports need chains"),
            ({"ports": "/dev/a", "chains": {0: "/dev/b"}}, "/dev/a isn't in chains"),
            ({"chains": {0: "/dev/a", 1: "/dev/a"}}, "same port"),
            ({"chains": {"0-1": "/dev/a"}}, "can't have a dash"),
            ({"chains": {0: {"is_opp": True}}}, "needs a port"),
            ({"chains": {0: None}}, "expected a port"),
            ({"chains": {0: {"port": "/dev/a", "is_opp": "yes"}}}, "must be true or false"),
            ({"chains": {0: {"port": "/dev/a", "old": True}}}, "chains: 0: unknown setting"),
            ({"ports": "/dev/a", "colour": "red"}, "unknown setting\\(s\\): colour"),
            ({"ports": "/dev/a", "poll_hz": 0}, "poll_hz: expected a whole number above 0"),
        ],
    )
    def it_refuses(data, message):
        with pytest.raises(ConfigError, match=message):
            CobraPinConfig.from_yaml(data)
