"""Typed config for the CobraPin platform: the ``cobrapin:`` section of machine YAML.

The settings keep the names and defaults of MPF's ``is_opp:`` section:
https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/config_spec.yaml
``chains:`` also takes a mapping for each chain, to say ``is_opp: true``.
"""

from dataclasses import dataclass
from typing import Any, cast

from vukery.core.errors import ConfigError, unknown_settings
from vukery.core.yaml_values import mapping, names

# Every setting each part of cobrapin: takes; anything else is refused.
SETTINGS = frozenset({"ports", "chains", "baud", "poll_hz", "incand_update_hz", "is_debugging"})
CHAIN_SETTINGS = frozenset({"port", "is_opp"})
AUTO = "auto"                 # a port: found by its USB ID


@dataclass(frozen=True)
class ChainConfig:
    """One chain of boards: ``name`` starts its devices' numbers (``0-1-24``)."""

    name: str
    port: str
    opp: bool = False         # legacy OPP boards, from before CobraPin


@dataclass(frozen=True)
class CobraPinConfig:
    chains: tuple[ChainConfig, ...]
    baud: int = 115200
    poll_hz: int = 100        # how often the switches are read, at most
    incand_update_hz: int = 25                # legacy boards' lamps
    is_debugging: bool = False

    @classmethod
    def from_yaml(cls, data: dict[str, Any]) -> CobraPinConfig:
        if unknown := sorted(set(data) - SETTINGS):
            raise unknown_settings("cobrapin", unknown)
        return cls(
            chains=_chains(data),
            baud=_positive(data, "baud", 115200),
            poll_hz=_positive(data, "poll_hz", 100),
            incand_update_hz=_positive(data, "incand_update_hz", 25),
            is_debugging=bool(data.get("is_debugging", False)),
        )


def _positive(data: dict[str, Any], key: str, default: int) -> int:
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ConfigError(f"cobrapin: {key}: expected a whole number above 0, got {value!r}")
    return value


def _chains(data: dict[str, Any]) -> tuple[ChainConfig, ...]:
    ports = names(data.get("ports"), "cobrapin: ports")
    chains = tuple(
        _chain(name, entry)
        for name, entry in mapping(data.get("chains"), "cobrapin: chains").items()
    )
    if not chains:
        return _one_port(ports)
    used = [(chain.port, chain.opp if chain.port == AUTO else None) for chain in chains]
    if len(set(used)) < len(used):
        raise ConfigError(
            "cobrapin: chains: two chains are on the same port (port: auto finds one of each "
            "kind: for two of the same, name their ports)"
        )
    if extra := sorted(set(ports) - {chain.port for chain in chains}):
        raise ConfigError(f"cobrapin: ports: {', '.join(extra)} isn't in chains:")
    return chains


def _one_port(ports: tuple[str, ...]) -> tuple[ChainConfig, ...]:
    """No chains: the one chain, on the one port."""
    match ports:
        case (port,):
            return (ChainConfig("0", port),)
        case ():
            raise ConfigError("cobrapin: needs chains: (or ports: with the one port it's on)")
        case _:
            raise ConfigError(
                "cobrapin: several ports need chains:, to say which is which "
                "(chains: 0: /dev/ttyACM0)"
            )


def _chain(name: str, entry: Any) -> ChainConfig:
    where = f"cobrapin: chains: {name}"
    if "-" in name:
        raise ConfigError(f"{where}: a chain's name can't have a dash")
    match entry:
        case str() as port if port:
            return ChainConfig(name, port)
        case dict():
            return _chain_settings(name, mapping(cast(dict[Any, Any], entry), where), where)
        case _:
            raise ConfigError(f"{where}: expected a port, or port: and opp:, got {entry!r}")


def _chain_settings(name: str, settings: dict[str, Any], where: str) -> ChainConfig:
    if unknown := sorted(set(settings) - CHAIN_SETTINGS):
        raise unknown_settings(f"{where}", unknown)
    if not settings.get("port"):
        raise ConfigError(f"{where}: needs a port")
    opp = settings.get("is_opp", False)
    if not isinstance(opp, bool):
        raise ConfigError(f"{where}: opp must be true or false, got {opp!r}")
    return ChainConfig(name, str(settings["port"]), opp)
