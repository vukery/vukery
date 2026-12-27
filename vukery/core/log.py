"""Logging for vukery: one format, one file per environment, every component switchable.

- **Format** matches MPF's, so logs read the same:
  ``2026-11-25 21:04:10,651 : INFO : fast.net : Connected to FP-CPU-002-2 with firmware v01.05``
- **One file per environment** (``log/development.log``, ``log/production.log``),
  appended to on every run after a line naming vukery's version and the game's, and
  rotated by size into gzipped files. Not a new timestamped file per run like MPF.
- **Debug by default:** the file keeps everything, so a problem seen on the machine is in
  the log afterwards. The console shows info, or in production only warnings and errors
  (the system journal keeps what the console shows).
- **Every component logs under a dotted name** (``fast.net``, ``fast.switch``,
  ``devices.coil.c_test``, ``modes.hole_score``…). A level set on a name applies to
  everything under it, so ``fast: debug`` turns on all FAST logging and
  ``fast.rgb: off`` silences just the RGB port. There's no other on/off mechanism:
  the per-component ``is_debugging: true`` keys (MPF's ``debug: true``) mean the same as
  setting that component to ``debug`` here.

``VUK_LOG`` sets one level for everything on the fly, overriding the whole
``logging:`` config (like Rails' log level)::

    VUK_LOG=debug vuk me

Levels: debug, info, warning, error. Per-component levels only come from the
``logging:`` config section::


    logging:
      level: debug       # default for everything
      console: info      # the most detail the console shows (production: warning)
      file: debug        # the most detail the log file gets
      components:        # per component; children inherit
        fast: debug
        fast.rgb: off
        events: warning
"""

import gzip
import logging
import logging.handlers
import os
import shutil
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from vukery.core.errors import ConfigError
from vukery.core.yaml_values import mapping

ROOT = "vukery"
FORMAT = "%(asctime)s : %(levelname)s : %(name)s : %(message)s"
OFF = logging.CRITICAL + 10  # above everything vukery logs
# the console in production, with no console: setting: the journal keeps it, the file the rest
PRODUCTION_CONSOLE = logging.WARNING
GIT_SECONDS = 2.0

VUK_LOG_LEVELS = ("debug", "info", "warning", "error")

LEVELS = {
    "off": OFF,
    "error": logging.ERROR,
    "warning": logging.WARNING,
    "info": logging.INFO,
    "debug": logging.DEBUG,
}


def parse_level(value: Any, where: str) -> int:
    match value:
        case bool():  # YAML turns a bare `off` into False and `on` into True
            return logging.DEBUG if value else OFF
        case str() if value.lower() in LEVELS:
            return LEVELS[value.lower()]
        case _:
            raise ConfigError(
                f"logging: {where}: level must be one of {', '.join(LEVELS)}, got {value!r}"
            )


class ShortNames(logging.Filter):
    """Show ``fast.net`` instead of ``vukery.fast.net`` in output."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.name.startswith(ROOT + "."):
            record.name = record.name[len(ROOT) + 1 :]
        return True


# logging:
SETTINGS = frozenset({"level", "console", "file", "components", "max_file_mb", "backups"})


@dataclass(frozen=True)
class LoggingConfig:
    level: int = logging.DEBUG
    console: int | None = None      # None: info, or warnings and errors in production
    file: int = logging.DEBUG
    components: Mapping[str, int] = field(default_factory=dict[str, int])
    max_file_mb: int = 50
    backups: int = 20

    @classmethod
    def from_yaml(cls, data: Mapping[str, Any] | None) -> LoggingConfig:
        data = data or {}
        unknown = sorted(set(data) - SETTINGS)
        if unknown:
            raise ConfigError(f"logging: unknown setting(s): {', '.join(unknown)}")
        return cls(
            level=parse_level(data.get("level", "debug"), "level"),
            console=parse_level(data["console"], "console") if "console" in data else None,
            file=parse_level(data.get("file", "debug"), "file"),
            components={
                name: parse_level(level, f"components: {name}")
                for name, level in mapping(data.get("components"), "logging: components").items()
            },
            max_file_mb=int(data.get("max_file_mb", 50)),
            backups=int(data.get("backups", 20)),
        )

    def with_vuk_log(self, value: str | None) -> LoggingConfig:
        """Apply a ``VUK_LOG`` level: it overrides every setting, components included.

        Per-component levels only come from the ``logging:`` config.
        """
        if not value or not value.strip():
            return self
        match value.strip().lower():
            case "debug" | "info" | "warning" | "error" as name:
                level = LEVELS[name]
            case _:
                raise ConfigError(
                    f"VUK_LOG must be one of {', '.join(VUK_LOG_LEVELS)}, got {value!r}. "
                    "Per-component levels go in the logging: config."
                )
        return LoggingConfig(level, level, level, {}, self.max_file_mb, self.backups)


def get_logger(name: str) -> logging.Logger:
    """The logger for a component, e.g. ``get_logger("fast.net")``."""
    return logging.getLogger(f"{ROOT}.{name}")


def describe_game(game_dir: Path, name: str | None = None) -> str:
    """The game for the log's start line: its name (see ``game_name``), and its version and commit
    if it's a git checkout (``grand-prix v0.3.35 (ce1861a)``; ``-dirty`` with changes not
    committed)."""
    name = game_name(game_dir, name)
    version = _git(game_dir, "describe", "--tags", "--always", "--dirty")
    commit = _git(game_dir, "rev-parse", "--short", "HEAD")

    match version, commit:
        case str(), str() if commit not in version:
            return f"{name} {version} ({commit})"
        case str(), _:
            return f"{name} {version}"
        case _:
            return name


def game_name(game_dir: Path, name: str | None = None) -> str:
    """The game's name: ``machine: name:``, else its git repo's (``origin``'s address ends
    ``/grand-prix.git``), else its folder's. On vukery-os the folder is ``game``, so the repo's
    is the one that says which game it is."""
    if name:
        return name

    address = _git(game_dir, "remote", "get-url", "origin")
    if address:
        repo = address.rstrip("/").removesuffix(".git").replace(":", "/").rsplit("/", 1)[-1]
        if repo:
            return repo
    return game_dir.name


def _git(game_dir: Path, *args: str) -> str | None:
    try:
        done = subprocess.run(
            ["git", "-C", str(game_dir), *args],
            capture_output=True,
            text=True,
            timeout=GIT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None

    if done.returncode != 0:
        return None
    return done.stdout.strip() or None


def _gzipped(name: str) -> str:
    return f"{name}.gz"


def _gzip(source: str, dest: str) -> None:
    """A rotated log, compressed: about a tenth of the room."""
    with open(source, "rb") as plain, gzip.open(dest, "wb") as packed:
        shutil.copyfileobj(plain, packed)
    os.remove(source)


def setup_logging(  # smells fine: where it logs, each by name for the command and the specs
    config: LoggingConfig,
    environment: str,
    log_dir: Path | None = None,
    console: bool = True,
    game: str | None = None,
) -> None:
    """Configure vukery's loggers. ``log_dir=None`` means no file (the test environment).
    ``game`` names the game on the run's first line (``describe_game``)."""
    root = logging.getLogger(ROOT)
    _reset(root, config)
    path = None if log_dir is None else log_dir / f"{environment}.log"
    handlers = [_console(config, environment)] if console else []
    if path is not None:
        handlers.append(_file(config, path))
    _add(root, handlers)
    if path is not None:
        _first_line(path, environment, game)


def _add(root: logging.Logger, handlers: list[logging.Handler]) -> None:
    formatter = logging.Formatter(FORMAT)
    short_names = ShortNames()
    for handler in handlers:
        handler.setFormatter(formatter)
        handler.addFilter(short_names)
        root.addHandler(handler)


def _reset(root: logging.Logger, config: LoggingConfig) -> None:
    """No handlers, and each component's level from config. Every vukery logger is reset
    first, so removing a component from config turns it back to the default."""
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()
    root.propagate = False
    root.setLevel(config.level)
    for name, logger in logging.root.manager.loggerDict.items():
        if name.startswith(ROOT + ".") and isinstance(logger, logging.Logger):
            logger.setLevel(logging.NOTSET)
    for name, level in config.components.items():
        get_logger(name).setLevel(level)


def _console(config: LoggingConfig, environment: str) -> logging.Handler:
    stream = logging.StreamHandler()
    default = PRODUCTION_CONSOLE if environment == "production" else logging.INFO
    stream.setLevel(default if config.console is None else config.console)
    return stream


def _file(config: LoggingConfig, path: Path) -> logging.Handler:
    """The environment's log file, rotated and compressed as it fills."""
    path.parent.mkdir(parents=True, exist_ok=True)
    file = logging.handlers.RotatingFileHandler(
        path,
        maxBytes=config.max_file_mb * 1024 * 1024,
        backupCount=config.backups,
        encoding="utf-8",
    )
    file.namer = _gzipped
    file.rotator = _gzip
    file.setLevel(config.file)
    return file


def _first_line(path: Path, environment: str, game: str | None) -> None:
    """A run's first line in the file: vukery's version, when, and the game."""
    from vukery import __version__  # vukery imports this module as it starts

    started = f"vukery {__version__} started {datetime.now():%Y-%m-%d %H:%M:%S} ({environment})"
    running = f": {game}" if game else ""
    with path.open("a", encoding="utf-8") as f:
        f.write(f"\n===== {started}{running} =====\n")


class Logs:
    """Mix-in that gives a class a component logger.

    Stands in for MPF's ``LogMixin`` (the ``debug_log`` / ``info_log`` / … methods
    that code copied from MPF calls).
    """

    log: logging.Logger

    def configure_logging(self, name: str, debug: bool = False) -> None:
        """Use the logger for component ``name``. ``debug=True`` is ``is_debugging: true``."""
        self.log = get_logger(name)
        if debug:
            self.log.setLevel(logging.DEBUG)

    def debug_log(self, msg: str, *args: object) -> None:
        """Log at ``debug``, under this object's logger (``msg`` %-formatted with ``args``)."""
        self.log.debug(msg, *args)

    def info_log(self, msg: str, *args: object) -> None:
        """Log at ``info``, under this object's logger (``msg`` %-formatted with ``args``)."""
        self.log.info(msg, *args)

    def warning_log(self, msg: str, *args: object) -> None:
        """Log at ``warning``, under this object's logger (``msg`` %-formatted with ``args``)."""
        self.log.warning(msg, *args)

    def error_log(self, msg: str, *args: object) -> None:
        """Log at ``error``, under this object's logger (``msg`` %-formatted with ``args``)."""
        self.log.error(msg, *args)
