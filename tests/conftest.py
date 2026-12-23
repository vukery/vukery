"""Test-wide settings."""

import pytest

# tests/mpf_ported/ holds MPF's original test files, copied verbatim as references
# (expected wire traffic, configs, mock boards). They import MPF, so they never run.
collect_ignore_glob = ["mpf_ported/*/test_*.py"]


@pytest.fixture(autouse=True)
def _kept_sounds(tmp_path_factory, monkeypatch):
    """Decoded sounds are kept in a folder of the test's own, not the user's cache."""
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path_factory.mktemp("cache")))
