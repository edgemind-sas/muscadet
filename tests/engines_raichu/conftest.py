"""Shared setup of the RAICHU translator's tests.

A RAICHU model may carry a ``"plugins": {"muscadet": ...}`` section, which the
engine's loader hands to whoever registered under that name. The translator
registers when its plugin module is imported: done here before the first test,
so a test that loads such a document reaches muscadet's translator whichever
module it imported first.

A fixture and not an import of this file: a conftest is loaded before
``--no-engine`` hides PyCATSHOO, and importing muscadet there would defeat it.
"""

import pytest


@pytest.fixture(autouse=True, scope="session")
def _the_muscadet_plugin_is_registered():
    try:
        import muscadet.engines.raichu.plugin  # noqa: F401  (registers the plugin)
    except ImportError:  # pyraichu is not installed: the tests that need it skip
        pass
