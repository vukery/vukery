"""Machine variables and operator settings: what a machine remembers between games and restarts.

- **Machine variables** (MPF: ``machine_vars:``, ``machine.variables``) are
  values that belong to the machine, not a player. ``set()`` posts MPF's
  ``machine_var_<name>`` (``value``, ``prev_value``, ``change``). The ones
  that persist (every one in ``machine_vars:``, unless it says
  ``is_persistent: false``, and any set with ``is_persistent=True``) are kept in
  ``data/machine_vars.yaml``.
- **Settings** (MPF: ``settings:``, ``machine.settings``) are what an operator
  changes: each has a label, its choices (``values``, value → label), a
  default and a sort order. A setting keeps its value in a machine variable
  (its own name, or ``machine_var:``), so it survives a restart.

Saving is gathered up: a change is written within ``SAVE_SECONDS``, and
everything left is written when the machine stops.

Reference: MPF's machine variables and settings controller,
https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/core/machine_vars.py
https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/core/settings_controller.py
"""

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from vukery.core.errors import ConfigError, unknown_settings
from vukery.core.log import get_logger
from vukery.core.yaml_values import mapping, parse_yaml

if TYPE_CHECKING:
    from vukery.core.clock import Clock, Timer
    from vukery.core.events import EventManager

log = get_logger("variables")

MACHINE_VAR_SETTINGS = frozenset({"initial_value", "value_type", "is_persistent"})
SETTING_SETTINGS = frozenset(
    {"label", "sort", "values", "key_type", "default", "machine_var", "settingType"}
)
VALUE_TYPES = {"int": int, "float": float, "str": str}
SAVE_SECONDS = 1.0


def write_yaml(path: Path, header: str, data: Any) -> None:
    """Write a data file whole, so a power cut leaves the old file or the new one, never half of
    one: it's written beside the old one and on the disk (fsync) before it takes its place, and
    the folder's on the disk too, so the change itself isn't lost. Machines are often switched
    off at the wall."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    text = f"# {header}\n" + yaml.safe_dump(data, sort_keys=False)

    with partial.open("w") as file:
        file.write(text)
        file.flush()
        os.fsync(file.fileno())
    os.replace(partial, path)
    _sync_folder(path.parent)


def _sync_folder(folder: Path) -> None:
    """The folder's entries on the disk: a rename is only kept once its folder is."""
    try:
        descriptor = os.open(folder, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    except OSError:
        pass
    finally:
        os.close(descriptor)


def read_yaml(path: Path) -> dict[str, Any]:
    """A data file, or nothing if it's missing or unreadable (logged: the machine carries on)."""
    if not path.is_file():
        return {}
    try:
        data: Any = parse_yaml(path.read_text())
    except (OSError, yaml.YAMLError) as e:
        log.warning("Can't read %s (%s); starting it over", path, e)
        return {}
    return mapping(data, str(path)) if isinstance(data, dict) else {}


class Saver:
    """Writes a data file soon after it changes, once for a burst of changes."""

    def __init__(
        self,
        clock: Clock,
        path: Callable[[], Path],
        header: str,
        data: Callable[[], Any],
    ) -> None:
        self._clock, self._path, self._header, self._data = clock, path, header, data
        self._timer: Timer | None = None

    def soon(self) -> None:
        if self._timer is None:
            self._timer = self._clock.call_later(SAVE_SECONDS, self.now)

    def now(self, **_: Any) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        write_yaml(self._path(), self._header, self._data())

    @property
    def is_pending(self) -> bool:
        return self._timer is not None


@dataclass
class _Var:
    value: Any
    is_persistent: bool


def _value_type(data: dict[str, Any], key: str, default: str, where: str) -> str:
    """A ``value_type`` or ``key_type``: int, float or str."""
    kind = str(data.get(key, default))
    if kind not in VALUE_TYPES:
        raise ConfigError(f"{where}: {key} is int, float or str, not {kind!r}")
    return kind


def _typed(kind: str, value: Any, what: str) -> Any:
    """``value`` as a ``kind`` (int, float or str); ``what`` names it if it can't be."""
    try:
        return VALUE_TYPES[kind](value)
    except TypeError, ValueError:
        raise ConfigError(f"{what} isn't a {kind}") from None


def _declared(name: str, spec: Any) -> _Var:
    """A variable listed in ``machine_vars:``, at its ``initial_value``."""
    where = f"machine_vars: {name}"
    entry = mapping(spec, where)
    if unknown := sorted(set(entry) - MACHINE_VAR_SETTINGS):
        raise unknown_settings(where, unknown)
    kind = _value_type(entry, "value_type", "int", where)
    value = entry.get("initial_value", 0 if kind != "str" else "")
    return _Var(
        _typed(kind, value, f"{where}: initial_value {value!r}"),
        bool(entry.get("is_persistent", True)),
    )


def _saved_value(saved: Any) -> Any:
    """A saved value, or MPF's ``{value: 0.9, expire: null, expire_secs: null}``'s."""
    match saved:
        case {"value": value}:
            return value
        case _:
            return saved


def _change(previous: Any, value: Any) -> Any:
    """How much it changed by, or whether it did, for what isn't a number."""
    try:
        return value - previous
    except TypeError:
        return previous != value


class MachineVariables:
    """``machine.variables``: the machine's own values, some kept across restarts."""

    def __init__(
        self,
        events: EventManager,
        clock: Clock,
        config: dict[str, Any],
        data_dir: Callable[[], Path],
    ):
        self._events = events
        self._vars: dict[str, _Var] = {}
        self._data_dir = data_dir
        self._saver = Saver(
            clock,
            lambda: self.file,
            "vukery's machine variables (kept between restarts)",
            self._persisted,
        )
        for name, spec in config.items():
            self._vars[str(name)] = _declared(str(name), spec)

    @property
    def file(self) -> Path:
        return self._data_dir() / "machine_vars.yaml"

    def load(self) -> None:
        """The values kept from before (MPF: every one saved is kept again). A value saved by MPF
        (``{value: 0.9, expire: null, expire_secs: null}``) is read as its value."""
        for name, saved in read_yaml(self.file).items():
            var = self._vars.setdefault(name, _Var(None, True))
            var.value, var.is_persistent = _saved_value(saved), True

    def get(self, name: str, default: Any = None) -> Any:
        var = self._vars.get(name)
        return default if var is None else var.value

    def __contains__(self, name: str) -> bool:
        return name in self._vars

    @property
    def vars(self) -> dict[str, Any]:
        """Every variable and its value (a copy)."""
        return {name: var.value for name, var in self._vars.items()}

    def set(self, name: str, value: Any, is_persistent: bool | None = None) -> None:
        """Set a variable, posting ``machine_var_<name>`` if it changed. ``is_persistent``
        keeps it across restarts; a variable in ``machine_vars:`` keeps its own setting unless this
        says otherwise."""
        var = self._vars.get(name)
        prev, change = (None, True) if var is None else (var.value, _change(var.value, value))
        var = self._var(name, is_persistent)
        var.value = value
        if not change:
            return
        if var.is_persistent:
            self._saver.soon()
        log.debug("machine_var %s = %r (was %r)", name, value, prev)
        self._events.post(f"machine_var_{name}", value=value, prev_value=prev, change=change)

    def remove(self, name: str) -> None:
        """Take a variable away, if there is one (and off the disk, if it was kept there)."""
        var = self._vars.pop(name, None)
        if var is not None and var.is_persistent:
            self._saver.soon()

    def _var(self, name: str, is_persistent: bool | None) -> _Var:
        """The variable, new if it isn't yet, kept across restarts if ``is_persistent`` says."""
        var = self._vars.get(name)
        if var is None:
            var = self._vars[name] = _Var(None, bool(is_persistent))
        elif is_persistent is not None:
            var.is_persistent = is_persistent
        return var

    def save(self) -> None:
        """Write what's waiting to be written (when the machine stops)."""
        if self._saver.is_pending:
            self._saver.now()

    def _persisted(self) -> dict[str, Any]:
        return {name: var.value for name, var in self._vars.items() if var.is_persistent}


@dataclass(frozen=True)
class Setting:
    name: str
    label: str
    sort: int
    values: dict[Any, str]   # value → its label
    default: Any
    machine_var: str
    setting_type: str = "standard"


FREE_PLAY = Setting("free_play", "Free play", 100, {0: "Off", 1: "On"}, 1, "free_play")
VOLUME_STEPS = 20
# kept in MPF's master_volume, from 0.0 to 1.0, shown as 0 to 20
VOLUME = Setting(
    "volume",
    "Volume",
    10,
    {round(step / VOLUME_STEPS, 2): str(step) for step in range(VOLUME_STEPS + 1)},
    1.0,
    "master_volume",
)


def balls_per_game(default: int) -> Setting:
    """The built-in balls per game: 1 to 5, the game's ``balls_per_game`` by default."""
    choices = sorted({1, 2, 3, 4, 5, default})
    return Setting(
        "balls_per_game",
        "Balls per game",
        20,
        {n: str(n) for n in choices},
        default,
        "balls_per_game",
    )


class Settings:
    """``machine.settings``: operator settings, each kept in a machine variable."""

    def __init__(self, variables: MachineVariables, config: dict[str, Any]) -> None:
        self._variables = variables
        self._settings: dict[str, Setting] = {}
        for name, spec in config.items():
            self._settings[str(name)] = _setting(str(name), mapping(spec, f"settings: {name}"))
        # vukery's, unless the game has its own
        for setting in (VOLUME, FREE_PLAY):
            self._settings.setdefault(setting.name, setting)

    def add(self, setting: Setting) -> None:
        """A setting a mode brings (MPF's ``add_setting``), unless ``settings:`` defines one of
        that name."""
        self._settings.setdefault(setting.name, setting)

    def get(self, name: str) -> Any:
        """A setting's value: what the operator chose, or its default."""
        setting = self._setting(name)
        value = self._variables.get(setting.machine_var, setting.default)
        try:
            known = value in setting.values
        except TypeError:   # unhashable: a list or a mapping someone saved
            known = False
        if not known:
            log.warning(
                "Setting %s holds %r, which isn't one of its values; using its default, %r",
                name,
                value,
                setting.default,
            )
            return setting.default
        return value

    def label(self, name: str) -> str:
        """What a setting's current value is called (``values:``)."""
        return self._setting(name).values[self.get(name)]

    def set(self, name: str, value: Any) -> None:
        setting = self._setting(name)
        if value not in setting.values:
            raise ConfigError(
                f"settings: {name}: {value!r} isn't one of its values "
                f"({', '.join(repr(v) for v in setting.values)})"
            )
        self._variables.set(setting.machine_var, value, is_persistent=True)

    def reset(self) -> None:
        """Every setting back to its default (MPF's factory reset, for settings)."""
        for setting in self._settings.values():
            self._variables.set(setting.machine_var, setting.default, is_persistent=True)
        log.info("Settings reset to their defaults")

    def entries(self, setting_type: str = "standard") -> list[Setting]:
        """The settings of one type (MPF's ``settingType``), in their ``sort`` order."""
        return sorted(
            (s for s in self._settings.values() if s.setting_type == setting_type),
            key=lambda s: s.sort,
        )

    def __contains__(self, name: str) -> bool:
        return name in self._settings

    def _setting(self, name: str) -> Setting:
        if name not in self._settings:
            raise ConfigError(
                f"No setting named {name!r} (settings: {', '.join(self._settings) or 'none'})"
            )
        return self._settings[name]


def _setting(name: str, data: dict[str, Any]) -> Setting:
    where = f"settings: {name}"
    _check_setting(data, where)
    kind = _value_type(data, "key_type", "str", where)
    values = _setting_values(data["values"], kind, where)
    default = _typed(kind, data["default"], f"{where}: {data['default']!r}")
    if default not in values:
        raise ConfigError(f"{where}: default {default!r} isn't one of its values")
    return Setting(
        name,
        str(data["label"]),
        int(data["sort"]),
        values,
        default,
        str(data.get("machine_var") or name),
        str(data.get("settingType", "standard")),
    )


def _setting_values(listed: Any, kind: str, where: str) -> dict[Any, str]:
    """A setting's choices: each value (as its ``key_type``) and its label."""
    values = {
        _typed(kind, value, f"{where}: {value!r}"): str(label)
        for value, label in mapping(listed, f"{where}: values").items()
    }
    if not values:
        raise ConfigError(f"{where}: values: list its choices, value: label")
    return values


def _check_setting(data: dict[str, Any], where: str) -> None:
    if unknown := sorted(set(data) - SETTING_SETTINGS):
        raise unknown_settings(where, unknown)
    if missing := [key for key in ("label", "sort", "values", "default") if key not in data]:
        raise ConfigError(f"{where}: needs {', '.join(missing)}")
