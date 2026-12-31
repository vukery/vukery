"""Errors raised by vukery."""

from typing import TYPE_CHECKING, ClassVar


class VukeryError(Exception):
    """Base class for vukery errors."""


class ConfigError(VukeryError):
    """The machine config is invalid."""


class HardwareError(VukeryError):
    """Hardware reported a problem, or doesn't match the config."""


class CoilLimitError(VukeryError):
    """A coil was asked to do something outside its configured limits."""


# config keys vukery 0.1 named again: a yes or no reads like a question, and a name doesn't
# repeat its section (docs/getting-started/coming-from-mpf.md). An old one is refused with its new
# name.
RENAMED_SETTINGS = {
    "debug": "is_debugging",
    "wired": "is_wired",
    "enabled": "is_enabled",
    "autosave": "will_autosave",
    "persist": "is_persistent",
    "toggle": "is_toggle",
    "invert": "is_inverted",
    "preload": "is_preloaded",
    "arrangement_lock": "is_arrangement_locked",
    "opp": "is_opp",
    "mute_unconfigured_switches": "will_mute_unconfigured_switches",
    "ignore_reboot": "will_ignore_reboot",
    "default_recycle": "will_recycle",
    "allow_enable": "can_enable",
    "pulse_with_timed_enable": "will_pulse_with_timed_enable",
    "mechanical_eject": "is_mechanical_eject",
    "auto_fire_on_unexpected_ball": "will_auto_fire_on_unexpected_ball",
    "enable_ball_search": "is_ball_search_enabled",
    "reverse_switch": "is_switch_reversed",
    "use_eos": "will_use_eos",
    "repulse_on_eos_open": "will_repulse_on_eos_open",
    "auto_launch": "is_auto_launch",
    "only_last_ball": "is_last_ball_only",
    "balls_to_save": "balls",
    "balls_to_hold": "balls",
    "ball_count": "balls",
    "ball_count_type": "will_add",
    "queue_c_side_while_preferred": "will_queue_c_side_while_preferred",
    "early_ball_save_events": "early_save_events",
}


# MPF settings vukery leaves out, and what a game does instead: said with the error that refuses
# one, so a migration knows it can let it go
STUCK = "vukery doesn't switch off a bumper whose switch is stuck: leave it out"
LEFT_OUT = {
    "eject_coil_enable_time": "a longer default_pulse_ms on the eject coil ejects as hard",
    "timeout_watch_time": STUCK,
    "timeout_max_switch_hits": STUCK,
    "timeout_disable_time": STUCK,
}


def left_out(unknown: list[str]) -> str:
    """What to do instead of the settings vukery leaves out, if any of ``unknown`` are: to add to
    the error that refuses them."""
    said = dict.fromkeys(LEFT_OUT[name] for name in unknown if name in LEFT_OUT)
    return "".join(f" ({instead})" for instead in said)


def unknown_settings(where: str, unknown: list[str]) -> ConfigError:
    """The error for settings a section doesn't take, naming the new name of a renamed one."""
    renamed = [f"{old} is {RENAMED_SETTINGS[old]}" for old in unknown if old in RENAMED_SETTINGS]
    others = [name for name in unknown if name not in RENAMED_SETTINGS]

    parts: list[str] = []
    if others:
        parts.append(f"unknown setting(s): {', '.join(others)}")
    if renamed:
        parts.append(f"renamed in vukery: {', '.join(renamed)}")
    return ConfigError(f"{where}: {'; '.join(parts)}{left_out(unknown)}")


class RenamedState:
    """State vukery 0.2 named as a question (``mode.active`` is ``is_active``): reading it by its
    old name is an error that says the new one."""

    renamed_state: ClassVar[dict[str, str]] = {}

    if not TYPE_CHECKING:   # pyright still sees the old names as missing

        def __getattr__(self, name):
            kind = type(self).__name__
            new = type(self).renamed_state.get(name)
            if new is None:
                raise AttributeError(f"{kind!r} object has no attribute {name!r}", name=name)
            raise AttributeError(f"{kind}.{name} is {new} since vukery 0.2", name=name)
