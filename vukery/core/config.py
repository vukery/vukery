"""Loading a game's config: ``config/*.yaml``, then the environment's files on top.

    config/
      machine.yaml          shared by every environment (any number of .yaml files)
      environments/
        development.yaml    or a folder: development/*.yaml
        test.yaml
        production.yaml

Shared files load in alphabetical order, then the environment's file (or
every file in its folder, alphabetically) is deep-merged on top: the later
value wins wherever both define something.
"""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import yaml

from vukery.core.errors import ConfigError, unknown_settings
from vukery.core.yaml_values import mapping, names, parse_yaml

ENVIRONMENTS = ("development", "test", "production")
DEFAULT_ENVIRONMENT = "development"

SUPPORTED_SECTIONS = {
    "hardware",
    "fast",
    "cobrapin",
    "serial_ports",
    "switches",
    "coils",
    "lights",
    "ball_devices",
    "flippers",
    "autofire_coils",
    "game",
    "modes",
    "player_vars",
    "logging",
    "displays",
    "segment_displays",
    "media",
    "dashboard",
    "light_groups",
    "info_lights",
    "switch_groups",
    "sound_system",
    "sounds",
    "sound_pools",
    "keyboard",
    "ball_saves",
    "playfields",
    "ball_holds",
    "multiballs",
    "drop_targets",
    "drop_target_banks",
    "machine_vars",
    "settings",
    "auditor",
    "machine",
    "maintenance",
    "system11",
}

# Where each section goes, by convention: config/<file>. Any file loads (every config/*.yaml is
# merged), so it's never enforced; `vuk it --organize` moves sections where they belong.
CONFIG_FILES: dict[str, tuple[str, str]] = {
    # file: (what's in it, its sections in order)
    "machine.yaml": (
        "the machine as a whole: its optional modes, balls, maintenance, settings and audits",
        "modes machine maintenance settings machine_vars auditor logging",
    ),
    "switches.yaml": ("switches and switch groups", "switches switch_groups"),
    "lights.yaml": ("lights, light groups and info lights", "lights light_groups info_lights"),
    "coils.yaml": (
        "coils, and the hardware rules that fire them: flippers and autofire coils",
        "coils flippers autofire_coils",
    ),
    "playfield.yaml": (
        "the playfield and what balls go through: ball devices and drop targets",
        "playfields ball_devices drop_targets drop_target_banks",
    ),
    "game.yaml": (
        "the game: balls, players, ball saves, ball holds and multiballs",
        "game player_vars ball_saves ball_holds multiballs",
    ),
    "media.yaml": (
        (
            "what draws and plays: the media controller, displays, segment displays and the sound "
            "system"
        ),
        "media displays segment_displays sound_system",
    ),
    "sounds.yaml": ("sounds and sound pools", "sounds sound_pools"),
    "hardware.yaml": (
        (
            "the hardware platform and its boards (or in environments/production.yaml), the "
            "System 11 A/C relay and the game's own serial ports"
        ),
        "hardware fast cobrapin serial_ports system11",
    ),
    "keyboard.yaml": ("vuk me's keys", "keyboard"),
    "dashboard.yaml": ("vuk me's layout (vuk me writes this file)", "dashboard"),
}
CONFIG_FILE = {
    section: file for file, (_, sections) in CONFIG_FILES.items() for section in sections.split()
}

# The settings of the sections read here and there (the others check their own, by their device).
HARDWARE_SETTINGS = frozenset({"platform"})
GAME_SETTINGS = frozenset({"balls_per_game", "max_players"})
MACHINE_SETTINGS = frozenset({"name", "balls_installed", "min_balls"})
MAINTENANCE_SETTINGS = frozenset({"is_enabled", "hold", "columns", "rows"})
MEDIA_SETTINGS = frozenset({"port", "font"})
# value_type: MPF's; the value keeps its own type
PLAYER_VAR_SETTINGS = frozenset({"initial_value", "value_type"})

# where an MPF section that isn't vukery's says what it becomes
EVERY_MPF_SECTION = (
    "What each MPF section becomes: Coming from MPF, Every MPF section "
    "(https://vukery.com/getting-started/coming-from-mpf/#every-mpf-section)."
)

# MPF sections that hold game logic. In vukery that's Python, in a mode.
GAME_LOGIC_SECTIONS = {
    "variable_player",
    "event_player",
    "queue_event_player",
    "queue_relay_player",
    "random_event_player",
    "show_player",
    "light_player",
    "coil_player",
    "slide_player",
    "widget_player",
    "sound_player",
    "track_player",
    "segment_display_player",
    "blinkenlight_player",
    "score_queue_player",
    "custom_code",
}


def environment() -> str:
    """The environment to run in: ``VUK_ENV``, or ``development``."""
    env = os.environ.get("VUK_ENV", DEFAULT_ENVIRONMENT).strip() or DEFAULT_ENVIRONMENT
    if env not in ENVIRONMENTS:
        raise ConfigError(f"VUK_ENV must be one of {', '.join(ENVIRONMENTS)}, got {env!r}")
    return env


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        old = merged.get(key)
        if isinstance(old, dict) and isinstance(value, dict):
            merged[key] = deep_merge(mapping(old), mapping(value))
        else:
            merged[key] = value
    return merged


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        data: Any = parse_yaml(path.read_text())
    except yaml.YAMLError as e:
        raise ConfigError(f"{path}: {e}") from e
    return mapping(data, str(path))


@dataclass(frozen=True)
class GameConfig:
    """A game's merged config."""

    game_dir: Path
    environment: str
    data: dict[str, Any]

    def section(self, name: str) -> dict[str, Any]:
        return mapping(self.data.get(name), name)

    @property
    def name(self) -> str | None:
        """``machine: name:``: what the logs and recordings call the game (``game_name`` says
        what they call it without one)."""
        match self.section("machine").get("name"):
            case None:
                return None
            case str() as name if name.strip():
                return name.strip()
            case other:
                raise ConfigError(f"machine: name: must be a name, like grand-prix; got {other!r}")

    @property
    def platform(self) -> str:
        """``hardware: platform:``, defaulting to the environment's simulated platform."""
        configured: Any = self.section("hardware").get("platform")
        match configured, self.environment:
            case None, "production":
                raise ConfigError(
                    "production needs hardware: platform: (e.g. fast) in "
                    "config/environments/production.yaml"
                )
            case None, env:
                return env
            case str() as name, _:
                return name
            case other, _:
                raise ConfigError(f"hardware: platform: expected a name, got {other!r}")

    @property
    def modes(self) -> list[str]:
        return list(names(self.data.get("modes"), "modes"))


def load_game_config(game_dir: Path, env: str | None = None) -> GameConfig:
    env = env or environment()
    game_dir = game_dir.resolve()   # absolute: media controllers open its files from other folders
    config_dir = game_dir / "config"
    if not config_dir.is_dir():
        raise ConfigError(f"{game_dir} has no config/ folder. Is this a vukery game?")

    data = _merged(sorted(config_dir.glob("*.yaml")))
    data = deep_merge(data, _merged(_environment_files(config_dir / "environments", env)))
    _check_sections(data)
    _check_settings(data)
    return GameConfig(game_dir=game_dir, environment=env, data=data)


def _merged(paths: list[Path]) -> dict[str, Any]:
    data: dict[str, Any] = {}
    for path in paths:
        data = deep_merge(data, _load_yaml(path))
    return data


def _environment_files(env_dir: Path, env: str) -> list[Path]:
    """An environment's own config: ``environments/<env>.yaml``, or the files in ``<env>/``."""
    env_file = env_dir / f"{env}.yaml"
    env_folder = env_dir / env
    if env_file.is_file() and env_folder.is_dir():
        raise ConfigError(f"Use either {env_file} or {env_folder}/, not both")
    if env_file.is_file():
        return [env_file]
    return sorted(env_folder.glob("*.yaml"))       # none, with no such folder


def _check_sections(data: dict[str, Any]) -> None:
    logic = sorted(set(data) & GAME_LOGIC_SECTIONS)
    if logic:
        raise ConfigError(
            f"{', '.join(logic)}: that's game logic, which vukery writes in Python, in a mode. "
            f"{EVERY_MPF_SECTION}"
        )
    unknown = sorted(set(data) - SUPPORTED_SECTIONS)
    if unknown:
        raise ConfigError(
            f"Config sections vukery doesn't support (yet): {', '.join(unknown)}. "
            f"{EVERY_MPF_SECTION}"
        )


def _check_settings(data: dict[str, Any]) -> None:
    for section, settings in (
        ("hardware", HARDWARE_SETTINGS),
        ("game", GAME_SETTINGS),
        ("media", MEDIA_SETTINGS),
        ("machine", MACHINE_SETTINGS),
        ("maintenance", MAINTENANCE_SETTINGS),
    ):
        if unknown := sorted(set(mapping(data.get(section), section)) - settings):
            raise unknown_settings(f"{section}", unknown)
    for name, spec in mapping(data.get("player_vars"), "player_vars").items():
        match spec:
            case dict() if unknown := sorted(set(cast(dict[str, Any], spec)) - PLAYER_VAR_SETTINGS):
                raise unknown_settings(f"player_vars: {name}", unknown)
            case _:
                pass
