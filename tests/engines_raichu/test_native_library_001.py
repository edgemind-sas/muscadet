"""The native library muscadet carries is the one the engine holds.

Written in muscadet. The oracle is the engine itself: it takes a library named
``muscadet`` from outside when it is its own, and refuses it when it differs.
"""

import json

import pyraichu
import pytest
from pyraichu.library import expand_documents

from muscadet.engines.raichu.native_library import LIBRARY_NAME, native_library

FORMAT = {"format": 1}

USER_LIBRARY = {
    "raichu_library": FORMAT,
    "library": {
        "name": "probe_types",
        "version": "1.0.0",
        "imports": [LIBRARY_NAME],
        "types": [],
    },
}

SYSTEM = {
    "raichu_system": FORMAT,
    "system": {
        "name": "probe",
        "library": {"name": "probe_types", "version": "1.0.0"},
        "instances": [],
        "connections": [],
    },
}


def expand_with(library: dict) -> dict:
    return expand_documents(
        json.dumps(SYSTEM), [json.dumps(USER_LIBRARY), json.dumps(library)]
    )


def test_the_engine_takes_the_library_of_muscadet_for_its_own():
    expand_with(native_library(pyraichu.__version__))


def test_the_oracle_refuses_a_library_that_differs():
    """Without this, the test above would pass on an engine that compares nothing."""
    touched = native_library(pyraichu.__version__)
    touched["library"]["fragments"].pop()
    with pytest.raises(pyraichu.ModelError, match="differs from it"):
        expand_with(touched)


def test_the_file_leaves_its_version_to_the_engine():
    assert native_library()["library"]["version"] == "engine"
    assert native_library("9.9.9")["library"]["version"] == "9.9.9"
    assert native_library()["library"]["name"] == LIBRARY_NAME
