"""The machine's devices, made from its config as it starts: switches, coils, lights and their
groups, ball devices, flippers and autofire coils, ball saves and holds, multiballs, drop
targets. One that isn't wired yet (``is_wired: false``) is the stand-in platform's."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from vukery.core.errors import ConfigError
from vukery.core.switches import SwitchConfig
from vukery.devices.ball_device import BallDevice, BallDeviceConfig
from vukery.devices.ball_hold import BallHold, BallHoldConfig
from vukery.devices.ball_save import BallSave, BallSaveConfig
from vukery.devices.coil import NORMAL, STRENGTHS, Coil, CoilConfig
from vukery.devices.drop_target import (
    DropTarget,
    DropTargetBank,
    DropTargetBankConfig,
    DropTargetConfig,
)
from vukery.devices.light import Light, LightConfig
from vukery.devices.light_group import LightGroup, tagged_groups
from vukery.devices.multiball import Multiball, MultiballConfig
from vukery.devices.rules import AutofireCoil, Flipper
from vukery.devices.segment_display import segment_displays
from vukery.devices.switch_group import SwitchGroup
from vukery.media import keyboard

if TYPE_CHECKING:
    from vukery.core.machine import Machine


def create_devices(machine: Machine) -> None:
    _switches(machine)
    _coils(machine)
    _lights(machine)
    _ball_devices(machine)
    _rules(machine)
    # vuk me's keys
    machine.keyboard = keyboard.load(
        machine.config.section("keyboard"),
        set(machine.switches.switches),
    )
    _ball_handling(machine)
    _drop_targets(machine)
    machine.set_up_balls()


def _entries(machine: Machine, section: str) -> list[tuple[str, dict[str, Any]]]:
    return [(name, entry or {}) for name, entry in machine.config.section(section).items()]


def _platform_of(machine: Machine, config: SwitchConfig | CoilConfig | LightConfig) -> Any:
    return machine.platform if config.is_wired else machine.unwired


def _coil_platform(machine: Machine, config: CoilConfig) -> Any:
    """A coil's platform: the System 11 A/C overlay when there is one and it's wired,
    else the board."""
    if machine.system11 is not None and config.is_wired:
        return machine.system11
    return _platform_of(machine, config)


def _switches(machine: Machine) -> None:
    for name, entry in _entries(machine, "switches"):
        switch = SwitchConfig.from_yaml(name, entry)
        machine.switches.add(switch, _platform_of(machine, switch))
    for name, members in machine.config.section("switch_groups").items():
        machine.switch_groups[name] = SwitchGroup.from_yaml(
            name,
            members,
            machine.switches.switches,
        )


def _coils(machine: Machine) -> None:
    most = machine.platform.features["max_pulse"]
    for name, entry in _entries(machine, "coils"):
        coil = CoilConfig.from_yaml(name, entry)
        machine.coils[name] = Coil(coil, _coil_platform(machine, coil), most)
        _restore_strength(machine, machine.coils[name])
    if changed := [c for c in machine.coils.values() if c.strength != NORMAL]:
        listed = ", ".join(f"{c.name} {c.strength} ({c.pulse_ms()} ms)" for c in changed)
        machine.info_log("Coil strengths set in maintenance: %s", listed)


def _restore_strength(machine: Machine, coil: Coil) -> None:
    """The strength an operator chose, unless the config's pulse has changed since: whoever
    changed it tuned the coil again, so the choice is dropped for good."""
    match machine.variables.get(f"coil_strength_{coil.name}"):
        case {"strength": str() as strength, **pulse} if strength in STRENGTHS.keys() - {NORMAL}:
            pass
        case _:
            return

    if pulse == coil.configured_pulse():
        coil.strength = strength
        return
    machine.info_log(
        "Coil %s: its pulse changed in the config, so it's not %s any more",
        coil.name,
        strength,
    )
    machine.set_coil_strength(coil.name, NORMAL)


def _lights(machine: Machine) -> None:
    for name, entry in _entries(machine, "lights"):
        config = LightConfig.from_yaml(name, entry)
        light = Light(config, _platform_of(machine, config), machine.lights, machine.now)
        light.in_game = lambda: machine.game is not None
        machine.lights[name] = light
    if not machine.is_platform_simulated() and (names := machine.not_wired()):
        machine.warning_log("Not wired yet, so left out: %s", ", ".join(names))
    _light_groups(machine)
    machine.segment_displays = segment_displays(
        machine.config.section("segment_displays"),
        machine.events.post,
    )


def _light_groups(machine: Machine) -> None:
    """``light_groups:``, then a group for each of the lights' tags."""
    for name, members in machine.config.section("light_groups").items():
        machine.light_groups[name] = LightGroup.from_yaml(name, members, machine.lights)
    machine.light_groups.update(tagged_groups(machine.lights, machine.light_groups))


def _ball_devices(machine: Machine) -> None:
    for name, entry in _entries(machine, "ball_devices"):
        machine.ball_devices[name] = BallDevice(BallDeviceConfig.from_yaml(name, entry), machine)
    for device in machine.ball_devices.values():
        _connect(machine, device)


def _connect(machine: Machine, device: BallDevice) -> None:
    """A device's eject targets know it's their source; a trough or a drain says it's drained."""
    for target in device.config.eject_targets:
        if target != "playfield" and target not in machine.ball_devices:
            raise ConfigError(
                f"ball_devices: {device.name}: eject_targets: no ball device named "
                f"{target!r} (or use playfield)"
            )
        if target in machine.ball_devices:
            machine.ball_devices[target].sources.append(device)
    if any(tag in device.config.tags for tag in ("trough", "drain")):
        machine.events.add_handler(
            f"balldevice_{device.name}_ball_enter",
            machine.ball_drained,
            priority=20,
        )


def _rules(machine: Machine) -> None:
    for name, entry in _entries(machine, "flippers"):
        machine.flippers[name] = Flipper.from_yaml(name, entry, machine)
    for name, entry in _entries(machine, "autofire_coils"):
        machine.autofire_coils[name] = AutofireCoil.from_yaml(name, entry, machine)


def _ball_handling(machine: Machine) -> None:
    for name, entry in _entries(machine, "ball_saves"):
        machine.ball_saves[name] = BallSave(BallSaveConfig.from_yaml(name, entry), machine)
    for name, entry in _entries(machine, "ball_holds"):
        machine.ball_holds[name] = BallHold(
            BallHoldConfig.from_yaml(name, entry, machine.ball_devices),
            machine,
        )
    for name, entry in _entries(machine, "multiballs"):
        machine.multiballs[name] = Multiball(
            MultiballConfig.from_yaml(name, entry, machine.ball_devices),
            machine,
        )


def _drop_targets(machine: Machine) -> None:
    for name, entry in _entries(machine, "drop_targets"):
        machine.drop_targets[name] = DropTarget(DropTargetConfig.from_yaml(name, entry), machine)
    for name, entry in _entries(machine, "drop_target_banks"):
        machine.drop_target_banks[name] = DropTargetBank(
            DropTargetBankConfig.from_yaml(name, entry),
            machine,
        )
