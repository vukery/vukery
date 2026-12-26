"""Where ``vuk me`` keeps the ``table:`` section: the development environment's own config,
``config/environments/development.yaml`` (or ``development/dashboard.yaml``, for an environment
kept as a folder), since only a simulated machine has balls on its playfield.

Saving it rewrites only that file's ``dashboard:`` block: its comments and other settings stay.
"""

from pathlib import Path
from typing import Any

import yaml

from vukery.core.yaml_values import mapping, parse_yaml

ENVIRONMENT = "development"
HEADER = "# Merged over config/ when VUK_ENV=development (the default), as vuk me plays it.\n"


def table_file(game_dir: Path) -> Path:
    """The file the table's saved to."""
    environments = game_dir / "config" / "environments"
    folder = environments / ENVIRONMENT
    return folder / "dashboard.yaml" if folder.is_dir() else environments / f"{ENVIRONMENT}.yaml"


def write_table(path: Path, table: dict[str, Any]) -> None:
    """Save ``table`` as ``dashboard: table:`` in ``path``, keeping the rest of it."""
    text = path.read_text() if path.is_file() else HEADER
    dashboard = dict(mapping(mapping(parse_yaml(text), str(path)).get("dashboard"), str(path)))
    dashboard["table"] = table
    block = yaml.safe_dump({"dashboard": dashboard}, sort_keys=False, default_flow_style=None)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_without_dashboard(text).rstrip("\n") + "\n\n" + block)


def _without_dashboard(text: str) -> str:
    """``text`` with its top-level ``dashboard:`` block taken out."""
    kept: list[str] = []
    is_inside = False
    for line in text.splitlines():
        if line and not line[0].isspace() and not line.startswith("#"):
            is_inside = line.startswith("dashboard:")
        if not is_inside:
            kept.append(line)
    return "\n".join(kept)
