"""The ``table:`` section is written once, in the development environment's config: test plays
it too, and production, a real machine, never has one."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from vukery.core.errors import ConfigError
from vukery.media import dashboard
from vukery.testing import expect

COMETS = Path(__file__).parents[2] / "examples" / "comets"


def _machine(environment, game_dir=COMETS):
    return SimpleNamespace(config=SimpleNamespace(environment=environment, game_dir=game_dir))


def _settings(table=None):
    return SimpleNamespace(table=table)


def describe_the_tables_environment():
    def it_reads_developments_table_in_development():
        section = {"flippers": {}}
        expect(dashboard._table_section(_machine("development"), _settings(section))).to_be(section)

    def it_reads_developments_table_in_test_too():
        section = dashboard._table_section(_machine("test"), _settings())
        expect(sorted(section["levels"])).to_equal(["observatory", "playfield"])

    def it_has_none_in_production():
        expect(dashboard._table_section(_machine("production"), _settings())).to_be_none()

    def it_says_where_one_put_in_productions_config_goes():
        with pytest.raises(ConfigError, match="config/environments/development.yaml"):
            dashboard._table_section(_machine("production"), _settings({"flippers": {}}))
