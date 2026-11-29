"""The RAICHU translator belongs to muscadet, and costs nothing where RAICHU is absent.

Each probe runs in a fresh interpreter: what is claimed is what a process
imports, and this one has imported muscadet already.
"""

import importlib.metadata
import subprocess
import sys
import textwrap

import pytest

#: Makes ``pyraichu`` unfindable, which is what a machine without it looks like.
WITHOUT_PYRAICHU = textwrap.dedent(
    """
    import importlib.abc, sys

    class _NoRaichu(importlib.abc.MetaPathFinder):
        def find_spec(self, name, path=None, target=None):
            if name == "pyraichu" or name.startswith("pyraichu."):
                raise ModuleNotFoundError("No module named 'pyraichu'", name="pyraichu")
            return None

    sys.meta_path.insert(0, _NoRaichu())
    """
)


def run(probe: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", textwrap.dedent(probe)],
        capture_output=True,
        text=True,
        check=False,
    )


def advertised_as_raichu() -> list[str]:
    return [
        entry.value
        for entry in importlib.metadata.entry_points(group="muscadet.engines")
        if entry.name == "raichu"
    ]


def test_muscadet_advertises_the_raichu_translator():
    try:
        distribution = importlib.metadata.distribution("muscadet")
    except importlib.metadata.PackageNotFoundError:
        pytest.skip("muscadet is on the path but not installed as a distribution")
    own = {
        entry.name: entry.value
        for entry in distribution.entry_points
        if entry.group == "muscadet.engines"
    }
    assert own["raichu"] == "muscadet.engines.raichu.engine:register"


def test_the_translator_package_imports_without_raichu():
    done = run(
        WITHOUT_PYRAICHU
        + """
import muscadet.engines.raichu
assert "pyraichu" not in sys.modules
"""
    )
    assert done.returncode == 0, done.stderr


def test_the_native_library_is_read_without_raichu():
    done = run(
        WITHOUT_PYRAICHU
        + """
from muscadet.engines.raichu.native_library import native_library

library = native_library()["library"]
assert library["name"] == "muscadet" and library["fragments"]
assert "pyraichu" not in sys.modules
"""
    )
    assert done.returncode == 0, done.stderr


def test_raichu_asked_for_where_it_is_absent_is_refused_by_name():
    done = run(
        WITHOUT_PYRAICHU
        + """
import muscadet.engine as seam

assert "raichu" not in seam.registered_engines()
try:
    seam.get_engine("raichu")
except seam.UnknownEngineError as error:
    assert "pyraichu" in str(error), str(error)
else:
    raise AssertionError("an engine was handed back with no pyraichu to run it")
"""
    )
    assert done.returncode == 0, done.stderr


def test_the_translator_of_muscadet_is_the_one_that_runs():
    """A RAICHU release that still ships its own translator does not take the name."""
    pytest.importorskip("pyraichu")
    done = run(
        """
import sys
import muscadet.engine as seam

engine = seam.get_engine("raichu")
assert engine.simulate.__module__ == "muscadet.engines.raichu.engine", engine.simulate.__module__
assert engine.isimu_start.__module__ == "muscadet.engines.raichu.engine"
"""
    )
    assert done.returncode == 0, done.stderr
