"""The PyCATSHOO translator of muscadet system declarations.

It registers under the name ``pycatshoo`` at muscadet's extension point and
builds and runs a PyCATSHOO system from the document it is handed. It also
builds the components muscadet declares and carries no live class of
(:mod:`muscadet.engines.pycatshoo.components`).

Importing this package loads nothing native. The PyCATSHOO library is loaded
when the engine is registered or run, and its absence is reported by name
(:class:`muscadet.engines.pycatshoo.engine.NativeEngineMissingError`).
"""

from .engine import ENGINE_NAME, NativeEngineMissingError, register

__all__ = ["ENGINE_NAME", "NativeEngineMissingError", "register"]
